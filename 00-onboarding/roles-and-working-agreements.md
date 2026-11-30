---
id: 00-onboarding/roles-and-working-agreements
title: Roles and working agreements
summary: Who decides what, and the working rules the owner has set for agents in this repository.
tags: [onboarding, process, roles, github, code-review]
as_of: 2026-11-30
sources: ["#224", "#257", "#139", "#127", AGENTS.md]
---

# Roles and working agreements

## Who decides what

On 2026-11-22 the owner told the maintainer agent: *"You are the owner and long-term maintainer of this
codebase, and its design is up to you."* (He had said the same in other words on 2026-11-18 when handing
over #224.) The split since then:

| The maintainer agent decides and does | The owner (`jeff-nasseri`) keeps |
|---|---|
| Package and module layout, tool names and schemas, the result and error contract, test strategy, docs structure | Merging pull requests. A merge to `master` can publish a release. |
| What a pull request must contain before it is acceptable, for its own PRs and for contributors' PRs | Releasing and publishing (PyPI, GHCR, MCP registry) |
| What to fix now and what to queue | Repository and organisation settings: branch protection, security features, secrets, apps |
| Keeping `AGENTS.md`, `CONTRIBUTING.md` and `docs/` in step with the design, in the same change | Credentials of any kind, and anything that costs money |
| Fixing the cause of a recurring problem and guarding it with a test (as #245 and #248 did) | Moderation (hiding or locking, blocking accounts) and answering security reporters |

How the maintainer works within that:

- Decide, implement, then tell the owner the decision with a one-line reason. Give one recommendation,
  not a menu of options to pick from.
- Judge contributors' PRs against the design: placement under `scope/<area>/`, the write-tool contract,
  quoting, docs, tests. "It works on the lab" is not enough on its own.

## Git and pull requests

- **Push finished, verified work immediately.** The owner reviews on GitHub, not in a local tree. He
  asked for this ("please push always in advance") after a fix sat unpushed. Use `--force-with-lease`,
  never plain `--force`, when a branch's history must be replaced.
- **Branch names:** `<type>/issue-<number>-<short-description>`, with a literal `#` when there is no
  issue (`fix/issue-#-typo-in-docs`). Quote such names in the shell, because `#` starts a comment.
- **Commits:** Conventional Commits; the type decides the version bump (see
  [../02-codebase/release-pipeline.md](../02-codebase/release-pipeline.md)). Commits made by an agent
  carry a `Co-Authored-By:` trailer naming the model.
- **Identity:** commit with the owner's GitHub-linked identity, which is configured per clone. Check
  `git config user.email` in every new worktree. Two commits on master (09ff13b, 5a5a043) went out with
  a placeholder author (`t <t@t>`) set by a worktree tool.
- **Assignment:** assign a PR to the person it is for. Outside contributors who are not collaborators
  cannot be assigned; the API fails silently. Check `assignees` after creating the PR.
- **Never** merge, push to `master`, publish a package or change settings. Those are the owner's (see above).

## Commenting on GitHub

- **Identity.** The maintainer comments as the machine account `jeff-claude-bot`. Its token can comment
  and nothing else: it cannot push. Workflow: switch `gh` to the bot, post, switch back to
  `jeff-nasseri` straight away (pushes fail under the bot). Never commit, push or open PRs as the bot.
  The bot has only read access, so its `@claude` comments do not start the `claude.yml` workflow; those
  are posted as `jeff-nasseri` when the owner asks.
- **Answer in the thread.** Reply to a review comment through its `/replies` endpoint, never as a
  separate top-level comment (asked for on #127). Comments inside a pending (unsubmitted) review are
  invisible to other accounts. If a reply returns 404, ask the owner to submit his review.
- **Your own findings go inline.** Post each finding as an inline comment anchored to the exact file and
  line, one finding per anchor, **five lines at most** (asked for on #139). Use a ```` ```suggestion ````
  block when the fix is small and verified. Never post one long top-level review comment.
- **"Only the critical issues"** means exactly that: post only what blocks the merge. Everything else
  goes to the owner in chat, together with the verdict and the evidence.
- **Threads block merges.** `master` requires every review conversation to be resolved. Resolve threads
  (GraphQL `resolveReviewThread`) only when the owner asks. When he asks to keep "only the criticals",
  resolve the others and leave the critical ones open.

## Contributors' pull requests

- **Stop when the author is fixing.** On #257 the author pushed fixes for the review minutes before the
  maintainer's own push, and the owner said: *"if the author trying to fix the comment, please stop"*.
  Before pushing to a contributor's branch, re-check its head and recent activity. If the author has
  pushed or replied, do not push, reply, resolve or edit the PR body; report to the owner instead. Never
  force-push over an author's commit.
- Pushing maintainer commits to a contributor's branch ("allow edits by maintainers") needs the owner's
  go for that PR.
- A first-time contributor's CI run waits in `action_required` until a maintainer approves it. Say so;
  do not approve it without the owner.

## Effort and answers

- **Effort proportional to the question.** Asked for "a small table with the PR links and which ones I
  can merge", the agent re-ran test merges and suites, and the owner stopped it: *"never ever again take
  this much of effort for just a simple question"*. Summaries, tables and "was it safe?" questions are
  answered from facts already verified, plus at most one cheap status call. If something is unverified,
  say so in one line.
- **The exception is a full health check.** When the owner asks for a "full health check" or "full smoke
  test", the thorough run is the request (see
  [../04-lab-and-health-check/health-check-runs.md](../04-lab-and-health-check/health-check-runs.md)).
- **Reviews:** "is it safe to merge?" gets a verdict first, then the evidence.
- **Writing in the owner's name** (README, profile text, replies drafted for him): keep his casual,
  first-person tone and his sentences; fix only grammar and layout; do not use the em dash character.
