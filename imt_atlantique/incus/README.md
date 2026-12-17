# Ansible Collection: `imt_atlantique.incus`

An initial Ansible collection for managing Incus resources through the Incus
REST API. The collection includes a shared API client, a read-only information
module, and a module for creating, starting, stopping, and deleting container
instances.

## Requirements

- Ansible Core 2.15 or later.
- Network access to an Incus daemon over its Unix socket or HTTPS endpoint.
- For HTTPS, the daemon's certificate must be trusted by the local system or
  supplied with `ca_cert`. Client certificates can be supplied when required
  by the daemon.

The client uses only Python's standard library. TLS certificate verification
is enabled by default.

## Example

Read the daemon's API root over the local Unix socket:

```yaml
- name: Read Incus API information
  imt_atlantique.incus.incus_info:
    unix_socket: "{{ lookup('env', 'INCUS_SOCKET') | default('/var/lib/incus/unix.socket', true) }}"
    endpoint: /1.0
  register: incus_api
```

On macOS with Colima, set `INCUS_SOCKET` to the socket path reported by
`incus remote list`, without the `unix://` prefix. For example:

```sh
export INCUS_SOCKET="$HOME/.colima/default/incus.sock"
```

Connect to a remote daemon using HTTPS and a client certificate:

```yaml
- name: Read remote Incus API information
  imt_atlantique.incus.incus_info:
    url: https://incus.example.net:8443
    client_cert: /etc/incus/client.crt
    client_key: /etc/incus/client.key
    ca_cert: /etc/ssl/certs/incus-ca.pem
  register: remote_incus_api
```

The module is read-only and supports check mode. It returns the endpoint
response in `incus_info`.

Manage a container using an Incus API source object:

```yaml
- name: Create and start a Debian test container
  imt_atlantique.incus.incus_instance:
    name: debian-test
    state: started
    source:
      type: image
      mode: pull
      server: https://images.linuxcontainers.org
      protocol: simplestreams
      alias: debian/12
```

`source` is required only when the instance must be created. The module
supports `present`, `absent`, `started`, and `stopped`; deletion should only be
tested against a dedicated Incus environment. Both modules support check mode.

## Development

From the collection directory, install the Ansible controller dependency and
build the collection:

```sh
python3 -m pip install -r requirements.txt
ansible-galaxy collection build
ansible-galaxy collection install ./imt_atlantique-incus-0.1.0.tar.gz
```

Run the unit tests from the collection directory:

```sh
python3 -m unittest discover -s tests/unit -v
```

Tests use mocks and do not require a running Incus daemon. The local virtual
environment is excluded from the built collection archive. The archive is
ignored by Git; each developer can build it locally from the checkout.

## Real Incus integration testing

The lifecycle integration procedure uses a dedicated `ansible-test-j3`
container and must only be run against a disposable test daemon. It checks
creation, repeated runs, start/stop, check mode, deletion, and safe failure
cases against the Incus API. See
[docs/integration-testing.md](docs/integration-testing.md) for environment
preparation, exact commands, evidence, and cleanup expectations.
