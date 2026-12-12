# Container Lifecycle

Manage `/container` entries by configured name.

| Tool | Purpose |
|---|---|
| `list_containers` | Lists detailed status and selected non-secret properties, optionally for one exact name. |
| `create_container` | Creates from exactly one `remote_image` or uploaded `image_file`, using an existing veth interface. Optional properties: `root_dir`, `start_on_boot`, and `logging`. |
| `update_container` | Updates `start_on_boot`, `logging` and `comment`. |
| `start_container` / `stop_container` | Requests a transition and returns the immediately observed RouterOS state. Starting may take time while RouterOS downloads or extracts an image. |
| `remove_container` | Removes only when the RouterOS entry is clearly stopped; this tool is destructive. |

Names, interface identifiers, image references and RouterOS paths are validated before a command is built. Writes report any RouterOS output as a refusal and verify creation/removal or read back the changed entry. Name-based lookups are exact.

## Before creating a container

- Install the RouterOS `container` package and have an administrator enable container mode in device-mode. Enabling it requires physical confirmation; the MCP tools do not attempt it.
- Confirm an `/interface/veth` exists and the image supports the router CPU architecture.
- Prefer attached storage for `root_dir` and image extraction. Check free space before pulling or importing a large image.
- Review image provenance and network exposure. Third-party container code executes on the router.
- For `image_file`, upload a compatible archive to the router first using an approved file transfer method.

The create tool does not configure bridges, addresses, NAT or firewall rules. Those changes span other RouterOS areas and must be configured separately.
