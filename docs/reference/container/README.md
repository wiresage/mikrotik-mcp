# Container Management

Manage RouterOS containers by configured name. The area contains the core lifecycle tools and the configuration, environment and mount resource modules.

## Tools

- `list_containers` — list detailed container state, or look up one exact name.
- `create_container` — create from exactly one remote registry image or uploaded RouterOS image archive.
- `update_container` — change `start-on-boot`, `logging` and `comment`.
- `start_container` / `stop_container` — request a lifecycle transition and return the state reported by RouterOS immediately afterward. A start request may still be downloading, extracting or starting.
- `remove_container` — remove only after RouterOS reports the target is stopped.
- [Container lifecycle](container.md) — discovery, creation, supported settings, start/stop and removal.
- [Global settings](config.md) — read/update registry URL, extraction path, memory high limit, and registry credentials.
- [Environment lists](envs.md) — add, update, list and remove environment variable entries; values are never returned.
- [Mount lists](mounts.md) — add, update, list and remove RouterOS directory mounts.

Container names and veth interface names are validated before command construction. Image names and RouterOS paths are restricted to conservative character sets. Creation requires an existing `/interface/veth` and, for an archive, the archive must already be uploaded to the router. Use external storage for image layers and root directories.

## RouterOS prerequisites and safety

The `container` package must be installed and container mode enabled in device-mode. RouterOS requires physical confirmation to enable the feature; these tools do not enable it. Third-party images execute on the router and can increase the attack surface. Check image provenance, CPU architecture, available storage and network exposure before creating or starting one.

Removal is destructive and is blocked unless the returned entry clearly shows a stopped state. This increment does not implement shell access, kill, image update/repull, full per-container resource limits or network/firewall configuration. See the [implementation assessment and roadmap](../../articles/container-roadmap.md).

## RouterOS references

- [RouterOS 7.25 Container manual](https://manual.mikrotik.com/docs/7.25/containers/)
- [RouterOS 7.25 Container CLI reference](https://manual.mikrotik.com/docs/7.25/cli-reference/container/)
- [RouterOS 7.25 Device-mode](https://manual.mikrotik.com/docs/7.25/cli-reference/system/device-mode/)
