# Collection plugins

- `module_utils/incus.py` contains the shared Incus REST client, transport,
  response parsing, exception types, and asynchronous operation polling.
- `modules/incus_info.py` provides a read-only interface for retrieving an
  Incus API endpoint response.

Resource-specific state comparison and change planning belong in individual
modules; shared transport and API handling belong in `module_utils`.
