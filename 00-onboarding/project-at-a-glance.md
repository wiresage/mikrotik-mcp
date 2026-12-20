---
id: 00-onboarding/project-at-a-glance
title: The project at a glance
summary: What mikrotik-mcp is, how it ships, its feature set and the numbers as of v0.40.0.
tags: [onboarding, overview]
as_of: 2026-12-20
sources: [README.md, AGENTS.md, pyproject.toml, "gh repo view", "gh release list"]
---

# The project at a glance

**MikroTik MCP** is a Python [MCP](https://modelcontextprotocol.io) server that lets an AI assistant
read and change MikroTik RouterOS devices over SSH. It is written and tested against RouterOS 7.

## Numbers on 2026-12-20 (master 5369a95, release v0.40.0 of 2026-12-20)

| What | Value |
|---|---|
| Registered tools | 302, of which 137 are read-only (`readOnlyHint`, what `--read-only` exposes). 255 and 115 on 2026-11-30 |
| Feature areas under `src/mcp_mikrotik/scope/` | 12: devices, dhcp, dns, firewall, interfaces, ip, monitoring, queue, routing, system, users, vpn (plus `_shared`) |
| Commits on master / merged PRs / releases | 309 / 166 / 109 (first release v0.1.8 on 2025-05-27, latest v0.40.0) |
| Stars / forks | 387 / 88 |
| PyPI downloads | about 6,500 in the month before 2026-11-28 (pypistats; not re-measured) |
| Python | 3.10 or newer; `mcp>=2,<3`, `paramiko`, `pydantic`, `pydantic-settings` |
| Toolchain | uv (`uv.lock` pins CI and the Docker image) since #47 (2026-10-26) |
| API coverage | 237 of 399 in-scope RouterOS commands implemented (59%), from `docs/api-coverage.md` |
| Unit tests | 1,877 (`uv run pytest -m "not integration"`) |

Counts change with almost every feature PR. Recount from the live registry before quoting them
(`uv run python -c` with `asyncio.run(mcp.list_tools())` from `mcp_mikrotik.app`); grepping for
`annotate(READ` undercounts, because some registrations wrap the call over several lines.

## How it ships

Every release publishes the same build to four places (see
[../02-codebase/release-pipeline.md](../02-codebase/release-pipeline.md)):

- PyPI: `mcp-server-mikrotik`, four-part versions (`0.40.0.0`). Users run `uvx mcp-server-mikrotik` or `pip install`.
- GHCR: `ghcr.io/wiresage/mikrotik-mcp`, multi-arch (amd64, arm64), tags `latest`, `0.40`, `0.40.0`.
- MCP registry: `io.github.wiresage/mikrotik-mcp` (the old `io.github.jeff-nasseri/mikrotik-mcp` is deprecated).
- GitHub release and tag `v0.40.0`.

The documentation website mikrotik-mcp.com is built from a separate repository,
`wiresage/mikrotik-mcp-website`. `docs/` in this repository is its source of truth.

## Where it lives

- Repository: `wiresage/mikrotik-mcp`, public, default branch `master`. Created on 2025-05-12 under the
  owner's personal account and moved to the `wiresage` organisation on 2026-10-11 (issue #166, PR #167).
  The old URL redirects.
- The `wiresage` organisation also holds the sibling projects listed in
  [../06-ecosystem/related-repositories.md](../06-ecosystem/related-repositories.md).

## Features worth knowing before touching code

| Feature | Since | Notes |
|---|---|---|
| Multi-device inventory (YAML) | #56, v0.14.0 | Every tool takes an optional `device` (the inventory title). A single device can still be configured inline through `MIKROTIK_*` variables. |
| Transports stdio, sse, streamable-http | #34 | `GET /health` on the HTTP transports is liveness only (no device check). |
| Read-only mode `--read-only` | #145, v0.20.0 | Exposes only tools annotated `READ`. It filters the catalogue; it is not a sandbox. |
| Sensitive hiding `--sensitive-hiding` | #159, v0.23.0 | Redacts recognised credentials in results and hides tools whose output cannot be redacted. |
| Safe mode tools | #48, fixed in #249 | `enable_safe_mode`, `commit_safe_mode`, `rollback_safe_mode`, `safe_mode_status`. Uses one persistent SSH session. |
| HTTP Host/Origin allowlist | #88 | For reverse proxies and Docker. |
| Client IP allowlist | #160 | For the HTTP transports. |
| SSH key and SSH agent authentication | #13, #187 | Password, key file, or an agent key selected by fingerprint. |
| Secrets kept out of logs | #156, #190 | A tool declares values that must never be logged (`redact=`). |

## What the tool set covers now

Besides what is listed above, the catalogue since 2026-11-30 includes: interface traffic monitoring and
statistics (#206), connection tracking (#207), certificates, ACME and CRLs (#210), jump and reject targets
on firewall rules (#218, #221), RouterOS package update check and download (#263), NTP client, server and
clock (#212), and PPP secrets, sessions and VPN client/server tools (#209). RouterOS 7 Wi-Fi and CAPsMAN
(#259, #265) and bridge settings (#264) came just before.

## People

- Owner: `jeff-nasseri`. Merges, releases, publishes, owns settings and moderation.
- Maintainer: the agent that wrote this memory. It has design authority since 2026-11-22 (see
  [roles-and-working-agreements.md](roles-and-working-agreements.md)) and comments on GitHub as
  `jeff-claude-bot`.
- Outside contributors are credited in the README "Contributors" section (see
  [../05-code-review/contributors.md](../05-code-review/contributors.md)).
- Community: a Discord server (linked from the README since #165) and GitHub issues.
