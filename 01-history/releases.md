---
id: 01-history/releases
title: Release milestones
summary: Which release shipped which milestone, and the release incidents worth remembering.
tags: [history, release]
as_of: 2026-12-20
sources: ["gh release list", "git tag --contains", "#60", "#62", "#103", "#162", "#180"]
---

# Release milestones

109 releases between v0.1.8 (2025-05-27) and v0.40.0 (2026-12-20). How a merge becomes a release is in
[../02-codebase/release-pipeline.md](../02-codebase/release-pipeline.md).

| Release | Date | What it first shipped |
|---|---|---|
| v0.8.0 | 2026-05-25 | MCP registry publishing from CI (#64) |
| v0.10.0 | 2026-05-31 | Multi-arch GHCR image (#87) |
| v0.13.0 | 2026-08-05 | mcp 2.0 (`MCPServer`) migration (#102) |
| v0.14.0 | 2026-08-09 | Multi-device inventory (#56) |
| v0.20.0 | 2026-09-20 | Read-only mode (#145) |
| v0.23.0 | 2026-09-23 | Sensitive hiding (#159) |
| v0.23.3 | 2026-09-30 | Release only on shipped changes (#162) |
| v0.24.1 | 2026-10-11 | First release under `wiresage` (#167) |
| v0.24.5 | 2026-10-18 | Queued release workflows (#180) |
| v0.26.0 | 2026-10-23 | SSH agent authentication (#187) |
| v0.26.2 | 2026-10-26 | uv toolchain (#47); the subject of the first full health check |
| v0.27.0 | 2026-11-05 | API coverage manifest (#192), bridge VLAN and PVID tools (#127) |
| v0.28.0 | 2026-11-10 | Firewall raw tools (#188) |
| v0.29.0 | 2026-11-14 | Diagnostics tools (#191) |
| v0.29.2 | 2026-11-15 | Explicit annotation hints (#225) |
| v0.29.4 | 2026-11-15 | Free-text escaping in write tools (#196) |
| v0.29.5 | 2026-11-18 | Scope split into feature areas (#224) |
| v0.29.6 | 2026-11-19 | Write-tool truthfulness contract (#245) |
| v0.29.7 | 2026-11-22 | Safe-mode commit fix (#249) |
| v0.29.8 | 2026-11-22 | Docker `--help` exit code (#232) |
| v0.30.0 | 2026-11-26 | Wireless monitors and active channel (#229) |
| v0.31.0 | 2026-11-28 | STP/RSTP and trust on bridge ports (#257) |
| v0.32.0 | 2026-11-28 | RouterOS 7 Wi-Fi tools fixed (#259) |
| v0.33.0 | 2026-11-29 | CAPsMAN tools (#265) |
| v0.34.0 | 2026-11-29 | `list_bridges`, `update_bridge` (#264) |
| v0.34.1 | 2026-12-13 | Three tools found broken by the v0.34.0 health check (#271) |
| v0.35.0 | 2026-12-13 | Interface traffic monitoring and statistics (#206) |
| v0.36.0 | 2026-12-13 | Connection tracking (#207); also carries the contract-test change #272 |
| v0.37.0 | 2026-12-13 | Certificates, ACME and CRLs (#210) |
| v0.37.1 | 2026-12-19 | `jump_target` on IPv4 filter and NAT rules (#218); also carries the tests-only #273 |
| v0.37.2 | 2026-12-20 | `reject_with` on filter rules (#221) |
| v0.38.0 | 2026-12-20 | Package update check and download (#263) |
| v0.39.0 | 2026-12-20 | NTP client, server and clock (#212) |
| v0.40.0 | 2026-12-20 | PPP secrets, sessions and VPN client/server tools (#209) |

A stray tag literally named `v` exists from an early pipeline run; ignore it when mapping commits to releases.

Tests-only PRs (#272, #273) do not release; the first tag that contains them is the next release.

## Incidents worth remembering

- **Version did not move (2026-05-25).** A merge left the version at 0.6 and the PyPI upload failed as a
  duplicate. Fixed by stable tags and `next-version` in `GitVersion.yml` (#60), and by exposing the
  computed version from the version job (#62).
- **Version inside the image (2026-08-05).** The image reported a different version from the release.
  The release version is now baked into the image at build time (#103).
- **Docs-only merges released (2026-09-26).** Every merge produced a release, even README edits. Since
  #162, only changes to shipped files release.
- **Release race (2026-10-18).** Merges landing seconds apart computed the same version. The first run
  uploaded to PyPI, the others skipped the upload with only a warning and then failed on the tag and the
  registry. Result: PyPI 0.24.3.0 and 0.24.4.0 lacked fixes that Docker `latest` had. Fixed by queueing
  the release workflows (#180). Cancelled runs in Actions are expected since then.
- **Plain `uvx` stays old.** `uvx mcp-server-mikrotik` reuses its cached environment, so a client kept
  running 0.29.5 an hour after 0.29.6 shipped. `uvx mcp-server-mikrotik@latest` follows releases.
