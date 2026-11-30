---
id: 08-open-threads/open-threads
title: Open threads
summary: The known bug on master, open pull requests with their next step, open issues, and the follow-ups the maintainer has queued, as of 2026-11-30.
tags: [open-threads, planning, code-review]
as_of: 2026-11-30
sources: ["gh pr list --state open", "gh issue list --state open", "#256", "#264", "#265"]
---

# Open threads (as of 2026-11-30)

This file goes stale fastest. Re-check with `gh pr list` and `gh issue list` before acting.

## Known bug on master (v0.34.0)

**`update_bridge` reports failure on RouterOS 7.24.7 whenever `port_cost_mode` is passed**, although
the router applied every change. Its read-back counts `where ... port-cost-mode=short`, and 7.24.7 matches
the unquoted value against nothing (7.25.2 matches it). Fix, verified live 186 of 186 on 7.24.7 and
7.25.2 with the full unit suite passing: quote the value in the check,
`checks.append(f'port-cost-mode="{port_cost_mode}"')`, with a code comment saying why, plus a unit test
that pins the quoted form. It was posted as a suggestion on #264, which was merged without it.

## Open pull requests

| PR | Author | What | Next step |
|---|---|---|---|
| #256 | owner account | Findings of the 0.30.0 health check: one network per lab router, paramiko log noise, wireless menu detection, catalogue figures, `scripts/catalogue_size.py` | Rebase: #265 and #264 changed the tool counts in `context-optimization.md`. Re-measure with `catalogue_size.py`. |
| #267 | owner account | README coverage chart generated from the manifest | Regenerate after any manifest change (`--write`). |
| #268 | owner account | Examples use the RouterOS 7 Wi-Fi tools and CAPsMAN | Review. |
| #198 | owner account | Lab follows the newest RouterOS (`check_versions.py`, per-router images) | Owner's call; verified and rebased on 2026-11-26. |
| #235 | owner account | Package version in the `initialize` answer | Review and merge. |
| #237 | owner account | Docs for missing tools | Redundant since #242; recommended closing. |
| #240 | `lucasholman` | No tool argument can become a command | Its module scan must use `walk_packages` (it would check nothing after #224); resolve import conflicts. |
| #244 | `WatchDogsDev` | Dynamic device management by default | Review against the inventory design. |
| #247 | `DmitryBondarenko` | `device` becomes `device_name`; louder failures | A design change to the error policy; needs a decision. |
| #263 | `mkranjcic` | Check and download system package updates | Review (downloads to a router are writes). |
| #218, #221 | `mkranjcic` | `jump_target`, `reject_with` for filter rules (issues #137, #138) | Review; they fix real gaps. |
| #206 to #212 | `mkranjcic` | Traffic monitors, connection tracking, scheduler, PPP, certificates, neighbours, NTP | Rebase onto the area layout of #224 and add manifest entries before review. |

## Open issues

#258 (PR demo should show the real tool change), #243 (a full health check in CI with containers),
#216 (website docs sync), #213 (MseeP path still names the old owner), #202 (a wiresage-owned RouterOS
image), #194 (Glama quality score), #170 (MCP Toplist owner), #166 (the move; done, can be closed),
#158 (SSH agent support; implemented by #187, can be closed), #137 and #138 (see #218, #221), #104 (the
original field report, an umbrella), #30 (feature gap audit and roadmap).

## Follow-ups the maintainer has queued

1. Fix the `update_bridge` bug above (a `fix(interfaces)` PR, patch release).
2. Docs that drift: set `context-optimization.md` to 255 tools and 115 read-only, then add a test that
   derives these numbers from the registry; refresh the bridge descriptions in
   `docs/reference/interfaces/README.md` and `docs/reference/README.md`.
3. `update_bridge_port`: a way back to the automatic path cost (`!path-cost`, verified with `where !path-cost`).
4. `update_bridge`: a docstring note that disabling a bridge or turning on VLAN filtering can cut
   management access, pointing to the safe-mode tools.
5. Safe mode: the read loop is quadratic in the output size, and a timeout after the start marker returns
   partial output instead of raising.
6. The rest of issue #255: channel and datapath profiles for `/interface wifi`; a `run_command` escape
   hatch (annotated `DANGEROUS`, hidden in read-only mode); a filter that loads only some tool areas to
   shrink the catalogue.
7. `wiresage/mikrotik-mcp-website`: follow the #224 layout and the contributor workflow.
8. The mcp SDK 2.3 sends docstrings without dedenting them (about 2 KB of catalogue); the
   `.env.template` is stale.
