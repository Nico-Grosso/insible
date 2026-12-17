# Real Incus integration testing

This procedure tests the `imt_atlantique.incus` collection against a real
Incus daemon. It exercises only the dedicated `ansible-test-j3` container.
Never use this procedure against a production daemon, and do not reuse the
test name for an unrelated instance.

## Objectives and scope

The test covers:

- The read-only `incus_info` smoke test over the Incus Unix socket.
- `incus_instance` creation (`present`), start, stop, and deletion (`absent`).
- Idempotency for all four requested states.
- Check-mode prediction of a required and an unnecessary change.
- Clear failures for a missing image source, an invalid image fingerprint, and
  an unavailable socket.
- Direct Incus CLI verification of instance existence, architecture, status,
  configuration, and final cleanup.

The test does not stop or restart Incus, delete any pre-existing instance,
change the storage pool or default profile, or delete the image cached for this
test.

## Environment and interface

The verified environment on 2026-12-17 was:

| Component | Observed value |
| --- | --- |
| Host | macOS |
| Colima | Running, macOS Virtualization.Framework, aarch64, Incus runtime |
| Incus client / server | 7.5.1 / 7.1 |
| Incus server OS / architecture | Ubuntu 24.04 / aarch64 |
| Incus socket | `$HOME/.colima/default/incus.sock` |
| Current Incus remote | `colima`, using that Unix socket |
| Image remote | `images`, public simplestreams at `https://images.linuxcontainers.org` |
| Storage | `default`, ZFS, 100 GiB |
| Existing instance before and after the test | `test` (left untouched) |
| Test image | Ubuntu 24.04 (Noble) arm64 container image |
| Ansible Core | 2.15.13 |

`incus_instance` accepts `name` (required), `state` (`present`, `absent`,
`started`, or `stopped`; default `present`), and an optional `source` object.
For a missing instance, `source` is required except for `absent`. The module
connects using exactly one of `unix_socket` or HTTPS `url`; when neither is
provided it defaults to `/var/lib/incus/unix.socket`. HTTPS certificate
options are `client_cert`, `client_key`, `ca_cert`, and `verify_ssl` (true by
default); `timeout` defaults to 30 seconds.

The module sends `source` directly in the Incus `POST /1.0/instances` request.
The successful test used a local-image source:

```yaml
source:
  type: image
  fingerprint: <local Ubuntu 24.04 arm64 image fingerprint>
```

The existing module example also documents a remote pull source. Mutating
requests wait for the returned Incus operation when the response contains an
operation ID. `present` leaves an existing instance's running state alone;
`started` and `stopped` ensure the requested state; `absent` deletes it.
Check mode performs the read and predicts a change without sending a mutation.
The module treats `changed` as false when the requested state already holds.

The reproducible playbook is
[`tests/integration/ansible-test-j3.yml`](../tests/integration/ansible-test-j3.yml).
It fixes the managed instance name to `ansible-test-j3`; the `source` argument
is omitted for `absent` and can be omitted for safe missing-source testing.

## Prepare and inspect the environment

Run commands from the collection directory:

```sh
cd imt_atlantique/incus

colima status
incus version
incus remote list
ls -l "$HOME/.colima/default/incus.sock"
test -S "$HOME/.colima/default/incus.sock"
incus info colima:
incus list colima: --format csv -c ns4t
incus storage list colima:
incus image list colima:
```

If Colima is stopped, start the existing profile with its saved configuration:

```sh
colima start
```

Do not delete, reset, or recreate the profile. Re-run the status, socket, and
Incus checks after starting. Stop if the configured runtime is not Incus or if
the daemon cannot be reached.

Before any lifecycle run, confirm that the dedicated name is not already
assigned to an unrelated resource:

```sh
if incus info colima:ansible-test-j3; then
  echo "Refusing to run: ansible-test-j3 already exists; inspect it first."
  exit 1
fi
```

This check is for the initial run. During the procedure, the playbook
intentionally reuses the same instance for repeat and state-transition tests.

The original environment had no cached images. Resolve the specific Ubuntu
24.04 arm64 container alias first, then copy only that image into the local
`colima` daemon:

```sh
incus image info images:ubuntu/24.04/arm64
incus image copy images:ubuntu/24.04/arm64 colima:
incus image list colima: --format json
```

The observed remote image had architecture `aarch64`, type `container`, size
133.87 MiB, and fingerprint
`281728400fc283136bb717f81fae471ffaaf68a8c95652aa833087df5edc60c3`.
The local copy is retained after testing; do not remove it as part of cleanup.
For a later run, reuse a cached Noble arm64 container image or copy the alias
again if the cache is absent.

Set the connection and image values. Derive the fingerprint from the local
image list rather than assuming it will remain constant:

```sh
export INCUS_SOCKET="$HOME/.colima/default/incus.sock"
export INCUS_IMAGE_FINGERPRINT="$(
  incus image list colima: --format json |
    python3 -c '
import json
import sys

images = json.load(sys.stdin)
matches = [
    image for image in images
    if image.get("type") == "container"
    and image.get("architecture") == "aarch64"
    and image.get("properties", {}).get("os") == "Ubuntu"
    and image.get("properties", {}).get("release") == "noble"
]
if not matches:
    raise SystemExit("No cached Ubuntu Noble aarch64 container image found")
print(matches[0]["fingerprint"])
'
)"
printf 'Using image fingerprint: %s\n' "$INCUS_IMAGE_FINGERPRINT"
```

## Build and install the collection

Use the project's Python environment if available. The following commands
build the source and install it into a temporary collection path so an
already-installed copy is not overwritten:

```sh
INSTALL_ROOT="$(mktemp -d /tmp/insible-j3-install.XXXXXX)"
../../.venv/bin/ansible-galaxy collection build --output-path "$INSTALL_ROOT"
../../.venv/bin/ansible-galaxy collection install \
  "$INSTALL_ROOT/imt_atlantique-incus-0.1.0.tar.gz" \
  --no-deps --force -p "$INSTALL_ROOT/collections"
export ANSIBLE_COLLECTIONS_PATHS="$INSTALL_ROOT/collections:$HOME/.ansible/collections"
../../.venv/bin/ansible-doc -t module imt_atlantique.incus.incus_instance
```

In the recorded run, Ansible initially skipped an install because version
`0.1.0` was already installed globally. Installing with `--force` into the
unique temporary path resolved that; `ansible-doc` then showed the module path
inside that temporary installation. The installation warning about the
temporary collection path was non-fatal.

The existing playbook can verify a real, read-only API request before
mutations:

```sh
../../.venv/bin/ansible-playbook smoke.yml
```

The smoke playbook uses `INCUS_SOCKET` and `incus_info` to read API version
`1.0`. It does not change Incus state.

## Lifecycle and check-mode commands

All commands below use the temporary installation through
`ANSIBLE_COLLECTIONS_PATHS` and the fixed test instance. The expected output
for an Ansible task is `changed` for the first transition and `ok` /
`changed=false` for an idempotent repeat.

### A — Create with `present`

```sh
../../.venv/bin/ansible-playbook \
  tests/integration/ansible-test-j3.yml -e instance_state=present
incus info colima:ansible-test-j3
incus config show colima:ansible-test-j3 --expanded
```

Expected: Ansible succeeds with `changed=true`; Incus reports an existing,
stopped aarch64 container based on Ubuntu Noble. The expanded configuration
should show the default profile and root disk from the `default` storage pool.

### B — Repeat `present`

Run the exact same command:

```sh
../../.venv/bin/ansible-playbook \
  tests/integration/ansible-test-j3.yml -e instance_state=present
```

Expected: `changed=false`; the existing container remains stopped. The module
does not issue a create request for an instance that already exists.

### C — Start and repeat

```sh
../../.venv/bin/ansible-playbook \
  tests/integration/ansible-test-j3.yml -e instance_state=started
incus info colima:ansible-test-j3
../../.venv/bin/ansible-playbook \
  tests/integration/ansible-test-j3.yml -e instance_state=started
```

Expected: first run `changed=true`, direct Incus status `RUNNING`, second run
`changed=false`.

### D — Stop and repeat

```sh
../../.venv/bin/ansible-playbook \
  tests/integration/ansible-test-j3.yml -e instance_state=stopped
incus info colima:ansible-test-j3
../../.venv/bin/ansible-playbook \
  tests/integration/ansible-test-j3.yml -e instance_state=stopped
```

Expected: first run `changed=true`, direct Incus status `STOPPED`, second run
`changed=false`.

### E — Check mode

With the test container stopped, ask for a start. Check mode should predict a
change and leave the real instance stopped:

```sh
../../.venv/bin/ansible-playbook --check \
  tests/integration/ansible-test-j3.yml -e instance_state=started
incus info colima:ansible-test-j3
```

Then ask for the already-satisfied stopped state:

```sh
../../.venv/bin/ansible-playbook --check \
  tests/integration/ansible-test-j3.yml -e instance_state=stopped
incus info colima:ansible-test-j3
```

Expected: first check reports `changed=true`, second `changed=false`; both
direct status checks remain `STOPPED`.

### F — Delete and repeat `absent`

```sh
../../.venv/bin/ansible-playbook \
  tests/integration/ansible-test-j3.yml -e instance_state=absent
incus info colima:ansible-test-j3
../../.venv/bin/ansible-playbook \
  tests/integration/ansible-test-j3.yml -e instance_state=absent
incus list colima: --format csv -c ns4t
```

Expected: the first run reports `changed=true`, `instance: null`, and the CLI
reports “Instance not found”. The second run reports `changed=false`. Only the
dedicated test instance is deleted.

## Error handling checks

Run these after the delete test, while `ansible-test-j3` is absent. Each
command is expected to return a non-zero Ansible exit status and the displayed
error. These tests do not leave an instance behind.

Missing source:

```sh
../../.venv/bin/ansible-playbook \
  tests/integration/ansible-test-j3.yml \
  -e instance_state=present -e instance_source_enabled=false
```

Expected error: `source is required to create a missing Incus instance`.

Invalid image fingerprint:

```sh
../../.venv/bin/ansible-playbook \
  tests/integration/ansible-test-j3.yml \
  -e instance_state=present \
  -e '{"image_source":{"type":"image","fingerprint":"0000000000000000000000000000000000000000000000000000000000000000"}}'
```

Expected error from the Incus API: `Image not provided for instance creation`.

Safe unavailable-daemon simulation:

```sh
INCUS_SOCKET=/tmp/insible-incus-socket-does-not-exist \
  ../../.venv/bin/ansible-playbook \
  tests/integration/ansible-test-j3.yml -e instance_state=started
```

Expected error: `Could not communicate with the Incus API`. This points the
module at a deliberately nonexistent socket; it does not stop or disrupt the
real Incus daemon. Verify that no instance was left behind:

```sh
incus info colima:ansible-test-j3
incus list colima: --format csv -c ns4t
```

## Results recorded on 2026-12-17

The tests were run using the collection built from this checkout and installed
to a fresh temporary path. `ansible-doc` resolved
`incus_instance.py` from that installed archive. The existing read-only smoke
playbook also completed successfully against the same socket, returned API
version `1.0`, and reported `changed=0`.

| Test | Expected | Actual |
| --- | --- | --- |
| A — create `present` | `changed=true`; instance exists, stopped, container, aarch64 | Passed. Ansible reported `changed=true`; `incus info` showed `STOPPED`, `container`, `aarch64`. |
| B — repeat `present` | `changed=false` | Passed; the instance remained stopped. |
| C — start | `changed=true`; Incus reports running | Passed; `incus info` showed `RUNNING`. |
| C — repeat `started` | `changed=false` | Passed; instance remained running. |
| D — stop | `changed=true`; Incus reports stopped | Passed; `incus info` showed `STOPPED`. |
| D — repeat `stopped` | `changed=false` | Passed. |
| E — check `started` while stopped | Predict `changed=true`; do not start | Passed; Ansible predicted a change and direct Incus status remained `STOPPED`. |
| E — check `stopped` while stopped | Predict `changed=false` | Passed; direct Incus status remained `STOPPED`. |
| F — delete | `changed=true`; instance absent | Passed; CLI returned “Instance not found”. |
| F — repeat `absent` | `changed=false` | Passed. |
| G — missing source | Clear failure; no instance created | Passed; `source is required to create a missing Incus instance`. |
| G — invalid fingerprint | Incus API failure; no instance created | Passed; `Image not provided for instance creation`. |
| G — unavailable socket | Clear connection failure without disrupting daemon | Passed using the nonexistent socket; `Could not communicate with the Incus API`. |

The actual created instance used image fingerprint
`281728400fc283136bb717f81fae471ffaaf68a8c95652aa833087df5edc60c3`. Its
expanded configuration showed profile `default`, root disk pool `default`,
and the Ubuntu Noble arm64 image properties. After the test, the only listed
instance was the pre-existing `test`, still running. The Ubuntu image remains
cached locally.

Representative output from the archive-installed collection:

```text
TASK [Manage the dedicated J3 integration-test container]
changed: [localhost]
...
"msg": {
    "changed": true,
    "instance_type": "container",
    "status": "Stopped"
}
PLAY RECAP
localhost : ok=3 changed=1 unreachable=0 failed=0

# Repeated present / started / stopped, respectively:
"changed": false, "instance_type": "container", "status": "Stopped"
"changed": false, "instance_type": "container", "status": "Running"
"changed": false, "instance_type": "container", "status": "Stopped"

# Check mode while stopped:
"changed": true, "instance_type": "container", "status": "Stopped"
"changed": false, "instance_type": "container", "status": "Stopped"

# Direct Incus checks:
Name: ansible-test-j3
Status: RUNNING
Type: container
Architecture: aarch64

# After absent:
Error: Failed to fetch instance "ansible-test-j3" in project "default": Instance not found
```

The error-path playbook runs exited with status 2 and emitted, respectively:
`source is required to create a missing Incus instance`, `Image not provided
for instance creation`, and `Could not communicate with the Incus API`. The
final `incus list` contained only `test`.

### Issue encountered

The first delete run failed before making an API mutation because the test
playbook passed `source` together with `state: absent`. The module correctly
rejected that invalid argument combination with
`source cannot be provided when state is absent`. The playbook was corrected
to omit `source` for `absent`, and deletion plus repeated-absence tests then
passed against the built, installed collection.

An initial temporary collection installation was also skipped because Ansible
detected version `0.1.0` globally. Re-running the install with `--force` into
the unique temporary path fixed the setup without overwriting the global
installation.

## Reproduce the complete procedure

In a new shell, from `imt_atlantique/incus`, follow the preparation, image
cache, build/install, and smoke-test commands above. Then run the lifecycle
commands in order A, B, C1, C2, D1, D2, E1, E2, F1, F2, followed by G1–G3.
Confirm the dedicated name is absent before beginning. The image is intentionally
retained; the only resource lifecycle cleanup is deleting
`ansible-test-j3` through the module.

## Limitations

- The unavailable-daemon case was simulated with a nonexistent socket. The
  running daemon was deliberately not stopped or disrupted.
- The test covers local Unix-socket access and a container, not remote HTTPS,
  mutual TLS, virtual machines, or arbitrary instance configuration.
- The integration tests do not install packages or run workload checks inside
  the Ubuntu container; they validate Incus lifecycle and returned state.
- The procedure uses `ansible-playbook` and direct Incus CLI checks. It does
  not run `ansible-test` sanity or units; unit tests, `ansible-doc`, collection
  build/install, and the real playbook were run separately.
- Colima was already running, so the start command was documented but not
  executed.
- The repository's broader decisions (collection destination, supported
  versions, VM support, and CI policy) remain outside this integration test.
