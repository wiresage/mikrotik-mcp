---
id: 04-lab-and-health-check/health-check-kit
title: The health-check kit
summary: The live-test scripts the maintainer uses against the lab (not in the repository), the old Windows kit and the Ubuntu kit that replaced it, what each proves, and how to point them at a PR's code.
tags: [lab, testing, health-check, code-review, operations]
as_of: 2026-12-20
sources: [kit README on the maintainer workstation, "#209", "#212", "#218", "#221", "#263", "#271", "#245", "#256", "#257", "#264", "#265"]
---

# The health-check kit

The kit lives on the maintainer's workstation, not in the repository: its inventory points at the lab and holds
credentials. Until 2026-12-13 it was the Windows kit described in the table below. On 2026-12-13 the workstation
moved to Ubuntu and the kit was **rewritten, not moved** (`~/projects/mikrotik-mcp/health-check/`); the Windows scripts
were not carried over, so the section "The Ubuntu kit" below is the one that exists today. Its README documents every script,
environment variable and gotcha. This page says what it is for, so another agent knows what kind of
evidence exists behind a "verified live" claim.

## How it works

`harness.py` starts the **real server over stdio** (the same way an MCP client does), calls a tool, and
judges the answer. Then it checks the **router itself over SSH**, the ground truth, so a tool that
answers "success" while nothing changed is caught. Each step is PASS, FAIL, KNOWN (a known defect) or
NOTE. Everything created is named `mcpt...` and removed again.

To test a source tree (a PR's code) instead of the installed package:

```bash
PYTHONPATH=<tree>/src MT_SERVER_CMD='["<venv python>", "-m", "mcp_mikrotik.server"]' MT_DEVICES=RouterA,RouterB python <script>.py
```

## The Windows kit (until 2026-12-13): scripts and what they prove

| Script | Proves |
|---|---|
| `full_check.py` | Every tool family on both routers; prints which tools were never called. |
| `smoke_health.py` | Transports (stdio, sse, streamable-http), `/health`, the IP allowlist, failure paths. |
| `modes_check.py readonly` / `sensitive` | `--read-only` exposes only reads and changes nothing; `--sensitive-hiding` hides and redacts. |
| `docker_check.py` | The published image: stdio, env configuration, read-only, sse, streamable-http. |
| `escape_grid.py`, `verify_free_text_fix.py` | Nine kinds of text through every free-text write tool, read back; a password with special characters must log in. |
| `negative_sweep.py` | Every tool with arguments that cannot succeed, router compared before and after: finds false successes. |
| `raw_check.py`, `bridge_check.py`, `bridge_stp_check.py`, `bridge_update_check.py`, `diagnostics_check.py`, `wifi_v7_check.py`, `capsman_check.py`, `safe_mode_check.py` | One area each, every field and value with read-back (written for #188, #127, #257, #264, #191, #259, #265, #249). |
| `lab_state.py save/diff`, `coverage.py` | The lab is unchanged after a run; every registered tool was called at least once. |
| `catalogue_size.py`, `dump_tools.py`, `docs_audit_*.py` | Catalogue size in bytes and tokens; docs compared with the registered tools. |
| `check_versions.py`, `restore_lab.py`, `console_probe.py`, `nic_fix_check.py`, `wait_ros.py` | Lab upkeep: newest RouterOS per channel, restore after a rebuild, the serial console of a stopped router, NIC-order trials, waiting for a router to boot. |
| `full_chain.sh`, `second_pass.sh`, `beta_pass.sh` | The whole pass (about 40 min), a second pass on the machine install and `uvx`, an extra pass on a RouterOS beta. |

## The Ubuntu kit (from 2026-12-13)

| Script | What it does |
|---|---|
| `harness.py` | Starts the real server over stdio, runs steps, compares with the router over SSH, scans the server log. |
| `scenario.py` | Every tool of the catalogue in nine families: create, read, update, disable, enable, move, remove, missing targets, restore through a reboot. 255 of 255 tools on 0.34.0. |
| `modes.py` | `--read-only`, `--sensitive-hiding`, the published image, streamable-http with the MCP Inspector. |
| `fake_acme.py` | A local ACME server, so no test talks to Let's Encrypt. |
| `jump_target_check.py`, `reject_with_check.py` | The filter and NAT arguments of #218 and #221: every accepted value, special characters, refusals, read-back. |
| `package_update_check.py` | Package update check and download (#263), including a download with no internet; cancels it afterwards. |
| `ppp_check.py` | PPP secrets, sessions and VPN tools (#209), with a real SSTP tunnel in both directions and a sensitive-hiding run. |
| `ntp_check.py` | NTP client, server and clock (#212), including a real synchronisation with a public server; restores the router afterwards. |
| `rebase_pr.sh <n>`, `push_pr.sh <n>` | Rebase a contributor's PR onto master in its own worktree (merge commits dropped, the generated coverage file regenerated, stop on any other conflict) and push it with `--force-with-lease` after re-checking the author's branch head and comments. |

`MT_DEVICES=RouterB` and `MT_FAMILIES=firewall,interfaces` narrow a run. One known false positive:
`monitor_wireless_frequency` refuses correctly on a CHR but its wording is not matched. A script per PR is the
norm: a contributor's change gets a script that drives only its tools, against both routers, with a negative sweep
(arguments that cannot succeed, router state compared before and after).

Things the scripts learned the hard way: skip `enable_safe_mode` in a negative sweep (it holds the session); the
address family argument is `ipv4`, not `ip`; `restore_backup` cannot run while safe mode is on (RouterOS asks
`[y/N]` and the tool reports the failure); after an interrupted run, check the lab for leftovers
(an SSTP client, an enabled SSTP server, a PPP secret) before the next one.

## Results worth knowing about

- #264 as submitted failed 4 of 186 checks on 7.24.7 (`port_cost_mode`) and passed 186 of 186 with
  the one-line quoting fix. It was merged without the fix; see
  [../08-open-threads/open-threads.md](../08-open-threads/open-threads.md).
- #265: 112 of 112 on both routers. #257: 130 of 130. #259: 62 of 62.
- Contributor PRs checked live in December 2026: #206 (1623 unit tests; live on both routers), #207 (40 live checks),
  #210 (every tool plus a full ACME issuance against a local server), #218 (52 of 52), #221 (62 of 62), #263 (8 of 8),
  #212 (150 of 150), #209 (268 of 268, plus a sensitive-hiding run). Each had green CI and at least one defect the
  script found.
- History of full runs: [health-check-runs.md](health-check-runs.md).
