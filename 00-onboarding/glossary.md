---
id: 00-onboarding/glossary
title: Glossary
summary: Terms used across this memory, the repository and the health-check kit.
tags: [onboarding, glossary]
as_of: 2026-12-20
sources: [AGENTS.md, "#192", "#245", this branch]
---

# Glossary

**Area.** A feature package under `src/mcp_mikrotik/scope/` (`firewall`, `interfaces`, ...). Introduced
by #224. Areas are flat and never import each other. Helpers shared by several areas live in `scope/_shared/`.

**Module.** One file inside an area that manages one RouterOS menu family (`firewall/raw.py`). It has
a reference page `docs/reference/<area>/<module>.md` and tests in `tests/unit/scope/<area>/test_<module>.py`.

**Tool / catalogue.** An MCP tool registered with `@mcp.tool(name=...)`. The catalogue is the
`tools/list` answer: every tool's name, docstring and schema, sent to the model with every request. Its
size is a token cost (see `docs/getting-started/context-optimization.md`).

**Annotation preset.** `READ`, `WRITE`, `WRITE_IDEMPOTENT`, `DESTRUCTIVE`, `DANGEROUS` in `app.py`.
`--read-only` exposes only `READ` tools, so the annotation is a safety control.

**Device / inventory / title.** The server can manage several routers. The inventory (YAML) names each
one with a `title`; every tool takes `device=<title>`.

**Truthfulness contract (write-tool contract).** The rule from #245: a write tool reports success only
after confirming on the router that the change landed. Any output from a write is a refusal. Enforced by
`tests/unit/scope/test_write_tools_tell_the_truth.py`, which runs every write tool against an *empty
router* (nothing exists) and a *refusing router* (every write prints an error).

**`ros_quoted`.** The helper in `scope/_shared/quoting.py` that escapes a value for use inside double
quotes in a RouterOS command (`"`, `\`, `$`, non-ASCII bytes). See
[../03-routeros/quoting-and-escaping.md](../03-routeros/quoting-and-escaping.md).

**`refused()`, `is_missing()`, `no_such_item()`.** Result helpers in `scope/_shared/results.py` (#245).

**Manifest.** `docs/api-coverage.yml`, the source of truth for which RouterOS commands are implemented,
partial, planned, legacy or not applicable, and by which tools (#192). `docs/api-coverage.md` is
generated from it, and so is the README chart once #267 merges.

**Stale green.** A pull request whose checks are green only against an old `master`. Merging it can
still break `master`. The cure is a *test-merge*: merge the PR onto current `master` in a scratch
worktree and run the whole suite.

**Lab / RouterA / RouterB.** Two RouterOS CHR (Cloud Hosted Router) containers used for live tests.
RouterA runs the current *stable* release, RouterB the *long-term* release (7.25.3 and 7.24.8 on
2026-12-20). See [../04-lab-and-health-check/lab.md](../04-lab-and-health-check/lab.md).

**RouterOS channels.** MikroTik publishes long-term, stable, testing and development (beta) releases.
Docker Hub's `evilfreelancer/docker-routeros:latest` follows long-term only.

**Health-check kit.** Scripts on the maintainer's Ubuntu workstation (not in the repository) that drive the
real server over stdio against the lab and judge each answer against the router. See
[../04-lab-and-health-check/health-check-kit.md](../04-lab-and-health-check/health-check-kit.md).

**`mcpt` prefix.** Every object a kit script creates on a lab router is named `mcpt...`, so leftovers
can be found and removed.

**Full health check.** The owner's standing request to wipe local installs, fetch the latest release,
run every unit test and call every tool on the lab. See
[../04-lab-and-health-check/health-check-runs.md](../04-lab-and-health-check/health-check-runs.md).

**Negative sweep.** A kit pass that calls every tool with arguments that cannot succeed and compares the
router before and after. A tool that answers success while nothing changed is a *false success*.

**Escape grid.** A kit pass that sends nine kinds of hostile or unusual text through every write tool
that takes free text and reads the stored value back.

**Hardware-free family.** Tools that need hardware a CHR does not have (radios, PoE). The kit calls them
and accepts only a clean "not supported" kind of answer, never a parse error.

**Safe mode.** RouterOS's undo-on-disconnect mode. The server keeps one persistent SSH session for it.

**GitVersion / paths guard / release queue.** How a merge becomes a release: the version comes from
commit messages, only changes to shipped files release, and releases run one at a time. See
[../02-codebase/release-pipeline.md](../02-codebase/release-pipeline.md).

**Explainer video / PR demo GIF.** Two kinds of automatic PR media: a narrated video made by `@claude`
and published to bisque.today (`claude.yml`, #197), and a drawn GIF of the change commented on every PR
(`pr-demo.yml`, #231). See [../06-ecosystem/related-repositories.md](../06-ecosystem/related-repositories.md).

**Fork approval.** GitHub holds CI runs of first-time contributors in `action_required` until a
maintainer approves them.
