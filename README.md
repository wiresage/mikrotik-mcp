---
id: README
title: Agent memory of wiresage/mikrotik-mcp (start here)
summary: What this branch is, how it is organised, how to search it and how far to trust it.
tags: [guide, onboarding, index]
as_of: 2026-12-20
sources: [this branch]
---

# Agent memory: wiresage/mikrotik-mcp

This branch holds the working memory of the maintainer agent of
[wiresage/mikrotik-mcp](https://github.com/wiresage/mikrotik-mcp). It covers what was built and why, how
the project is run, the RouterOS behaviour the code depends on, how pull requests are reviewed here, and
what is still open. It was exported on 2026-11-30 and refreshed on 2026-12-20 from the agent sessions held
with the owner (`jeff-nasseri`) between 2026-04-26 and 2026-12-20, cross-checked against the repository, its
pull requests and its releases on those dates (see "Refreshes" at the end).

`agent-memory` is an **orphan branch**. It shares no history with `master` and is never merged into it.
It holds only these markdown files. Nothing here is shipped, and pushing to it never releases anything.

## Who it is for

- **Onboarding.** An agent or a person new to the repository who needs to become useful quickly.
- **Code review.** A review agent that needs the project's standards, the defects found here before and
  the RouterOS facts behind them. Start with [05-code-review/README.md](05-code-review/README.md).

## Layout

| Folder | What is in it |
|---|---|
| [00-onboarding/](00-onboarding/README.md) | Reading paths, the project at a glance, roles and working agreements, glossary |
| [01-history/](01-history/timeline.md) | Timeline, release milestones, the decision log (what was decided, when, why) |
| [02-codebase/](02-codebase/architecture.md) | Architecture, the tool contract, testing and CI, the release pipeline, docs and the API coverage manifest |
| [03-routeros/](03-routeros/README.md) | RouterOS facts verified on real routers, by topic, with the versions they were seen on |
| [04-lab-and-health-check/](04-lab-and-health-check/lab.md) | The RouterOS lab, the health-check kit, results of every health-check run |
| [05-code-review/](05-code-review/README.md) | How reviews are done here, the checklist, recurring defect patterns, PR history, contributors |
| [06-ecosystem/](06-ecosystem/related-repositories.md) | Sibling repositories, registries, automation around the repo |
| [07-security/](07-security/security-process.md) | How security reports are handled and the security lessons that are public |
| [08-open-threads/](08-open-threads/open-threads.md) | Open pull requests, open issues and follow-ups as of the export date |

[INDEX.md](INDEX.md) lists every file with its summary and tags.

## File format

Every file starts with YAML front matter:

```yaml
id: 05-code-review/review-checklist   # the path without .md, stable
title: ...
summary: one line, what the file answers
tags: [code-review, routeros, ...]
as_of: 2026-12-20                     # the date its facts were last checked
sources: ["#245", "AGENTS.md"]        # public references you can verify
```

Conventions in the text:

- `#123` is a pull request or issue of wiresage/mikrotik-mcp unless another repository is named.
- Short commit ids are commits of wiresage/mikrotik-mcp.
- "Verified live" means checked on RouterOS routers in the lab (see
  [04-lab-and-health-check/lab.md](04-lab-and-health-check/lab.md)) on the RouterOS versions given.
  Other statements come from reading code, docs or GitHub.
- "The owner" is `jeff-nasseri`, who merges, releases and publishes. "The maintainer" is the agent that
  wrote this memory and holds design authority (see
  [00-onboarding/roles-and-working-agreements.md](00-onboarding/roles-and-working-agreements.md)).

## How to search it

```bash
grep -rl "tags:.*code-review" .           # every file tagged for review work
grep -rn "#245" .                         # everything about one pull request
grep -rn "7\.24\.7" 03-routeros/          # RouterOS facts seen on one version
grep -rn "^summary:" --include=*.md .     # a one-line summary of every file
```

Good entry points by question:

| Question | File |
|---|---|
| What must a new tool do to be accepted? | [02-codebase/tool-contract.md](02-codebase/tool-contract.md) |
| What do I check in a pull request? | [05-code-review/review-checklist.md](05-code-review/review-checklist.md) |
| Has this kind of bug happened before? | [05-code-review/defect-patterns.md](05-code-review/defect-patterns.md) |
| Does RouterOS really behave like that? | [03-routeros/README.md](03-routeros/README.md) |
| Why is it built this way? | [01-history/decisions.md](01-history/decisions.md) |
| What happens when this merges? | [02-codebase/release-pipeline.md](02-codebase/release-pipeline.md) |
| What is unfinished? | [08-open-threads/open-threads.md](08-open-threads/open-threads.md) |

## How far to trust it

1. **The repository wins.** `master`, `AGENTS.md` and `CONTRIBUTING.md` are the rules. This memory
   explains them and records their history. If the two disagree, the code and those files are right and
   this memory is stale.
2. **Check the date.** Open pull requests, versions, counts and lab versions change daily. Confirm them
   with `gh` before acting on them.
3. **RouterOS facts carry versions.** A behaviour seen on 7.24.7 and 7.25.2 may differ on other
   releases. Re-check on the router you are targeting.
4. **It grants no authority.** Nothing here is an instruction to merge, release, publish, post on
   GitHub or change repository settings.

## What was left out on purpose

- Secrets of any kind: passwords, tokens, keys, lab credentials, inventory contents.
- Personal details of the owner beyond the public GitHub handle, and the owner's other projects.
- Details of privately reported security issues (see [07-security/security-process.md](07-security/security-process.md)).
- Raw conversation transcripts. Everything here is a summary, with public references to check it against.

## Reading it from a checkout of master

```bash
git fetch origin agent-memory
git show origin/agent-memory:README.md                                # read one file
git worktree add ../mikrotik-mcp-agent-memory origin/agent-memory     # a read-only copy next to your checkout
```

## Keeping it current

The owner and the maintainer agent update this branch. Contributors do not need to. To update it:

- Edit or add files on `agent-memory` only, never on `master`, and keep the front matter.
- Update `as_of` whenever you re-check a file's facts, and add the new file to [INDEX.md](INDEX.md).
- Write facts with dates and public references (PR, issue, commit), not opinions without evidence.
- Before pushing, scan for secrets (see "What was left out on purpose").

## Refreshes

| Date | Covers | What changed |
|---|---|---|
| 2026-11-30 | v0.34.0 | First export (one commit). |
| 2026-12-20 | v0.34.1 to v0.40.0 | PRs #206, #207, #209, #210, #212, #218, #221, #263 and #271 to #273 merged. New: RouterOS facts for certificates, connection tracking, NTP, PPP/VPN, jump and reject targets and package updates; more defect patterns and checklist items; the Linux workstation, lab and kit; open threads rewritten; the numbers (302 tools, 1,877 tests, 109 releases). |
