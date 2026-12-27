# Connection reuse

By default the server opens a new SSH connection for every command and closes it afterwards. That keeps callers fully
isolated, but the router logs a login and a logout for each command, and one tool call often runs two commands: the
change, then a read to confirm it. On a busy day those `account` lines can push older entries out of the router's log.

Connection reuse keeps the connection open and runs the next commands on it. It is **off by default**. In a 10-call
WireGuard setup on RouterOS 7.25.3, the router logged 15 logins without it and 1 with it.

## Turn it on

Set `MIKROTIK_CONNECTION_REUSE=true`, or pass `--connection-reuse`. For Claude Desktop:

```json
{
  "mcpServers": {
    "mikrotik": {
      "command": "uvx",
      "args": ["mcp-server-mikrotik", "--host", "<HOST>", "--username", "<USERNAME>", "--password", "<PASSWORD>"],
      "env": { "MIKROTIK_CONNECTION_REUSE": "true" }
    }
  }
}
```

| Flag | Environment variable | Meaning | Default |
|---|---|---|---|
| `--connection-reuse` | `MIKROTIK_CONNECTION_REUSE` | Reuse SSH connections | `false` |
| `--pool-size` | `MIKROTIK_POOL_SIZE` | Most connections kept per device, 1 to 8 | `1` |
| `--idle-timeout` | `MIKROTIK_IDLE_TIMEOUT` | Seconds an unused connection is kept; `0` disables this limit | `300` |
| `--keepalive` | `MIKROTIK_KEEPALIVE` | Seconds between SSH keepalive packets; `0` disables them | `30` |

## How it works

```text
reuse off:   every command:  log in → run → log out

reuse on:    first command   log in → run
             next commands            run      same connection, a new channel each
             later                    log out  after it has been idle, or is 5 minutes old
```

- A connection is opened only when a command needs one. `--pool-size` is a maximum, not a number opened at start.
- A connection is lent to **one command at a time**. With the default size of 1, commands sent to the same device in
  parallel take turns. With a larger size they run side by side, one connection each.
- Every device has its own pool. Commands that ask for a wider console (some diagnostics do) use a different SSH login
  and so a connection of their own.
- [Safe mode](../reference/devices/safe-mode.md) already holds its own session and is not affected.
- A command that is cancelled while it waits for a connection is not sent.

## How long a connection lives

- It is closed after `--idle-timeout` seconds without use.
- It is replaced once it is **5 minutes old**, even if it is busy. RouterOS does not end an open session when you disable
  a user or lower its group, so this bounds how long the old rights last. To cut access at once, also log the session
  out on the router (`/user active request-logout`) or restart the server.
- Before a connection is reused, the server opens the channel for the command. If the router does not answer within
  5 seconds (rebooted, power cycled, or a NAT entry expired), the server logs in again. Nothing has been sent at that
  point, so no command runs twice.
- A command that was already sent is never replayed. If the link dies while it runs, the call ends as it would without
  reuse, at the latest after `--command-timeout`.

## Before you turn it on

- Waiting callers share a fate that separate connections do not: a long command (an export, `torch`, a large download)
  holds its connection until it ends. Raise `--pool-size` if those run alongside ordinary reads.
- If a device is unreachable, calls waiting for it fail one after another instead of all at once.
- Several clients of one HTTP server share the pool.
