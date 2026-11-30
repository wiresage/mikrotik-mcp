---
id: 04-lab-and-health-check/health-check-kit
title: The health-check kit
summary: The live-test scripts the maintainer uses against the lab (not in the repository), what each one proves, and how to point them at a PR's code.
tags: [lab, testing, health-check, code-review, operations]
as_of: 2026-11-30
sources: [kit README on the maintainer workstation, "#245", "#256", "#257", "#264", "#265"]
---

# The health-check kit

The kit lives on the maintainer's workstation (`B:\root\ops\mikrotik-mcp\health-check\`), not in the
repository: its inventory points at the lab and holds credentials. Its README documents every script,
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

## Scripts and what they prove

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

## Results worth knowing about

- #264 as submitted failed 4 of 186 checks on 7.24.7 (`port_cost_mode`) and passed 186 of 186 with
  the one-line quoting fix. It was merged without the fix; see
  [../08-open-threads/open-threads.md](../08-open-threads/open-threads.md).
- #265: 112 of 112 on both routers. #257: 130 of 130. #259: 62 of 62.
- History of full runs: [health-check-runs.md](health-check-runs.md).
