---
id: 01-history/timeline
title: Timeline
summary: How the project got here, month by month, with the pull requests behind each step (2025-05 to 2026-12-20).
tags: [history, timeline]
as_of: 2026-12-20
sources: ["gh pr list --state merged", "gh release list", "git log origin/master"]
---

# Timeline

The agent sessions started on 2026-04-26. Everything before that is reconstructed from `git log` and
the merged pull requests. Release numbers say which release first shipped a change (from `git tag --contains`).

## 2025-05 to 2026-04: before the agent sessions

- 2025-05-12: first commit. 2025-05-27: first release, v0.1.8. GitVersion-based releases from the start (#1, #10).
- 2025-06: wireless interface and security management (#2). Entry points and imports reorganised (#4, #5).
- 2025-08 to 2025-10: RouterOS test container (#14, #16), Docker support and env configuration (#18),
  `CONTRIBUTING` (#17), articles folder (#20), custom SSH key (#13).
- 2025-11 to 2025-12: security policy (#21), learning resources (#25), git tags from assemblySemVer (#26).
- 2026-02: native multi-transport (stdio, sse, streamable-http) and the FastMCP migration (#34).
- 2026-03: WireGuard tools and client config generator (#42, #43); unit tests and the PR validation pipeline (#39).
- 2026-04: safe mode with a persistent SSH session (#48); queue tools (#51, an outside contributor).

## 2026-05: registry and token cost

- Tool descriptions trimmed and title annotations added to cut the catalogue's token cost (#59).
- Versioning repaired: stable tags, `next-version`, version outputs, `__version__` (#60, #62, #63).
- Publishing to the MCP registry automated in CI (#64, v0.8.0); registry install documented (#65).
- `list/get/enable/disable` for every interface type (#67).
- A warning at start-up when a plaintext password is passed inside a container (#85, issue #50).
- Multi-arch Docker image published to GHCR (#87, v0.10.0).
- A prompt-injection filter based on LLM Guard was tried for issue #53 and dropped (see
  [decisions.md](decisions.md)).

## 2026-06 to 2026-07

- Host/Origin allowlist for the HTTP transports (#88). The Docker HEALTHCHECK was removed (issue #86).
- Docker image tags follow the release version (#89).
- PoE monitoring tools (#91); IPv6 address tools (#93).
- Real SFTP upload and download instead of a simulated transfer (#95, outside contributor).
- `mcp<2` pinned to fix a Docker crash (#99).

## 2026-08: mcp 2.0, inventory, the first big audit

- Migration to mcp 2.0 (`FastMCP` became `MCPServer`), breaking change (#102, v0.13.0). Release version
  baked into the image (#103).
- Multi-device inventory, YAML format, a fresh SSH client per use (#56, v0.14.0, issue #44). Fleet
  article, diagrams folder, articles merged into `docs/articles` (#117 to #121).
- Branching strategy documented (#122).
- Issue #104 (a long field report of broken tools) split into 12 issues labelled `validation-needed`,
  then worked through: logs rebuilt on real RouterOS syntax (#134), `export_section` made a genuine read
  (#130), the four root causes from #140 fixed (#144).
- The `@claude` interactive workflow added (#142). The bot account `jeff-claude-bot` created for review replies.

## 2026-09: contributors arrive, safety modes

- IPv6 firewall filter scope (#139) and address lists (#149) from an outside contributor.
- Interface lists in filter rules (#123), `set_wireless_passphrase` (#124), DHCP network tools (#125),
  positional rule numbers resolved to ids (#128), v7 `configuration.ssid` (#129), `ftp-policy`
  explained (#131), warning for match-less filter rules (#132), `:resolve` for DNS tests (#133),
  `routing-table` instead of v6 `routing-mark` (#155).
- Read-only mode (#145, v0.20.0), client IP allowlist (#160), sensitive hiding (#159, v0.23.0),
  write selectors (#164), DHCP lease and neighbour detail tools (#163). All from outside contributors.
- Releases only when a shipped file changes (#162, v0.23.3). README contributors section (#152).
  Discord community link (#165).

## 2026-10: new organisation, uv, first full health check

- 2026-10-11: moved to the `wiresage` organisation (#166, #167, v0.24.1). Enum values quoted in list
  filters (#169). `AGENTS.md` added (#171).
- 2026-10-15 to 2026-10-18: a fresh-install verification found nine defects, fixed in #172 to #179
  (SSH command timeout, `ctx` binding in wrappers, RouterOS 7 syntax, regexp entries, rule moves,
  "not found" on missing items, `restore_backup`). A release race found the same week was fixed by
  queueing releases (#180).
- Read-only tools for IPsec, netwatch, scheduler, system and IP services (#168), netwatch live state (#186).
- Secrets declared per tool and kept out of logs (#156); SSH agent authentication (#187, v0.26.0);
  IPsec key redaction (#190).
- 2026-10-26: migration from pip/setuptools to uv (#47, v0.26.2).
- 2026-10-27: first full health check (v0.26.2): 212 of 212 tools called on the lab. It found that free
  text broke RouterOS commands (fixed later by #196).

## 2026-11: contracts, structure, Wi-Fi

- SECURITY.md sends reports to private vulnerability reporting (#199).
- `@claude` explainer videos of pull requests (#197); README links them (#203, #204, later a badge #266).
- API coverage manifest and its checks (#192, v0.27.0). Bridge VLAN table and port PVID tools (#127, v0.27.0).
- Firewall raw tools for IPv4 and IPv6 (#188, v0.28.0); diagnostics: ping, traceroute, torch, sniffer,
  CPU profile (#191, v0.29.0).
- Explicit hints on every write preset (#225). Free text escaped in every write tool (#196, v0.29.4).
- PR demo GIF workflow (#231, #233, #236). README header and badges reworked (#234, #238).
- 2026-11-18: scope split into 12 feature areas (#224, v0.29.5). Documentation synced with the code
  (#239, #242).
- 2026-11-19: write tools stop reporting success when nothing happened, with a contract test over every
  write tool (#245, v0.29.6).
- 2026-11-22: safe-mode commit fix (#249, v0.29.7); Docker `--help` exits 0 (#232, v0.29.8); tool names
  guarded by a test (#248); Discord notifications for PR activity (#250, #252, #254).
- 2026-11-26: wireless frequency and interface monitors, active-channel annotation (#229, v0.30.0).
- 2026-11-28: STP/RSTP and DHCP-snooping trust on bridge ports (#257, v0.31.0). Health check of v0.30.0;
  its findings are in #256 (open).
- 2026-11-28: issue #255 reported that Wi-Fi setup on RouterOS 7 was unusable. Fixed by #259
  (v0.32.0); CAPsMAN tools followed in #265 (issue #260, v0.33.0).
- 2026-11-29: `list_bridges` and `update_bridge` (#264, v0.34.0). PyPI downloads badge (#261).

## 2026-11-30 to 2026-12-20: the stacked series, a new workstation

- 2026-11-30: this memory was exported to the orphan branch `agent-memory`, with a draft docs PR (#269) that points
  agents to it.
- 2026-12-13: the maintainer's workstation moved from Windows to Ubuntu. The RouterOS lab (two CHR containers) and
  a new health-check kit were rebuilt there. The first health check on the new machine (v0.34.0) found three
  broken tools, fixed in #271 (v0.34.1): `update_bridge` with `port_cost_mode` on RouterOS 7.24 (#264 had been
  merged without that fix), the PoE reads on a router without PoE, and `list_wireguard_peers` dropping columns.
- 2026-12-13: the stacked series of one outside contributor (#206 to #212) was reviewed live on both lab RouterOS
  releases, fixed on the contributor's branches and merged: interface traffic monitoring (#206, v0.35.0), connection
  tracking (#207, v0.36.0) and certificates with ACME (#210, v0.37.0). The write-tool contract test was strengthened
  (#272, #273).
- 2026-12-14: container management for RouterOS arrived as a large new PR (#270, open).
- 2026-12-16: an outside contributor filed four hardening proposals (#274 SSH host-key pinning, #275 key-only
  authentication, #276 read-only mode failing closed, #277 detecting command failures); all open.
- 2026-12-19 and 12-20: the next five PRs of the series were reviewed, fixed and merged in order: `jump_target`
  (#218, v0.37.1), `reject_with` (#221, v0.37.2), package update check and download (#263, v0.38.0), NTP and clock
  (#212, v0.39.0) and PPP/VPN (#209, v0.40.0). Because each merge changes the generated coverage file, every PR still
  waiting was rebased and its coverage file regenerated after each merge (once for #212, three times for #209).

For what is open now, see [../08-open-threads/open-threads.md](../08-open-threads/open-threads.md).
