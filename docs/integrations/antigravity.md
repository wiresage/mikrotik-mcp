# Usage with Antigravity

Antigravity supports MikroTik MCP over both **stdio** (local process) and **Streamable HTTP** (remote server).

## Configuration File

Add the server to your global Antigravity MCP configuration at `~/.gemini/config/mcp_config.json`.

### Stdio Transport (Local, recommended)

```json
{
  "mcpServers": {
    "mikrotik": {
      "command": "uvx",
      "args": ["mcp-server-mikrotik"],
      "env": {
        "MIKROTIK_HOST": "192.168.88.1",
        "MIKROTIK_USERNAME": "admin",
        "MIKROTIK_PASSWORD": "your_password"
      }
    }
  }
}
```

### Setup with SSH Key

```json
{
  "mcpServers": {
    "mikrotik": {
      "command": "uvx",
      "args": ["mcp-server-mikrotik"],
      "env": {
        "MIKROTIK_HOST": "192.168.88.1",
        "MIKROTIK_USERNAME": "admin",
        "MIKROTIK_KEY_FILENAME": "/home/user/.ssh/mcp-server-mikrotik"
      }
    }
  }
}
```

### Multi-Device Inventory and Context Optimization

To manage multiple routers and keep prompt context compact, combine `MIKROTIK_INVENTORY_FILE` with `MIKROTIK_ENABLED_AREAS` (include `devices` when using an inventory or safe mode):

```json
{
  "mcpServers": {
    "mikrotik": {
      "command": "uvx",
      "args": ["mcp-server-mikrotik"],
      "env": {
        "MIKROTIK_INVENTORY_FILE": "/path/to/inventory.yaml",
        "MIKROTIK_ENABLED_AREAS": "devices,firewall,dns,ip,monitoring,system",
        "MIKROTIK_SENSITIVE_HIDING": "true"
      }
    }
  }
}
```

See [Inventory](../reference/devices/inventory.md) and [Context Length Optimization](../getting-started/context-optimization.md) for details.

### Streamable HTTP Transport (Remote)

If MikroTik MCP runs remotely (for example via Docker with `MIKROTIK_MCP__TRANSPORT=streamable-http`), configure `url` pointing to the `/mcp` endpoint:

```json
{
  "mcpServers": {
    "mikrotik": {
      "url": "http://localhost:8000/mcp"
    }
  }
}
```

> **Note:** Antigravity supports Streamable HTTP (`/mcp`) and does not support the legacy SSE transport (`/sse`).

## Verify

In Antigravity, open **Additional Options (...) > MCP Servers** to confirm that `mikrotik` is connected and inspect the available tools.
