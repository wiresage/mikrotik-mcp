# Container Management

Manage RouterOS containers by configured name. The area contains the core lifecycle tools and the configuration, environment and mount resource modules.

## Tools

- `list_containers` — list detailed container state, or look up one exact name.
- `create_container` — create from exactly one remote registry image or uploaded RouterOS image archive with supported image transfer controls, direct environment values, one direct mount, and runtime settings.
- `update_container` — change supported image transfer controls, environment values, one direct mount, network, runtime, resource, healthcheck and startup properties.
- `start_container` / `stop_container` — request a lifecycle transition and return the state reported by RouterOS immediately afterward. A start request may still be downloading, extracting or starting.
- `restart_container`, `kill_container`, `repull_container`, `update_container_image` and `save_container_image` — perform named lifecycle and image operations.
- `run_container_command` — execute one bounded non-interactive command in a running container.
- `set_container_serial_passthrough` — enable or clear the documented `serial0` mapping on a stopped container; this dangerous operation requires the RouterOS serial console to be freed manually first.
- `check_container_prerequisites`, `check_container_networking` and `inspect_container_firewall` — inspect deployment prerequisites and network configuration without making changes.
- `plan_container_networking` — generate a bridge and optional IPv4 masquerade command preview; it never sends configuration to the router.
- `remove_container` — remove only after RouterOS reports the target is stopped or in the non-running download/extract failed state.
- [Container lifecycle](container.md) — discovery, creation, supported settings, start/stop and removal.
- [Global settings](config.md) — read/update registry URL, extraction path, memory high limit, and registry credentials.
- [Environment lists](envs.md) — add, update, list and remove environment variable entries; values are never returned.
- [Mount lists](mounts.md) — add, update, list and remove RouterOS directory mounts.

Container names and veth interface names are validated before command construction. Image names and RouterOS paths are restricted to conservative character sets. Creation requires an existing `/interface/veth` and, for an archive, the archive must already be uploaded to the router. Use external storage for image layers and root directories.

## RouterOS prerequisites and safety

The `container` package must be installed and container mode enabled in device-mode. RouterOS requires physical confirmation to enable the feature; these tools do not enable it. Third-party images execute on the router and can increase the attack surface. Check image provenance, CPU architecture, available storage and network exposure before creating or starting one.

Removal is destructive and is blocked unless the returned entry clearly shows a stopped or non-running download/extract failed state. The firewall inspection returns exact interface/address matches for review; it does not prove traffic reachability or evaluate the complete rule set. `privileged` is deliberately unsupported. See the [implementation assessment and roadmap](../../articles/container-roadmap.md) for remaining work.

## RouterOS references

- [RouterOS 7.25 Container manual](https://manual.mikrotik.com/docs/7.25/containers/)
- [RouterOS 7.25 Container CLI reference](https://manual.mikrotik.com/docs/7.25/cli-reference/container/)
- [RouterOS 7.25 Device-mode](https://manual.mikrotik.com/docs/7.25/cli-reference/system/device-mode/)
