# Container Mount Lists

Manage `/container/mounts` definitions used by a container's `mountlists` property.

| Tool | Purpose |
|---|---|
| `list_container_mounts` | Lists mount list, RouterOS source path, container destination and access mode. |
| `create_container_mount` | Adds `list_name`, `src`, `dst` and `mode` (`rw`, `ro`, `rw,noexec` or `ro,noexec`). |
| `update_container_mount` | Changes an existing mount source, destination or mode. |
| `remove_container_mount` | Removes a mount definition. |

Source and destination paths use a conservative ASCII path grammar. If a source directory does not exist, RouterOS may create it and populate it from the destination in the image; this can seed persistent data. Plan mount changes before applying them, especially for databases and application state.

Updates and removals target the exact `list_name` and destination. Writes report RouterOS refusals and verify that the intended entry exists or has been removed.
