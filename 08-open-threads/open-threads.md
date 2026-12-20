---
id: 08-open-threads/open-threads
title: Open threads
summary: No known bug on master, open pull requests with their next step, open issues, and the follow-ups the maintainer has queued, as of 2026-12-20.
tags: [open-threads, planning, code-review]
as_of: 2026-12-20
sources: ["gh pr list --state open", "gh issue list --state open", "#244", "#256", "#269", "#270", "#274", "#275", "#276", "#277"]
---

# Open threads (as of 2026-12-20)

This file goes stale fastest. Re-check with `gh pr list` and `gh issue list` before acting.
The first version (2026-11-30) listed one known bug on master and 12 open pull requests; the bug is fixed and eleven
pull requests were merged since (see [../05-code-review/pr-history.md](../05-code-review/pr-history.md)).

## Known bugs on master (v0.40.0)

None known. The `update_bridge` bug of v0.34.0 was fixed in v0.34.1 (#271), together with the PoE reads on a CHR and
`list_wireguard_peers`. The last full health check (0.34.0) is older than the 49 tools added since, which were each
checked live by their own script but not by a full pass. A full pass on v0.40.0 is due.

## Open pull requests

| PR | Author | What | Next step |
|---|---|---|---|
| #244 | `WatchDogsDev` | Dynamic device management on by default | Reviewed 2026-12-20, nothing posted. Backward compatible with `inventory.yml` (a file still works unchanged), but the owner has the verdict and the reason: **not safe to merge as it stands**, and the default needs to change before it can. It also conflicts with master. The author asked on 2026-12-04 when it would merge. |
| #270 | `mkrss` | RouterOS container management (`/container`, `/interface/veth`), +4,384 lines | Not reviewed. Conflicts with master. Large: check the contract (writes read back, quoting), the manifest entries, a container-capable router is needed for live checks (a CHR cannot run containers). |
| #208, #211 | `mkranjcic` | Scheduler scripts and jobs; LLDP/CDP/MNDP neighbours | Next in the author's series. Review live on both routers as the others were; expect the same classes of defect (see defect patterns 16 to 22). |
| #240 | `lucasholman` | No tool argument can become a command | Its module scan must use `walk_packages` (it would check nothing after #224); resolve conflicts. Since the issues #274 to #277 overlap with its theme, decide the order. |
| #247 | `DmitryBondarenko` | `device` becomes `device_name`; louder failures | A design change to the error policy; needs a decision. Mergeable on 2026-12-20. |
| #256 | owner account | Findings of the 0.30.0 health check: one network per lab router, paramiko log noise, wireless menu detection, catalogue figures, `scripts/catalogue_size.py` | Rebase (tool counts changed again); the lab part is already applied to the maintainer's local lab. |
| #267 | owner account | README coverage chart generated from the manifest | Regenerate after any manifest change (`--write`); the progress line moved from 181/348 to 237/399. |
| #268 | owner account | Examples use the RouterOS 7 Wi-Fi tools and CAPsMAN | Review. |
| #198 | owner account | Lab follows the newest RouterOS (`check_versions.py`, per-router images) | Owner's call. |
| #235 | owner account | Package version in the `initialize` answer | Review and merge. |
| #237 | owner account | Docs for missing tools | Redundant since #242; recommended closing. |
| #269 | owner account | Draft: points `AGENTS.md`, `CONTRIBUTING.md` and the docs index at the `agent-memory` branch | Stays a draft until the owner decides to merge it; the branch is refreshed (this file) without it. |

GitHub showed "mergeable: unknown" for most of the owner's PRs on 2026-12-20. Since each merge changes
`docs/api-coverage.md`, assume a rebase is needed before merging any PR that adds tools or touches the manifest.

## Open issues

- **New, from an outside contributor (`evanjrowley`, 2026-12-16), hardening proposals:**
  - #274: SSH host-key pinning instead of `AutoAddPolicy` (a `known_hosts` setting).
  - #275: a strict key-only authentication mode (refuse a leftover password or an agent key).
  - #276: `read_only` mode that fails closed (verify annotations and the catalogue at startup, validate arguments).
  - #277: detect command failures (the exit status; console error markers) and report errors without leaking
    exception text.
  Nobody had commented on them on 2026-12-20. The gaps are visible in the code: `AutoAddPolicy` in
  `mikrotik_ssh_client.py` accepts any host key on first contact, and read-only mode trusts the annotation only. A
  check on 2026-12-03 showed that post-quantum hybrid key exchange already negotiates with paramiko 5.1 and RouterOS
  7.24.7 and 7.25.2, so the real SSH gap is host-key checking (#274), not the key exchange. #240 touches the same area
  (argument validation). Public hardening issues, so answer each in the open with one design decision.
- Older: #258 (PR demo should show the real tool change), #243 (a full health check in CI with containers), #216
  (website docs sync), #213 (MseeP path still names the old owner), #202 (a wiresage-owned RouterOS image), #194
  (Glama quality score), #170 (MCP Toplist owner), #166 (the move; done, can be closed), #158 (SSH agent support;
  implemented by #187, can be closed), #104 (the original field report, an umbrella), #30 (feature gap audit and
  roadmap). #137 and #138 (jump target, reject with) were closed by #218 and #221.

## Follow-ups the maintainer has queued

1. A full health check on v0.40.0 with the Ubuntu kit (the kit has no script for the old per-family sweeps, and
   there are 302 tools).
2. Docs that drift: `context-optimization.md` still says 253 tools and 114 read-only (master has 302 and 137), and
   needs a test that derives these numbers from the registry; refresh the bridge descriptions in
   `docs/reference/interfaces/README.md` and `docs/reference/README.md`.
3. `update_bridge_port`: a way back to the automatic path cost (`!path-cost`, verified with `where !path-cost`).
   Not done.
4. `update_bridge`: a docstring note that disabling a bridge or turning on VLAN filtering can cut management access,
   pointing to the safe-mode tools.
5. Safe mode: the read loop is quadratic in the output size, and a timeout after the start marker returns partial
   output instead of raising.
6. The rest of issue #255: channel and datapath profiles for `/interface wifi`; a `run_command` escape hatch
   (annotated `DANGEROUS`, hidden in read-only mode; not present in the code on 2026-12-20); a filter that loads only
   some tool areas to shrink the catalogue. The catalogue grew with the 49 new tools, so this matters more.
7. `wiresage/mikrotik-mcp-website`: follow the #224 layout and the contributor workflow.
8. The mcp SDK 2.3 sends docstrings without dedenting them (about 2 KB of catalogue); the `.env.template` is stale.
9. The kit's old scripts (escape grid, negative sweep for every tool, docs audits, Docker and transport checks) were
   not ported to Ubuntu on 2026-12-13; port the ones a release check needs.
