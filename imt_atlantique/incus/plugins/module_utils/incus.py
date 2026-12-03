"""Shared transport and API helpers for the Incus collection."""

from __future__ import annotations

import glob
import http.client
import json
import math
import os
import socket
import stat
import ssl
import time
from typing import Any, Dict, Optional, Type
from urllib.parse import quote, urlsplit


class IncusError(Exception):
    """Base class for Incus client errors."""


class IncusConnectionError(IncusError):
    """Raised when a connection to the Incus daemon cannot be established."""


class IncusAPIError(IncusError):
    """Raised when the Incus API returns an error response."""

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        error_code: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class IncusAuthenticationError(IncusAPIError):
    """Raised when the Incus API rejects authentication or authorization."""


class IncusNotFoundError(IncusAPIError):
    """Raised when the requested Incus resource does not exist."""


class IncusOperationError(IncusAPIError):
    """Raised when an asynchronous Incus operation fails."""


LINUX_DEFAULT_SOCKETS = (
    "/var/lib/incus/unix.socket",
    "/run/incus/unix.socket",
)
COLIMA_SOCKET_GLOB = "~/.colima/*/incus.sock"


def _is_socket(path: str) -> bool:
    try:
        return stat.S_ISSOCK(os.stat(path).st_mode)
    except OSError:
        return False


def candidate_unix_sockets(
    explicit: Optional[str] = None,
    environ: Optional[Dict[str, str]] = None,
) -> list:
    """Return the ordered ``(source, path)`` locations checked for the socket.

    Same order as the ``incus`` CLI: explicit value, ``INCUS_SOCKET``,
    ``$INCUS_DIR/unix.socket``, standard Linux paths, then Colima (macOS).
    """
    env = os.environ if environ is None else environ
    candidates = []
    if explicit:
        candidates.append(("parameter", explicit))
    if env.get("INCUS_SOCKET"):
        candidates.append(("INCUS_SOCKET", env["INCUS_SOCKET"]))
    if env.get("INCUS_DIR"):
        candidates.append(("INCUS_DIR", os.path.join(env["INCUS_DIR"], "unix.socket")))
    candidates.extend(("Linux default", path) for path in LINUX_DEFAULT_SOCKETS)
    candidates.extend(
        ("Colima", path)
        for path in sorted(glob.glob(os.path.expanduser(COLIMA_SOCKET_GLOB)))
    )
    return [(source, os.path.expanduser(path)) for source, path in candidates]


def resolve_unix_socket(
    explicit: Optional[str] = None,
    environ: Optional[Dict[str, str]] = None,
) -> str:
    """Return the first existing Incus Unix socket.

    An explicit path or ``INCUS_SOCKET`` that does not exist is an error:
    never fall back silently to another daemon.
    """
    tried = []
    for source, path in candidate_unix_sockets(explicit, environ):
        if _is_socket(path):
            return path
        if source in ("parameter", "INCUS_SOCKET"):
            raise IncusConnectionError(
                "Incus socket not found: {0} (from {1})".format(path, source)
            )
        tried.append(path)
    raise IncusConnectionError(
        "No Incus socket found (tried: {0}). Set INCUS_SOCKET.".format(
            ", ".join(tried)
        )
    )


class UnixSocketHTTPConnection(http.client.HTTPConnection):
    """HTTP connection that communicates over a Unix domain socket."""

    def __init__(self, socket_path: str, timeout: float) -> None:
        super().__init__("localhost", timeout=timeout)
        self.socket_path = socket_path

    def connect(self) -> None:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        try:
            sock.connect(self.socket_path)
        except OSError:
            sock.close()
            raise
        self.sock = sock


class IncusClient:
    """Small synchronous client for the Incus REST API.

    Provide exactly one transport: ``unix_socket`` or an HTTPS ``url``.
    TLS certificate verification remains enabled unless explicitly disabled.
    """

    def __init__(
        self,
        unix_socket: Optional[str] = None,
        url: Optional[str] = None,
        client_cert: Optional[str] = None,
        client_key: Optional[str] = None,
        ca_cert: Optional[str] = None,
        verify_ssl: bool = True,
        timeout: float = 30.0,
    ) -> None:
        if bool(unix_socket) == bool(url):
            raise ValueError("Provide exactly one of unix_socket or url")
        if (client_cert is None) != (client_key is None):
            raise ValueError("client_cert and client_key must be provided together")
        if timeout <= 0:
            raise ValueError("timeout must be greater than zero")

        self.unix_socket = unix_socket
        self.timeout = timeout
        self._url_parts = None

        if url is not None:
            parts = urlsplit(url)
            if parts.scheme != "https" or not parts.hostname:
                raise ValueError("url must be an HTTPS URL with a hostname")
            if parts.username is not None or parts.password is not None:
                raise ValueError("Credentials must not be embedded in the URL")
            self._url_parts = parts
            self._client_cert = client_cert
            self._client_key = client_key
            self._ca_cert = ca_cert
            self._verify_ssl = verify_ssl
        else:
            if client_cert or client_key or ca_cert:
                raise ValueError("TLS options can only be used with an HTTPS url")
            self._client_cert = None
            self._client_key = None
            self._ca_cert = None
            self._verify_ssl = True

    def _ssl_context(self) -> ssl.SSLContext:
        if self._verify_ssl:
            context = ssl.create_default_context(cafile=self._ca_cert)
        else:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        if self._client_cert and self._client_key:
            context.load_cert_chain(self._client_cert, self._client_key)
        return context

    def _create_connection(self) -> http.client.HTTPConnection:
        if self.unix_socket is not None:
            return UnixSocketHTTPConnection(self.unix_socket, self.timeout)

        if self._url_parts is None:
            raise IncusConnectionError("No Incus transport is configured")

        port = self._url_parts.port or 443
        return http.client.HTTPSConnection(
            self._url_parts.hostname,
            port,
            timeout=self.timeout,
            context=self._ssl_context(),
        )

    def request(
        self,
        method: str,
        path: str,
        body: Optional[Any] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Any:
        """Send a request and return the API envelope's metadata."""
        request_path = self._request_path(path)
        request_headers = {"Accept": "application/json"}
        request_headers.update(headers or {})
        encoded_body = None
        if body is not None:
            encoded_body = json.dumps(body).encode("utf-8")
            request_headers.setdefault("Content-Type", "application/json")

        try:
            connection = self._create_connection()
        except (OSError, ssl.SSLError) as exc:
            raise IncusConnectionError(
                "Could not initialize the Incus connection"
            ) from exc

        try:
            connection.request(
                method.upper(),
                request_path,
                body=encoded_body,
                headers=request_headers,
            )
            response = connection.getresponse()
            status = response.status
            raw_body = response.read()
        except (OSError, http.client.HTTPException, ssl.SSLError) as exc:
            raise IncusConnectionError(
                "Could not communicate with the Incus API"
            ) from exc
        finally:
            connection.close()

        try:
            envelope = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise IncusAPIError(
                "Incus API returned an invalid JSON response", status_code=status
            ) from exc

        if not isinstance(envelope, dict):
            raise IncusAPIError(
                "Incus API returned an invalid response envelope",
                status_code=status,
            )

        error = envelope.get("error")
        raw_error_code = envelope.get("error_code")
        error_code = raw_error_code if isinstance(raw_error_code, int) else None
        api_status = envelope.get("status_code")
        if not isinstance(api_status, int):
            api_status = status

        if status >= 400 or envelope.get("type") == "error":
            message = (
                error if isinstance(error, str) and error else "Incus API request failed"
            )
            self._raise_api_error(message, status, api_status, error_code)

        if "metadata" not in envelope:
            raise IncusAPIError(
                "Incus API response is missing metadata", status_code=status
            )
        return envelope["metadata"]

    def _request_path(self, path: str) -> str:
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("API path must be an absolute path")
        if self._url_parts is not None:
            prefix = self._url_parts.path.rstrip("/")
            return prefix + path
        return path

    @staticmethod
    def _raise_api_error(
        message: str,
        http_status: int,
        api_status: int,
        error_code: Optional[int],
    ) -> None:
        error_type: Type[IncusAPIError]
        if http_status in (401, 403) or api_status in (401, 403):
            error_type = IncusAuthenticationError
        elif http_status == 404 or api_status == 404:
            error_type = IncusNotFoundError
        else:
            error_type = IncusAPIError
        raise error_type(message, status_code=http_status, error_code=error_code)

    def wait_for_operation(
        self,
        operation: Any,
        timeout: float = 300.0,
        poll_interval: float = 1.0,
    ) -> Dict[str, Any]:
        """Wait for an operation ID or operation response metadata to finish."""
        if timeout <= 0 or poll_interval <= 0:
            raise ValueError("timeout and poll_interval must be greater than zero")

        operation_id = self._operation_id(operation)
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise IncusOperationError("Timed out waiting for Incus operation")

            wait_seconds = max(1, min(math.ceil(poll_interval), math.ceil(remaining)))
            result = self.request(
                "GET",
                "/1.0/operations/{0}/wait?timeout={1}".format(
                    quote(operation_id, safe=""), wait_seconds
                ),
            )
            if not isinstance(result, dict):
                raise IncusOperationError("Incus operation returned invalid metadata")

            status_code = result.get("status_code")
            error = result.get("err")
            if status_code == 200:
                if error:
                    raise IncusOperationError(str(error), error_code=status_code)
                return result
            if isinstance(status_code, int) and status_code >= 200:
                raise IncusOperationError(
                    str(error or "Incus operation failed"),
                    error_code=status_code,
                )
            time.sleep(min(poll_interval, max(0.0, deadline - time.monotonic())))

    @staticmethod
    def _operation_id(operation: Any) -> str:
        if isinstance(operation, str):
            operation_id = operation.rstrip("/").rsplit("/", 1)[-1]
        elif isinstance(operation, dict):
            value = operation.get("id")
            if not isinstance(value, str):
                raise ValueError("operation metadata must contain a string id")
            operation_id = value.rstrip("/").rsplit("/", 1)[-1]
        else:
            raise ValueError("operation must be an ID or operation metadata")

        if not operation_id:
            raise ValueError("operation ID must not be empty")
        return operation_id
