"""Unit tests for the shared Incus API client."""

import json
import unittest
from unittest import mock

from plugins.module_utils.incus import (
    IncusAPIError,
    IncusAuthenticationError,
    IncusClient,
    IncusConnectionError,
    IncusNotFoundError,
    IncusOperationError,
    UnixSocketHTTPConnection,
)


class FakeResponse:
    def __init__(self, status, payload):
        self.status = status
        self.payload = json.dumps(payload).encode("utf-8")

    def read(self):
        return self.payload


class IncusClientTests(unittest.TestCase):
    def setUp(self):
        self.client = IncusClient(unix_socket="/tmp/incus.sock")

    def respond(self, status, payload):
        connection = mock.Mock()
        connection.getresponse.return_value = FakeResponse(status, payload)
        self.client._create_connection = mock.Mock(return_value=connection)
        return connection

    def test_request_returns_response_metadata(self):
        connection = self.respond(
            200,
            {"type": "sync", "status_code": 200, "metadata": {"api_version": "1.0"}},
        )

        result = self.client.request("GET", "/1.0")

        self.assertEqual(result, {"api_version": "1.0"})
        connection.request.assert_called_once_with(
            "GET",
            "/1.0",
            body=None,
            headers={"Accept": "application/json"},
        )
        connection.close.assert_called_once_with()

    def test_api_errors_are_normalized(self):
        cases = (
            (401, {"type": "error", "error": "unauthorized", "error_code": 401},
             IncusAuthenticationError),
            (404, {"type": "error", "error": "missing", "error_code": 404},
             IncusNotFoundError),
            (500, {"type": "error", "error": "server error", "error_code": 500},
             IncusAPIError),
        )
        for http_status, payload, expected_error in cases:
            with self.subTest(http_status=http_status):
                self.respond(http_status, payload)
                with self.assertRaises(expected_error) as caught:
                    self.client.request("GET", "/1.0/missing")
                self.assertEqual(str(caught.exception), payload["error"])
                self.assertEqual(caught.exception.status_code, http_status)
                self.assertEqual(caught.exception.error_code, payload["error_code"])

    def test_error_envelope_status_is_used_when_http_status_is_success(self):
        self.respond(
            200,
            {
                "type": "error",
                "status_code": 404,
                "error": "resource missing",
                "error_code": 404,
            },
        )

        with self.assertRaises(IncusNotFoundError):
            self.client.request("GET", "/1.0/missing")

    def test_invalid_json_is_reported_as_api_error(self):
        connection = mock.Mock()
        response = mock.Mock(status=200)
        response.read.return_value = b"not-json"
        connection.getresponse.return_value = response
        self.client._create_connection = mock.Mock(return_value=connection)

        with self.assertRaisesRegex(IncusAPIError, "invalid JSON"):
            self.client.request("GET", "/1.0")

    def test_transport_failure_is_normalized(self):
        connection = mock.Mock()
        connection.request.side_effect = OSError("private transport detail")
        self.client._create_connection = mock.Mock(return_value=connection)

        with self.assertRaisesRegex(IncusConnectionError, "Could not communicate"):
            self.client.request("GET", "/1.0")

    def test_unix_socket_connection_uses_the_configured_path(self):
        connection = self.client._create_connection()

        self.assertIsInstance(connection, UnixSocketHTTPConnection)
        self.assertEqual(connection.socket_path, "/tmp/incus.sock")

    def test_https_verification_is_enabled_by_default(self):
        client = IncusClient(url="https://incus.example.net:8443")
        context = client._ssl_context()

        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, 2)

    def test_wait_for_operation_polls_until_success(self):
        self.client.request = mock.Mock(
            side_effect=[
                {"status": "Running", "status_code": 101, "err": ""},
                {"status": "Success", "status_code": 200, "err": ""},
            ]
        )

        with mock.patch("plugins.module_utils.incus.time.sleep") as sleep:
            result = self.client.wait_for_operation(
                {"id": "/1.0/operations/operation-id"},
                timeout=2,
                poll_interval=0.01,
            )

        self.assertEqual(result["status"], "Success")
        self.assertEqual(self.client.request.call_count, 2)
        self.assertEqual(
            self.client.request.call_args_list[0].args,
            ("GET", "/1.0/operations/operation-id/wait?timeout=1"),
        )
        sleep.assert_called_once()

    def test_wait_for_operation_raises_for_failure(self):
        self.client.request = mock.Mock(
            return_value={
                "status": "Failure",
                "status_code": 400,
                "err": "operation failed",
            }
        )

        with self.assertRaisesRegex(IncusOperationError, "operation failed"):
            self.client.wait_for_operation("operation-id", timeout=1)


if __name__ == "__main__":
    unittest.main()
