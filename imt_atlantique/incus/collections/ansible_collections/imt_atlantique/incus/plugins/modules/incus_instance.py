#!/usr/bin/python
"""Manage the lifecycle of an Incus container instance."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple
from urllib.parse import quote

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.imt_atlantique.incus.plugins.module_utils.incus import (
    IncusAPIError,
    IncusClient,
    IncusError,
    IncusNotFoundError,
)


DOCUMENTATION = r"""
---
module: incus_instance
short_description: Manage the lifecycle of an Incus container
description:
  - Creates, starts, stops, and deletes Incus container instances.
  - Resource changes are made only when the requested state differs from the current state.
version_added: "0.1.0"
options:
  name:
    description:
      - Name of the Incus instance.
    type: str
    required: true
  state:
    description:
      - C(present) creates the instance if it does not exist without changing its running state.
      - C(started) and C(stopped) ensure the instance exists and has the requested running state.
      - C(absent) deletes the instance if it exists.
    type: str
    choices: [present, absent, started, stopped]
    default: present
  source:
    description:
      - Incus API source object used only when a new instance must be created.
      - Required when the instance does not exist and I(state) is not C(absent).
      - Must not be provided when I(state) is C(absent).
      - The instance is always created as a container.
    type: dict
  url:
    description:
      - HTTPS base URL for a remote Incus daemon.
      - If omitted, the Unix socket is used.
    type: str
  unix_socket:
    description:
      - Path to the local Incus Unix socket.
      - Defaults to the system Incus socket when C(url) is not provided.
    type: path
  client_cert:
    description:
      - Client certificate for HTTPS mutual TLS authentication.
    type: path
  client_key:
    description:
      - Private key matching O(client_cert).
    type: path
  ca_cert:
    description:
      - CA certificate used to verify the HTTPS server.
    type: path
  verify_ssl:
    description:
      - Verify the HTTPS server certificate.
      - Disabling verification is insecure and should only be used deliberately.
    type: bool
    default: true
  timeout:
    description:
      - Connection timeout in seconds.
    type: float
    default: 30.0
author:
  - Incus Collection Contributors
"""

EXAMPLES = r"""
- name: Create and start a Debian container
  imt_atlantique.incus.incus_instance:
    name: debian-test
    state: started
    source:
      type: image
      mode: pull
      server: https://images.linuxcontainers.org
      protocol: simplestreams
      alias: debian/12

- name: Stop the test container
  imt_atlantique.incus.incus_instance:
    name: debian-test
    state: stopped

- name: Remove the test container
  imt_atlantique.incus.incus_instance:
    name: debian-test
    state: absent
"""

RETURN = r"""
instance:
  description:
    - Current Incus instance metadata.
    - Is C(null) after deletion or when check mode predicts creation.
  returned: success
  type: raw
"""


def _get_instance(client: IncusClient, name: str) -> Optional[Dict[str, Any]]:
    path = "/1.0/instances/{0}".format(quote(name, safe=""))
    try:
        instance = client.request("GET", path)
    except IncusNotFoundError:
        return None

    if not isinstance(instance, dict):
        raise IncusAPIError("Incus API returned invalid instance metadata")
    return instance


def _run_operation(
    client: IncusClient,
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
) -> None:
    operation = client.request(method, path, body=body)
    if isinstance(operation, dict) and isinstance(operation.get("id"), str):
        client.wait_for_operation(operation)


def _manage_instance(
    client: IncusClient,
    name: str,
    state: str,
    source: Optional[Dict[str, Any]],
    check_mode: bool,
) -> Tuple[bool, Optional[Dict[str, Any]]]:
    if state == "absent" and source is not None:
        raise ValueError("source cannot be provided when state is absent")

    instance = _get_instance(client, name)
    if state == "absent":
        if instance is None:
            return False, None
        if check_mode:
            return True, instance
        _run_operation(client, "DELETE", "/1.0/instances/{0}".format(quote(name, safe="")))
        return True, None

    changed = False
    if instance is None:
        if source is None:
            raise ValueError("source is required to create a missing Incus instance")
        if check_mode:
            return True, None
        _run_operation(
            client,
            "POST",
            "/1.0/instances",
            {"name": name, "type": "container", "source": source},
        )
        changed = True
        instance = _get_instance(client, name)
        if instance is None:
            raise IncusAPIError(
                "Incus instance was not found after its creation operation"
            )

    if state in ("started", "stopped"):
        status = instance.get("status")
        if not isinstance(status, str):
            raise IncusAPIError("Incus instance metadata is missing its status")
        desired_status = "Running" if state == "started" else "Stopped"
        if status.casefold() != desired_status.casefold():
            if check_mode:
                return True, instance
            _run_operation(
                client,
                "PUT",
                "/1.0/instances/{0}/state".format(quote(name, safe="")),
                {"action": "start" if state == "started" else "stop"},
            )
            changed = True
            instance = _get_instance(client, name)
            if instance is None:
                raise IncusAPIError(
                    "Incus instance was not found after its state operation"
                )

    return changed, instance


def main() -> None:
    """Run the requested Incus container lifecycle operation."""
    module = AnsibleModule(
        argument_spec={
            "name": {"type": "str", "required": True},
            "state": {
                "type": "str",
                "choices": ["present", "absent", "started", "stopped"],
                "default": "present",
            },
            "source": {"type": "dict"},
            "url": {"type": "str"},
            "unix_socket": {"type": "path"},
            "client_cert": {"type": "path"},
            "client_key": {"type": "path"},
            "ca_cert": {"type": "path"},
            "verify_ssl": {"type": "bool", "default": True},
            "timeout": {"type": "float", "default": 30.0},
        },
        supports_check_mode=True,
    )

    params = module.params
    url = params["url"]
    unix_socket = params["unix_socket"]
    if not url and not unix_socket:
        unix_socket = "/var/lib/incus/unix.socket"

    try:
        client = IncusClient(
            unix_socket=unix_socket,
            url=url,
            client_cert=params["client_cert"],
            client_key=params["client_key"],
            ca_cert=params["ca_cert"],
            verify_ssl=params["verify_ssl"],
            timeout=params["timeout"],
        )
        changed, instance = _manage_instance(
            client,
            params["name"],
            params["state"],
            params["source"],
            module.check_mode,
        )
    except (IncusError, ValueError) as exc:
        module.fail_json(msg=str(exc))

    module.exit_json(changed=changed, instance=instance)


if __name__ == "__main__":
    main()
