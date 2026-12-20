---
id: 05-code-review/pr-history
title: PR history with review verdicts
summary: Pull requests the maintainer reviewed or wrote, with the verdict, the outcome and the lesson each one left.
tags: [code-review, history, pull-requests]
as_of: 2026-12-20
sources: ["gh pr list --state all", review threads on each PR]
---

# PR history with review verdicts

The state is as of 2026-12-20; check `gh pr view <n>` for anything later.

## Contributor pull requests

| PR | Author | Topic | Verdict and what happened | State | Lesson |
|---|---|---|---|---|---|
| #47 | `vanelin` | pip/setuptools to uv | Finished by the maintainer on the owner's request: master merged in, lock regenerated with CI's uv minor, Dockerfile kept on Python 3.11, release paths guard moved to `uv.lock`. Collapsed into one commit authored by the contributor. | merged 2026-10-26 | Rebase-merge replays every commit; a squash can change the computed version. |
| #139 | `inistor` | IPv6 firewall filter | Critical points posted inline; the first PR where the "inline, five lines at most" rule was set. | merged 2026-09-01 | |
| #145 | `pdostal` | Read-only mode | Critical: `create_export` was annotated `READ` while it writes a file. | merged 2026-09-20 | Annotations are a safety control. |
| #168 | `lucasholman` | Read-only tools for IPsec, netwatch, scheduler, system, IP services | No blocker. Medium: scheduler `on-event` returned by default (may hold tokens); exact SA address filters never match under NAT-T. The review also found unescaped filter values in older read tools across the repository. | merged 2026-10-18 | |
| #187 | `lilianmoraru` | SSH agent authentication | No critical problem; verified with a real agent in a Linux container. Limits: an agent that never answers can hang a connect; without a key selector RouterOS drops the connection after the first rejected key. | merged 2026-10-23 | Unix agent sockets need a Linux test host. |
| #188 | `Kn-ut99` | Firewall raw tools (IPv4 and IPv6) | Code clean (every value quoted or matched against a whitelist regex; live 57 of 57 steps). Went red after #192 landed; the maintainer added the manifest entries. | merged 2026-11-10 | Stale green. |
| #190 | `lilianmoraru` | IPsec key redaction | Safe (regex only, no ReDoS). | merged 2026-10-23 | |
| #192 | `lilianmoraru` | API coverage manifest (RFC) | Code safe; merging it would turn #127, #188 and #191 red until they declared their tools. The owner decided the policy (every tool PR updates the manifest); the maintainer finished it on the author's invitation (uv workflow, a Windows test fix, scope notes). | merged 2026-11-04 | Decide the policy before merging a gate. |
| #197 | `siderakis` | `@claude` explainer videos | First version not safe: a comment-triggered session with `Bash(node:*)` and `WebFetch`, an unpinned plugin, publishing in the same job. The rework (pinned script, separate publish job without model secrets) was safe. | merged 2026-11-03 | Workflow security. |
| #217 | `mkranjcic` | Decouple enable/disable from filter tools | Fixed nothing (#108 already fixed), duplicated long signatures, replaced a regression test's assertions. Recommended closing. | closed | |
| #225 | `tdabasinskas` | Explicit hints on write presets | Safe: read-only catalogue byte-identical; only `rollback_safe_mode` changes meaning (to `DESTRUCTIVE`). | merged 2026-11-15 | |
| #227 | `mkranjcic` | Skip an empty `wifi` menu when detecting | Safe; the key test fails without the fix. | merged 2026-11-15 | |
| #229 | `mkranjcic` | Wireless frequency and interface monitors, active channel | Changes requested (naming, an undocumented second tool, a raw filter, hand-written fixtures). Re-review found the dual-band parsing bug; the maintainer fixed it on the owner's go, with 6 tests. | merged 2026-11-26 | Parse per record. |
| #239 | `WatchDogsDev` | Docs synced with behaviour | Safe; all 141 example calls checked against the registry. | merged 2026-11-18 | |
| #249 | `DmitryBondarenko` | Safe-mode commit and per-call markers | Good fix, verified live (commits kept 12 of 12; long-comment errors 41 of 71 to 0). Docs update requested. | merged 2026-11-22 | |
| #257 | `mkranjcic` | STP/RSTP and trust on bridge ports | Code verified live 130 of 130. Two critical threads (wrong description of `trusted`); the author applied all suggestions while the maintainer was about to push, so the maintainer stopped. | merged 2026-11-28 | Stop when the author is fixing. |
| #264 | `mkranjcic` | `list_bridges`, `update_bridge` | One critical: the `port-cost-mode` check matches nothing on 7.24.7, so every call with `port_cost_mode` reports failure although the router changed. Suggestion posted with a verified one-line fix. **Merged without it.** The first health check on the Ubuntu lab found it again and #271 fixed it. | merged 2026-11-29 (fixed by #271, v0.34.1) | A critical thread the author does not answer should block the merge, or the maintainer fixes it before. |
| #244 | `WatchDogsDev` | Dynamic device management on by default | Backward compatible with `inventory.yml` (a file still works unchanged), but **not safe to merge as it is**; the reason went to the owner, not into this file. Nothing was posted. 14 commits, conflicting with master on 2026-12-20. | open | A new capability that widens what a caller can reach must be off by default. |
| #240 | `lucasholman` | A tool argument can no longer become a command | Not yet reviewed in depth. Its test lists modules with `pkgutil.iter_modules`, which sees only the area packages after #224 and would check nothing (needs `walk_packages`); many import conflicts. | open | |

| #206 | `mkranjcic` | Interface traffic monitoring and statistics | Fixed on the author's branch and rebased: an allow-list refused valid names (and had started refusing them in `enable_interface`), `interface=` takes a prefix and answered for the wrong interface, a refusal was shown as data, counter columns cut. 1623 unit tests; live on both routers. | merged 2026-12-13 (v0.35.0) | Quote names, select exactly. |
| #207 | `mkranjcic` | Connection tracking | Fixed and rebased: `~` is a regex so removing one address removed its neighbours, a subnet matched nothing and said success, one dead id failed the whole remove, `max-entries` is read-only and "succeeded". 40 live checks. | merged 2026-12-13 (v0.36.0) | The contract test missed it; see #272. |
| #210 | `mkranjcic` | Certificates, ACME, CRLs | Fixed: an expired certificate listed as valid, exporting or importing a missing file reported success, ACME took `email` and reported success, a passphrase with `"` or `$` reached the log. Full ACME issuance against a local server. | merged 2026-12-13 (v0.37.0) | Never test ACME on a real CA. |
| #218 | `mkranjcic` | `jump_target` on filter and NAT rules | Fixed: value unquoted, "empty clears" was a syntax error on RouterOS, a target on a non-jump action was stored and hidden. 52 of 52 live. | merged 2026-12-19 (v0.37.1) | Run the clear path live. |
| #221 | `mkranjcic` | `reject_with` on filter rules (IPv4 and IPv6) | Fixed: 44 commits behind; free text became a `Literal` of the accepted values; a non-reject action was accepted and hidden; an update was never read back. 62 of 62 live. | merged 2026-12-20 (v0.37.2) | Enumerations are `Literal`s. |
| #263 | `mkranjcic` | Package update check and download | Fixed: a download with no internet printed progress, no error, and was reported as success; now judged from the stored status. 8 of 8 live. | merged 2026-12-20 (v0.38.0) | Progress output proves nothing. |
| #212 | `mkranjcic` | NTP client, server and clock (9 tools) | Fixed: an unreachable router was described as "disabled", server add/remove never confirmed, a substring read-back passed when the setting was not printed, IPv6 servers and `manycast` refused. 150 of 150 live. | merged 2026-12-20 (v0.39.0) | An unreadable router is a failure, not a verdict. |
| #209 | `mkranjcic` | PPP secrets, sessions and VPN tools (16 tools) | Fixed: writes not read back, new clients created disabled although documented enabled, a name filter that refused valid names, a shared secret name edited in all its services, passwords logged in their escaped form. 268 of 268 live, with a real SSTP tunnel. Rebased three times as other PRs merged. | merged 2026-12-20 (v0.40.0) | Identify by every key RouterOS uses (name and service). |
| #270 | `mkrss` | RouterOS container management (+4,384 lines, 40 files) | Not reviewed yet. Opened 2026-12-14, tested by its author on an RB5009 (ARM64). | open | |
| #211, #208 | `mkranjcic` | LLDP/CDP/MNDP neighbours; scripts, jobs and scheduler | Open since before 2026-12-13; the author pushed refusal/read-back fixes on 2026-12-13. Not reviewed live. | open | |

Also reviewed, details not kept here: #149, #159, #160, #164, #186, #191, #219, #220.

## Pull requests from the owner's account

Most were written by agent sessions and opened from `jeff-nasseri`.

| PR | Topic | State |
|---|---|---|
| #127 | Bridge VLAN table and port PVID tools (filters quoted after review) | merged 2026-11-05 |
| #156 | Secrets declared per tool and kept out of logs (stale green caught on test-merge) | merged 2026-10-23 |
| #172 to #180, #185 | Fixes from the first verification; release queue; gaps from the #168 review | merged 2026-10-18 to 10-23 |
| #196 | Free-text escaping in write tools | merged 2026-11-15 |
| #199 | `SECURITY.md` to private vulnerability reporting | merged 2026-11-01 |
| #224 | Scope split into feature areas | merged 2026-11-18 |
| #242 | Docs aligned with the registered tools | merged 2026-11-18 |
| #245 | Write tools tell the truth, contract test | merged 2026-11-19 |
| #232, #248 | Docker `--help` exit code; tool-name guard test | merged 2026-11-22 |
| #259 | RouterOS 7 Wi-Fi tools work (issue #255) | merged 2026-11-28 |
| #265 | CAPsMAN tools (issue #260) | merged 2026-11-29 |
| #261, #266 | README downloads and presentations badges | merged 2026-11-29 |
| #198 | Lab follows the newest RouterOS | open |
| #235 | Package version in the initialize answer | open |
| #237 | Docs for missing tools (redundant after #242; recommended closing) | open |
| #256 | Findings of the 0.30.0 health check (one network per lab router, log noise, wireless detection, catalogue figures) | open |
| #267 | README API coverage chart generated from the manifest | open |
| #268 | Examples use the RouterOS 7 Wi-Fi tools and CAPsMAN | open |
| #269 | This memory's docs pointers (AGENTS.md, CONTRIBUTING.md, docs index); draft | open |
| #271 | The three tools the 0.34.0 health check found broken (`update_bridge` quoting, PoE reads, WireGuard peers) | merged 2026-12-13 |
| #272, #273 | Contract test reaches every write tool; a repeated refusal is not an excuse for success | merged 2026-12-13 |
