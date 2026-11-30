---
id: 02-codebase/testing-and-ci
title: Testing and CI
summary: The test suites and the guard tests that enforce the design, what CI runs on a PR, and how to test a PR properly (test-merge, Python matrix, lab).
tags: [codebase, testing, ci, code-review]
as_of: 2026-11-30
sources: [AGENTS.md, ".github/workflows/*.yml", "#39", "#156", "#192", "#224", "#245", "#248"]
---

# Testing and CI

## Suites

```bash
uv sync --frozen
uv run pytest -m "not integration"     # what CI runs; about 1,600 tests on 2026-11-29
```

- Tool tests replace `execute_mikrotik_command` with a fake (`FakeExecutor` in `tests/conftest.py`, or
  a scripted fake that answers by command) and assert the **exact** command strings.
- `tests/integration/` starts a RouterOS container through testcontainers
  (`evilfreelancer/docker-routeros:latest`), carries the `integration` marker and skips without Docker.
  CI does not run it.

## Guard tests that encode the design

These fail a PR that breaks a project-wide rule, so a reviewer does not have to catch it by eye:

| Test | Guards |
|---|---|
| `tests/unit/scope/test_write_tools_tell_the_truth.py` | Every write tool, against a router with nothing on it and one that refuses everything, must not answer success (#245). Picks up new tools automatically. |
| `tests/unit/scope/test_smoke.py` | Every tool function runs with dummy arguments. Finds modules itself. |
| `tests/unit/scope/test_layout.py` | Module placement, area imports, reference pages (#224). |
| `tests/unit/scope/test_tool_names.py` | Registered names and function names (#248). |
| `tests/unit/scope/test_free_text_quoting.py` | Free-text parameters reach the command escaped (#196). A new module with free text is added to its `MODULES` list. |
| `tests/unit/test_api_coverage.py` | Every registered tool is declared in the manifest; the generated checklist is current (#192). |
| `tests/unit/test_docs_links.py` | Every relative link in the markdown files resolves. |
| `tests/unit/test_connector_redaction.py`, `test_sensitive.py` | Secrets stay out of logs and results (#156, #159). |
| `tests/unit/test_packaging_contract.py`, `test_mcp_version_bound.py` | What the wheel and sdist contain; the `mcp` bound matches the lock. |

## What CI runs on a pull request to master (`ci.yml`)

Unit tests on Python 3.10, 3.11 and 3.12; a lockfile drift gate (`uv lock --check`); an install-path
check; GitVersion. CodeQL runs on same-repository PRs (fork PRs did not get it). Other workflows that
react to PRs: `discord-pr.yml` (notifications), `pr-demo.yml` (an illustrated GIF comment), `claude.yml`
(only on `@claude` comments by accounts with write access). `check-api-coverage.yml` is manual only.

A first-time contributor's run waits in `action_required` until a maintainer approves it.

## How to test a pull request before calling it safe

1. **Test-merge it onto current `master`** in a scratch worktree, then run the full suite. Green checks
   on a PR say nothing about today's master. Examples: #156 showed green from September CI but failed 12
   tests once merged with October's master; #188 was green but failed 5 tests after #192 required every
   tool in the manifest.
2. **Run the Python matrix you claim.** CI covers 3.10 to 3.12; the health checks also run 3.13 and the
   lowest declared dependency bounds.
3. **Run `scripts/api_coverage.py --check` and `uv lock --check`.**
4. **Live-test RouterOS-facing changes on both lab routers** (long-term and stable), with a script that
   calls the real server over stdio and checks the router directly (see
   [../04-lab-and-health-check/health-check-kit.md](../04-lab-and-health-check/health-check-kit.md)).
   Fakes cannot reproduce how a RouterOS release parses a `where` clause.
5. For connection or logging changes, also run a lab smoke test of the transports.

## Windows workstation gotchas (the maintainer's machine)

- The working tree is CRLF. Compare blobs from git, not files on disk, when checking byte identity.
- Git Bash rewrites arguments that look like paths: `git show origin/master:path/x` and
  `docker run ... /dev/net/tun` need `MSYS_NO_PATHCONV=1`.
- Quoted heredocs that contain Python with `'''` or `f"""` break in the Bash tool; write scripts to files.
- `pytest` 9.1 has no `__main__`: run `pytest.exe` (or `uv run pytest`), not `python -m pytest`.
- Regenerate `uv.lock` with the uv minor that CI pins (0.11.x).
