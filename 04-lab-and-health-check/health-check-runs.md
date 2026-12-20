---
id: 04-lab-and-health-check/health-check-runs
title: Health-check procedure and run history
summary: The owner's standing "full health check" procedure and the result of every run from 0.24 to 0.34, with the PRs each one produced.
tags: [health-check, history, testing, operations]
as_of: 2026-12-20
sources: ["#172", "#180", "#196", "#245", "#256", "#271"]
---

# Health-check procedure and run history

## The procedure

On 2026-10-27 the owner gave a standing request, to be repeated whenever he asks for a "full health
check" or "full smoke test":

0. Make sure the lab runs the newest RouterOS (stable and long-term), see [lab.md](lab.md).
1. Remove every local install of the server (pip, uv tool, uvx cache, pipx, Docker images). Never the
   git checkout or the lab's data.
2. Fetch the latest release (PyPI, GHCR, registry) and check it is one build: hashes, wheel files
   byte-identical to the tag, image revision label, registry `isLatest`.
3. Run every unit test: Python 3.10 to 3.13 on the lockfile, the published wheel with fresh
   dependencies, and the lowest declared dependency bounds.
4. Call every tool on the lab, in every mode (normal, read-only, sensitive hiding, Docker), and prove
   coverage (every registered tool called at least once).
5. Open a PR only for what breaks a tool. On 2026-11-28 the owner widened this for that run to every
   finding, still in one PR with one commit per concern.
6. "Take time as much as you need": this request overrides the usual rule of proportional effort.

Afterwards: restore a working install for the owner's clients, tell him to restart Claude Desktop and
Claude Code, and write the evidence (versions, counts, failures) to a dated report, not only a verdict.
When a fix PR from a health check is released, re-run the same check on the new release.

## Runs

| Date | Version | Result | Follow-up |
|---|---|---|---|
| 2026-10-15 to 10-18 | 0.24.x (first verification, old harness) | Nine real defects: no SSH command timeout, `ctx` binding in nine wrappers, v6 syntax, regexp entries, rule moves, missing "not found" on 14 `get_*` tools, `restore_backup`. A release race. | #172 to #179, #180 |
| 2026-10-27 | 0.26.2 | Package sound, 212 of 212 tools called, 717 tests on four Pythons. One real breakdown: free text broke commands in 17 write tools. | #196 |
| 2026-11-06 | 0.27.0 (quick check) | 172 of 175 steps passed, 3 notes; new bridge tools 16 of 16. | none |
| 2026-11-11 | 0.28.1 | Nothing new broke; 923 tests on four Pythons; the same known defects as 0.26.2. | none |
| 2026-11-18 | 0.29.5 (after #224) | Package sound, 1190 tests. 41 write tools reported success when nothing happened; torch and the per-core profile printed nothing under 3 s; three known defects. | #245 |
| 2026-11-19 | 0.29.6 | All green, no PR: 239 of 239 tools called; negative sweep 42 flags down to 1 (a false positive); 7.26beta5 pass gave the same picture. | none |
| 2026-11-28 | 0.30.0 | No tool broke: 241 of 241 tools called, 1485 tests on four Pythons, every mode passed; 7.26beta7 pass clean apart from lab setup. Root cause of the lab's SSH failures found. | #256 (open): one network per lab router, paramiko log noise, wireless menu detection, catalogue figures |
| 2026-12-13 | 0.34.0 (first run on Ubuntu, new kit) | 255 of 255 tools called, no traceback; 1606 unit tests on Python 3.10 to 3.13. Three tools broken: `update_bridge` with `port_cost_mode` on 7.24, the PoE reads on a CHR, `list_wireguard_peers` (dropped columns). Also seen: `restore_backup` cannot run while safe mode is on. | #271 (merged, v0.34.1) |

## Per-PR live checks (December 2026)

Between full runs, every RouterOS-facing contributor PR got its own live check on both routers (see
[health-check-kit.md](health-check-kit.md)). They were not full health checks and are not in the table above.

## Lessons from the runs

- The first verification found that plain `uvx` reuses a cached environment; check with `@latest`.
- A check that only reads the tool's answer misses false successes. Read the router.
- A family of tools judged "note only" hides real failures. The hardware-free family was tightened after
  #255 showed `create_wireless_interface` could not work on RouterOS 7 at all: a parse error is now a failure.
- Run long parts in the background and record numbers as you go; a full pass takes one to two hours.
- A full check on a new machine finds what the old machine's habits hid: on 2026-12-13 it found that a PR merged
  on 2026-11-29 with a known one-line fix still failed on RouterOS 7.24 (#264, fixed in #271).
