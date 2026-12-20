---
id: 02-codebase/architecture
title: Architecture
summary: How a tool call travels from the MCP client to a router and back, and what each module of src/mcp_mikrotik does.
tags: [codebase, architecture, onboarding, code-review]
as_of: 2026-12-20
sources: [AGENTS.md, "src/mcp_mikrotik/*.py", "#56", "#88", "#145", "#156", "#159", "#160", "#172", "#224", "#249"]
---

# Architecture

`AGENTS.md` has the file map. This page explains how the pieces work together.

## The path of one tool call

```
MCP client ──stdio | sse | streamable-http──▶ server.py ─▶ configured_mcp_server.py
                                                           (read-only filter, sensitive hiding,
                                                            IP allowlist; Host/Origin checks in http_security.py)
   ▼
app.py: MCPServer instance `mcp`, annotation presets, imports one package per area
   ▼
scope/<area>/<module>.py: the tool function
   validates arguments (Literal, Field ranges, anchored regexes), quotes free text (_shared/quoting.py),
   builds ONE RouterOS console command string
   ▼
connector.execute_mikrotik_command(cmd, ctx, device=device, redact=[...])
   resolves the device from the inventory, logs the command (secrets redacted) to the server log
   and to the client as a notification, opens a FRESH SSH connection, runs the command, returns stdout
   ▼
the tool interprets the text: any output from a write is a refusal (_shared/results.py),
   confirms the change with a count or read-back, and returns a plain string to the model
```

## Modules

| Module | Role |
|---|---|
| `server.py` | Entry point. Parses the CLI, picks the transport, starts the server. |
| `config.py` | pydantic-settings. Every `MIKROTIK_*` variable has a CLI flag. Defaults: transport `stdio`, `command_timeout` 180 s, read-only and sensitive hiding off. |
| `app.py` | The `mcp` server instance, the annotation presets `READ`, `WRITE`, `WRITE_IDEMPOTENT`, `DESTRUCTIVE`, `DANGEROUS`, `annotate()`, and one import per area package. |
| `configured_mcp_server.py` | Applies `--read-only` (only `READ` tools are listed and callable), `--sensitive-hiding` (redaction through `sensitive.py`, and `SENSITIVE_TOOLS` hidden), and the client IP allowlist. |
| `http_security.py` | Host/Origin allowlists (DNS-rebinding protection) and IP allowlist parsing for the HTTP transports. |
| `inventory.py` | Multi-device inventory (YAML file or inline single device). Titles match case-insensitively; with several devices `device` is required and an unknown title lists the valid ones. |
| `connector.py` | `execute_mikrotik_command()`: one fresh SSH connection per command, logging with redaction, command timeout. Also SFTP upload and download. |
| `mikrotik_ssh_client.py` | paramiko client: password, key file or SSH agent key; banner and connect timeouts; output decoding with fallbacks for non-UTF-8 bytes (#61). |
| `safe_mode.py` | The one persistent SSH session that RouterOS safe mode needs. Commit waits until RouterOS releases safe mode; output is read between per-call markers (#249). |
| `sensitive.py` | Recognises and redacts credentials in output when sensitive hiding is on. |
| `scope/_shared/` | `quoting.py` (`ros_quoted`), `selectors.py` (positions resolved to `*ids` with `:pick`), `results.py` (`refused`, `no_such_item`, `is_missing`). |
| `scope/<area>/` | The tools, one module per RouterOS menu family. Areas: devices, dhcp, dns, firewall, interfaces, ip, monitoring, queue, routing, system, users, vpn. |

## Properties that shape every change

- **Stateless commands.** Each command opens its own SSH connection, so RouterOS print positions
  (`0`, `1`, ...) from one command are meaningless in the next. Tools use `*hex` ids or resolve a
  position with `:pick [find] N` inside the same command (`_shared/selectors.py`). Only safe mode keeps
  a session.
- **One command per call where possible.** Reads that need several values use one scripted command
  (`:put ("a=" . [get ...])`) instead of several round trips; each SSH connection costs time.
- **Everything the tool builds is logged**, and the log reaches the client. A secret must be passed in
  `redact=`, in both its raw and its escaped form (#156).
- **Results are text.** Tools return strings, including refusals ("Failed to ...", "... not found").
  Only the safe-mode enable and commit tools raise `ToolError`. See
  [../01-history/decisions.md](../01-history/decisions.md).
- **The catalogue is a cost.** Docstrings and schemas of all tools go to the model with every request:
  about 267 KB, roughly 67,000 tokens, measured after #265 (253 tools), and about 103 KB with
  `--read-only`. It has grown with the 49 tools added since (302 tools, 137 read-only on 2026-12-20) and has not
  been measured again. Keep docstrings short. `scripts/catalogue_size.py` (from #256, open) measures it.
- **Transports.** stdio is the default. sse and streamable-http serve `GET /health` (liveness only) and
  need the Host/Origin allowlist behind proxies or Docker. The HTTP transports have no caller
  authentication of their own; `SECURITY.md` says so. Use the IP allowlist or a proxy.
- **Docker.** The entrypoint passes configuration through `MIKROTIK_*` variables and refuses unknown
  `--` options; `--help` exits 0 (#232). The image runs as `mcpuser` (uid 1000).
- **Version reporting.** `__version__` comes from the installed package metadata (#63). The
  `initialize` answer's `serverInfo.version` is still empty (#235, open).

## Where new code goes

The layout rules (`AGENTS.md` "Where code goes") are enforced by `tests/unit/scope/test_layout.py`:
module in its area's package, named after its RouterOS menu without repeating the area; added one name
per line to the area's `__init__.py`; areas never import each other; per-area helpers are `_name.py`,
shared ones go to `scope/_shared/`. A new area is a new package plus one import line in `app.py`.
