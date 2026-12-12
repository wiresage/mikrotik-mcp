# Container Management

Manage RouterOS containers by configured name. The initial tool set supports listing, creation, a limited set of configuration changes, starting, stopping and removing containers.

## Tools

- `list_containers` — list detailed container state, or look up one exact name.
- `create_container` — create from exactly one remote registry image or uploaded RouterOS image archive.
- `update_container` — change `start-on-boot`, `logging` and `comment`.
- `start_container` / `stop_container` — request a lifecycle transition and return the state reported by RouterOS immediately afterward. A start request may still be downloading, extracting or starting.
- `remove_container` — remove only after RouterOS reports the target is stopped.

Container names and veth interface names are validated before command construction. Image names and RouterOS paths are restricted to conservative character sets. Creation requires an existing `/interface/veth` and, for an archive, the archive must already be uploaded to the router. Use external storage for image layers and root directories.

## RouterOS prerequisites and safety

The `container` package must be installed and container mode enabled in device-mode. RouterOS requires physical confirmation to enable the feature; these tools do not enable it. Third-party images execute on the router and can increase the attack surface. Check image provenance, CPU architecture, available storage and network exposure before creating or starting one.

Removal is destructive and is blocked unless the returned entry clearly shows a stopped state. This first increment does not implement registry credentials, env or mount lists, shell access, kill, image update/repull, resource limits or network/firewall configuration. See the [implementation assessment and roadmap](../../articles/container-roadmap.md).

## RouterOS references

- [Container manual](https://manual.mikrotik.com/docs/containers/)
- [Container CLI reference](https://manual.mikrotik.com/docs/cli-reference/container/)
- [Device-mode](https://manual.mikrotik.com/docs/system/device-mode/)
