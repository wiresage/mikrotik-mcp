# Container Environment Lists

Manage `/container/envs` entries consumed by containers through `envlists`.

| Tool | Purpose |
|---|---|
| `list_container_envs` | Lists `list` and `key` only; variable values are excluded from the RouterOS `proplist`. |
| `create_container_env` | Adds one `list_name`, `key` and `value`. |
| `update_container_env` | Changes a value for an existing `list_name` and `key`. |
| `remove_container_env` | Removes the selected variable. |

Variable values are treated as secrets whether or not their key looks sensitive: both the raw value and RouterOS-escaped form are redacted from connector command logs and notifications. Tool responses never include values. Text values are escaped with the shared RouterOS quoting helper; control characters are rejected.

List names and keys are validated before command construction. Each targeted write checks that the entry exists (or does not exist for add), reports any RouterOS output as refusal, and verifies the resulting count.
