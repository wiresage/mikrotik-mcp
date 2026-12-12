# Container Global Settings

These tools manage `/container/config` for all containers on one RouterOS device.

## `get_container_config`

Reads the registry URL, image extraction directory, global soft memory limit and registry username. The registry password is deliberately excluded from the readback whitelist.

## `update_container_config`

Provide one or more of:

| Argument | RouterOS property | Notes |
|---|---|---|
| `registry_url` | `registry-url` | HTTPS URL only; embedded credentials, query strings and fragments are rejected. |
| `tmpdir` | `tmpdir` | RouterOS path for extracting downloaded images; external storage is recommended. |
| `layer_dir` | `layer-dir` | Shared image layer storage directory; external storage is recommended. |
| `memory_high` | `memory-high` | Positive integer in bytes. |
| `memory_max` | `memory-max` | At least 1,000,000 bytes. RouterOS may kill a container that exceeds this hard limit. |
| `swap_max` | `swap-max` | Positive integer in bytes; requires RouterOS swap to be enabled in device-mode. |
| `username` | `username` | Registry authentication username. |
| `password` | `password` | Registry password; connector logs and notifications redact both raw and RouterOS-escaped forms. It is never read back. |

The tool reports RouterOS refusals and reads back only non-secret settings. For a password-only update, it confirms command completion without claiming to verify the credential because RouterOS intentionally does not return it.

RouterOS 7.25 supports the full set above. Setting `swap_max` does not enable swap; the device-mode prerequisite must be enabled and physically confirmed by an administrator.
