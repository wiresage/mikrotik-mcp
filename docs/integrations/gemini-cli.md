# Usage with Gemini CLI

## Quick Setup

Add the server with `gemini mcp add` using environment variables (recommended, keeps credentials out of the command line):

```bash
gemini mcp add mikrotik uvx mcp-server-mikrotik \
  -e MIKROTIK_HOST=192.168.88.1 \
  -e MIKROTIK_USERNAME=admin \
  -e MIKROTIK_PASSWORD=your_password
```

## Configuration via `settings.json`

You can also configure the server directly in `~/.gemini/settings.json` (user-wide) or `.gemini/settings.json` (project-specific):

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

## Setup with SSH Key

1. Generate a dedicated key and import it on your MikroTik router:

   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/mcp-server-mikrotik -N "" -C "mcp-server-mikrotik"
   scp ~/.ssh/mcp-server-mikrotik.pub admin@192.168.88.1:/
   ssh admin@192.168.88.1 "/user ssh-keys import public-key-file=mcp-server-mikrotik.pub user=admin"
   ```

2. Add the server to Gemini CLI:

   ```bash
   gemini mcp add mikrotik uvx mcp-server-mikrotik \
     -e MIKROTIK_HOST=192.168.88.1 \
     -e MIKROTIK_USERNAME=admin \
     -e MIKROTIK_KEY_FILENAME="$HOME/.ssh/mcp-server-mikrotik"
   ```

## Limiting Context Size

MikroTik MCP exposes tools across 12 RouterOS areas. To reduce token usage, restrict the server to the areas you need with `MIKROTIK_ENABLED_AREAS` (and optionally `MIKROTIK_READ_ONLY=true`):

```json
{
  "mcpServers": {
    "mikrotik": {
      "command": "uvx",
      "args": ["mcp-server-mikrotik"],
      "env": {
        "MIKROTIK_HOST": "192.168.88.1",
        "MIKROTIK_USERNAME": "admin",
        "MIKROTIK_PASSWORD": "your_password",
        "MIKROTIK_ENABLED_AREAS": "devices,firewall,dns,ip,system"
      }
    }
  }
}
```

See [Context Length Optimization](../getting-started/context-optimization.md) for all available areas.

## Remote Server (Streamable HTTP)

If MikroTik MCP is running remotely (for example in Docker with `MIKROTIK_MCP__TRANSPORT=streamable-http`), point Gemini CLI to the `/mcp` endpoint:

```bash
gemini mcp add --transport http mikrotik http://localhost:8000/mcp
```

Or in `~/.gemini/settings.json`:

```json
{
  "mcpServers": {
    "mikrotik": {
      "httpUrl": "http://localhost:8000/mcp"
    }
  }
}
```

## Verify and Manage

Inside Gemini CLI, run `/mcp` to check that the server is connected and its tools are loaded.

From the terminal:

```bash
gemini mcp list            # list configured MCP servers
gemini mcp remove mikrotik # remove the server
```
