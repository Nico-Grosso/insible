#!/usr/bin/python
"""Read information from an Incus API endpoint."""

from __future__ import annotations

from ansible.module_utils.basic import AnsibleModule, env_fallback

from ansible_collections.imt_atlantique.incus.plugins.module_utils.incus import (
    IncusClient,
    IncusError,
    resolve_unix_socket,
)


DOCUMENTATION = r"""
---
module: incus_info
short_description: Read information from an Incus API endpoint
description:
  - Reads and returns the metadata from an Incus REST API endpoint.
  - This module does not modify Incus resources.
options:
  url:
    description:
      - HTTPS base URL for a remote Incus daemon.
      - If omitted, the Unix socket is used.
    type: str
  unix_socket:
    description:
      - Path to the local Incus Unix socket.
      - Can also be set with the E(INCUS_SOCKET) environment variable.
      - When neither C(url) nor this option is set, the socket is detected
        automatically (standard Linux paths, then Colima on macOS).
    type: path
  endpoint:
    description:
      - Absolute API endpoint path to retrieve.
    type: str
    default: /1.0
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
- name: Read local Incus API information
  imt_atlantique.incus.incus_info:
  register: incus_api

- name: Read a remote Incus API endpoint
  imt_atlantique.incus.incus_info:
    url: https://incus.example.net:8443
    client_cert: /etc/incus/client.crt
    client_key: /etc/incus/client.key
    ca_cert: /etc/ssl/certs/incus-ca.pem
"""

RETURN = r"""
incus_info:
  description: Metadata returned by the requested Incus API endpoint.
  returned: success
  type: raw
"""


def main() -> None:
    """Run the read-only information query."""
    module = AnsibleModule(
        argument_spec={
            "url": {"type": "str"},
            "unix_socket": {"type": "path", "fallback": (env_fallback, ["INCUS_SOCKET"])},
            "endpoint": {"type": "str", "default": "/1.0"},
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
    try:
        if not url:
            unix_socket = resolve_unix_socket(unix_socket)
        client = IncusClient(
            unix_socket=unix_socket,
            url=url,
            client_cert=params["client_cert"],
            client_key=params["client_key"],
            ca_cert=params["ca_cert"],
            verify_ssl=params["verify_ssl"],
            timeout=params["timeout"],
        )
        result = client.request("GET", params["endpoint"])
    except (IncusError, ValueError) as exc:
        module.fail_json(msg=str(exc))

    module.exit_json(changed=False, incus_info=result)


if __name__ == "__main__":
    main()
