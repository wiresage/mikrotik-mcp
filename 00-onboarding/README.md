---
id: 00-onboarding/README
title: Onboarding paths
summary: Which files to read, in which order, for the job you came to do.
tags: [onboarding, guide]
as_of: 2026-11-30
sources: [this branch]
---

# Onboarding paths

Read `AGENTS.md` and `CONTRIBUTING.md` on `master` first: they are the rules. The files below add the
context, history and judgement that those files leave out.

## Everyone (about 15 minutes)

1. [project-at-a-glance.md](project-at-a-glance.md): what the server is, how it ships, the numbers.
2. [roles-and-working-agreements.md](roles-and-working-agreements.md): who decides what, and the
   working rules the owner has asked for (several were learned the hard way).
3. [../02-codebase/architecture.md](../02-codebase/architecture.md): how a tool call reaches a router.
4. [../02-codebase/tool-contract.md](../02-codebase/tool-contract.md): what every tool must do.
5. [../08-open-threads/open-threads.md](../08-open-threads/open-threads.md): what is in flight now.
6. [glossary.md](glossary.md) when a term is unclear.

## Reviewing a pull request

1. [../05-code-review/README.md](../05-code-review/README.md): the review process and how findings are posted.
2. [../05-code-review/review-checklist.md](../05-code-review/review-checklist.md): the checklist.
3. [../05-code-review/defect-patterns.md](../05-code-review/defect-patterns.md): bug classes that recur here.
4. [../03-routeros/README.md](../03-routeros/README.md): the RouterOS facts to check a command against.
5. [../05-code-review/contributors.md](../05-code-review/contributors.md): how to work with outside contributors' branches.
6. [../05-code-review/pr-history.md](../05-code-review/pr-history.md) when a PR touches an area with history.

## Writing or fixing a tool

1. [../02-codebase/tool-contract.md](../02-codebase/tool-contract.md)
2. [../03-routeros/console-and-where.md](../03-routeros/console-and-where.md) and
   [../03-routeros/quoting-and-escaping.md](../03-routeros/quoting-and-escaping.md)
3. The topic file for the area (wireless, bridge, diagnostics) under [../03-routeros/](../03-routeros/README.md)
4. [../02-codebase/testing-and-ci.md](../02-codebase/testing-and-ci.md) and
   [../02-codebase/docs-and-manifest.md](../02-codebase/docs-and-manifest.md)
5. [../04-lab-and-health-check/lab.md](../04-lab-and-health-check/lab.md) to verify on a real router.

## Releases, CI and repository operations

1. [../02-codebase/release-pipeline.md](../02-codebase/release-pipeline.md)
2. [../02-codebase/testing-and-ci.md](../02-codebase/testing-and-ci.md)
3. [../04-lab-and-health-check/health-check-runs.md](../04-lab-and-health-check/health-check-runs.md):
   what a post-release check covers and what it found before.

## Why something is the way it is

[../01-history/decisions.md](../01-history/decisions.md) first, then
[../01-history/timeline.md](../01-history/timeline.md).
