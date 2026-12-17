"""Unit tests for Incus container instance lifecycle management."""

import sys
import types
import unittest
from importlib import import_module
from unittest import mock

from plugins.module_utils import incus as incus_module
from plugins.module_utils.incus import IncusNotFoundError


for package_name in (
    "ansible_collections",
    "ansible_collections.imt_atlantique",
    "ansible_collections.imt_atlantique.incus",
    "ansible_collections.imt_atlantique.incus.plugins",
    "ansible_collections.imt_atlantique.incus.plugins.module_utils",
):
    if package_name not in sys.modules:
        package = types.ModuleType(package_name)
        package.__path__ = []
        sys.modules[package_name] = package

sys.modules[
    "ansible_collections.imt_atlantique.incus.plugins.module_utils.incus"
] = incus_module

_manage_instance = import_module("plugins.modules.incus_instance")._manage_instance


class IncusInstanceTests(unittest.TestCase):
    def setUp(self):
        self.client = mock.Mock()
        self.source = {
            "type": "image",
            "mode": "pull",
            "server": "https://images.linuxcontainers.org",
            "protocol": "simplestreams",
            "alias": "debian/12",
        }

    def test_create_and_start_missing_instance(self):
        self.client.request.side_effect = [
            IncusNotFoundError("missing", status_code=404),
            {"id": "/1.0/operations/create"},
            {"name": "demo", "status": "Stopped"},
            {"id": "/1.0/operations/start"},
            {"name": "demo", "status": "Running"},
        ]

        changed, instance = _manage_instance(
            self.client, "demo", "started", self.source, False
        )

        self.assertTrue(changed)
        self.assertEqual(instance["status"], "Running")
        self.assertEqual(
            self.client.request.call_args_list[1].args,
            (
                "POST",
                "/1.0/instances",
            ),
        )
        self.assertEqual(
            self.client.request.call_args_list[1].kwargs["body"],
            {"name": "demo", "type": "container", "source": self.source},
        )
        self.assertEqual(
            self.client.request.call_args_list[3].kwargs["body"],
            {"action": "start"},
        )
        self.assertEqual(self.client.wait_for_operation.call_count, 2)

    def test_already_started_instance_is_unchanged(self):
        self.client.request.return_value = {"name": "demo", "status": "Running"}

        changed, instance = _manage_instance(
            self.client, "demo", "started", None, False
        )

        self.assertFalse(changed)
        self.assertEqual(instance["status"], "Running")
        self.client.request.assert_called_once_with("GET", "/1.0/instances/demo")

    def test_stop_running_instance_waits_for_operation(self):
        self.client.request.side_effect = [
            {"name": "demo", "status": "Running"},
            {"id": "/1.0/operations/stop"},
            {"name": "demo", "status": "Stopped"},
        ]

        changed, instance = _manage_instance(
            self.client, "demo", "stopped", None, False
        )

        self.assertTrue(changed)
        self.assertEqual(instance["status"], "Stopped")
        self.client.request.assert_any_call(
            "PUT",
            "/1.0/instances/demo/state",
            body={"action": "stop"},
        )
        self.client.wait_for_operation.assert_called_once_with(
            {"id": "/1.0/operations/stop"}
        )

    def test_delete_existing_instance_waits_for_operation(self):
        self.client.request.side_effect = [
            {"name": "demo", "status": "Stopped"},
            {"id": "/1.0/operations/delete"},
        ]

        changed, instance = _manage_instance(
            self.client, "demo", "absent", None, False
        )

        self.assertTrue(changed)
        self.assertIsNone(instance)
        self.client.request.assert_any_call("DELETE", "/1.0/instances/demo", body=None)
        self.client.wait_for_operation.assert_called_once_with(
            {"id": "/1.0/operations/delete"}
        )

    def test_check_mode_predicts_creation_without_mutating(self):
        self.client.request.side_effect = IncusNotFoundError(
            "missing", status_code=404
        )

        changed, instance = _manage_instance(
            self.client, "demo", "present", self.source, True
        )

        self.assertTrue(changed)
        self.assertIsNone(instance)
        self.client.request.assert_called_once_with("GET", "/1.0/instances/demo")
        self.client.wait_for_operation.assert_not_called()

    def test_check_mode_predicts_state_change_without_mutating(self):
        self.client.request.return_value = {"name": "demo", "status": "Stopped"}

        changed, instance = _manage_instance(
            self.client, "demo", "started", None, True
        )

        self.assertTrue(changed)
        self.assertEqual(instance["status"], "Stopped")
        self.client.request.assert_called_once_with("GET", "/1.0/instances/demo")

    def test_absent_instance_is_unchanged(self):
        self.client.request.side_effect = IncusNotFoundError(
            "missing", status_code=404
        )

        changed, instance = _manage_instance(
            self.client, "demo", "absent", None, False
        )

        self.assertFalse(changed)
        self.assertIsNone(instance)
        self.client.request.assert_called_once_with("GET", "/1.0/instances/demo")

    def test_missing_source_is_reported_before_mutation(self):
        self.client.request.side_effect = IncusNotFoundError(
            "missing", status_code=404
        )

        with self.assertRaisesRegex(ValueError, "source is required"):
            _manage_instance(self.client, "demo", "present", None, False)

        self.client.request.assert_called_once_with("GET", "/1.0/instances/demo")


if __name__ == "__main__":
    unittest.main()
