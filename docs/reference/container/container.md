# Container Lifecycle

Manage `/container` entries by configured name.

| Tool | Purpose |
|---|---|
| `list_containers` | Lists detailed status, resource usage, container/image sizes, restart count and image ID, optionally for one exact name. |
| `check_container_prerequisites` | Checks container package, device-mode container permission, named veths and optional env/mount lists without changing the router. |
| `check_container_networking` | Inspects veth settings, bridge-port membership, and IPv4/IPv6 addresses for named interfaces. |
| `inspect_container_firewall` | Lists IPv4/IPv6 NAT and filter rules matching supplied interfaces or IP addresses/networks. |
| `plan_container_networking` | Builds an IPv4 veth/bridge and optional masquerade command preview without applying it. |
| `create_container` | Creates from exactly one `remote_image` or uploaded `image_file`, using one or more existing veth interfaces. It also accepts one direct mount, image transfer controls, comment, direct environment values, DNS settings, env/mount lists, runtime identity, CPU/memory/Swap/SHM limits, stop and restart policies, entrypoint, command, healthcheck, hosts and tmpfs settings. |
| `update_container` | Updates interfaces, one direct mount, image transfer controls, startup/logging/comment, direct environment values, DNS settings, env/mount lists, runtime identity, CPU/memory/Swap/SHM limits, stop and restart policies, entrypoint, command, healthcheck, hosts and tmpfs settings. |
| `set_container_serial_passthrough` | Enables or clears the documented `serial0` device mapping; other device mappings are refused. |
| `start_container` / `stop_container` | Requests a transition and returns the immediately observed RouterOS state. Starting may take time while RouterOS downloads or extracts an image. |
| `restart_container` | Restarts a running container and reports its observed state. |
| `kill_container` | Sends an explicitly selected Unix signal to the named container process; this can terminate it immediately. |
| `repull_container` | Re-pulls and extracts the configured image. |
| `update_container_image` | Replaces the configured image with the current repository version. |
| `save_container_image` | Saves the named container to an OCI archive on the router; optionally commits root-directory changes and image settings into the archive. |
| `run_container_command` | Runs one non-interactive command in a running container, with a RouterOS timeout and a 32 KiB SSH output cap. |
| `remove_container` | Removes a container only when RouterOS confirms it is stopped or in the non-running download/extract failed state; this tool is destructive. |

Names, interface identifiers, image references and RouterOS paths are validated before a command is built. Writes report any RouterOS output as a refusal and verify creation/removal or read back the changed entry. Name-based lookups are exact.

The listing omits `env-current`, `config-json`, default command metadata and `healthcheck-status`; those fields can expose environment values, image secrets, or arbitrary probe output.

Direct `environment` entries use RouterOS `/container` `env` configuration. Values are RouterOS-escaped, redacted from command logs/notifications and omitted from readback; use `/container/envs` lists when you want to share variables across containers. `comment` is quoted. `check_certificate` and `ignore_remote_image_change` map to RouterOS image transfer controls.

`mount_entry` accepts `src`, absolute container `dst`, and optional `mode` (`rw`, `ro`, `rw,noexec`, or `ro,noexec`). It configures one direct mount; use `/container/mounts` and `mount_lists` for multiple or reusable mounts. RouterOS may initialize an absent source directory from the destination on first use, so check the source path and attached storage first.

The prerequisite check reports unreadable values as unknown. It never enables container mode; RouterOS may require physical confirmation for that device-mode change.

The networking and firewall checks are read-only. `inspect_container_firewall` uses exact configured interface/address matches; it does not evaluate rule order, address-lists, jumps, negated matchers, bridge firewall settings, or end-to-end reachability. It makes no network changes.

`plan_container_networking` follows the RouterOS 7.25 bridge-with-NAT example and validates that the veth and router addresses are distinct usable IPv4 hosts in the same CIDR subnet. Its output is a command preview only. Check for existing names, overlapping routes/addresses, firewall behavior, and rule ordering before applying the commands; inbound port forwarding and IPv6 require separate configuration.

`set_container_serial_passthrough` is a dangerous write because it exposes the router's physical serial device to container code. The target container must be stopped. Free the serial console under `/system/console` manually before enabling it. The tool manages only the documented `serial0:""` mapping and refuses to overwrite other device mappings. `privileged` remains deliberately unsupported.

`run_container_command` is marked dangerous because it executes a command inside the image. It requires a running container, defaults to `no_sh`, limits the RouterOS shell session to 1–120 seconds, and caps collected SSH output at 32 KiB. It is unavailable while Safe Mode is active and is omitted when sensitive hiding is enabled; command output may contain credentials or private data.

On RouterOS 7.25.3, a command stopped by its shell timeout can return `exited with signal 9`; the tool reports this as termination before normal completion instead of successful completion.

`default_dns_servers` overrides inherited RouterOS DNS for the container. `shm_size` sets `/dev/shm` capacity in bytes. `stop_signal` selects a signal number from 1 to 31, and `stop_time` uses RouterOS `HH:MM:SS` format.

Changing properties on a running container may restart it. `memory-max` can terminate a container that exceeds the configured limit; `swap-max` requires swap to be enabled in device-mode. `entrypoint`, `cmd` and `healthcheck_cmd` are redacted from command logs and notifications because they may contain sensitive arguments. Healthcheck intervals use RouterOS `HH:MM:SS` format; `tmpfs` entries use `SIZE@/path`, such as `64M@/tmp`, and host mappings use `hostname=IP`.

Image repull and update replace image data and may take time; use them only for a named container after reviewing the image source and persistence layout. `kill_container` requires an explicit signal number from 1 through 31.

`save_container_image` refuses to overwrite an existing archive. The saved archive can include environment values, root-directory content and RouterOS container settings. With `commit_changes=true`, RouterOS also commits root-directory content and settings into the OCI image configuration. Treat the archive as sensitive and ensure sufficient storage is available.

On the RouterOS 7.25.3 x86 CHR test image, both default and committed saves produced a downloadable non-empty tar, but inspection found no standard `index.json` or `manifest.json` (only a `blobs/sha256/layer` entry). The test confirms RouterOS save and transfer behavior; verify cross-tool OCI compatibility on the target RouterOS device before relying on it.

## Before creating a container

- Install the RouterOS `container` package and have an administrator enable container mode in device-mode. Enabling it requires physical confirmation; the MCP tools do not attempt it.
- Confirm an `/interface/veth` exists and the image archive supports the router CPU architecture. `check_container_prerequisites` reports the RouterOS architecture but cannot infer the archive's target architecture.
- Prefer attached storage for `root_dir` and image extraction. Check free space before pulling or importing a large image.
- Review image provenance and network exposure. Third-party container code executes on the router.
- For `image_file`, upload a compatible OCI archive to the router first using `upload_file` or another approved transfer method. Build/select it for the reported device architecture (for example with Podman `--arch=arm64` on an arm64 device); container creation refuses to proceed if the archive path is missing.
- For multiple interfaces, verify the veths and their bridge/network configuration first. This tool does not create or attach veth interfaces.

The create tool does not configure bridges, addresses, NAT or firewall rules. Those changes span other RouterOS areas and must be configured separately.

The RouterOS `privileged` property is deliberately unsupported in this project.
