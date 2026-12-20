---
id: 05-code-review/README
title: How pull requests are reviewed here
summary: The review process used on wiresage/mikrotik-mcp, what counts as critical, and how findings and verdicts are delivered.
tags: [code-review, process]
as_of: 2026-12-20
sources: ["#127", "#139", "#156", "#188", "#192", "#245", "#257", "#264"]
---

# How pull requests are reviewed here

## The process

1. **Read the whole PR.** Title, body, every file, the linked issue, the author, the head commit, whether
   maintainers may edit, and what is already said in the threads. If the author is in the middle of
   fixing earlier comments, stop and report to the owner (see
   [../00-onboarding/roles-and-working-agreements.md](../00-onboarding/roles-and-working-agreements.md)).
2. **Test-merge onto current `master`** and run the whole unit suite, `scripts/api_coverage.py --check`
   and `uv lock --check`. Green PR checks are not evidence (#156, #188).
3. **Read the code against the contract**: [review-checklist.md](review-checklist.md),
   [../02-codebase/tool-contract.md](../02-codebase/tool-contract.md), and the RouterOS facts in
   [../03-routeros/](../03-routeros/README.md).
4. **Verify on RouterOS** when the PR sends new commands: on both the long-term and the stable release,
   every new field and value, read back from the router, plus the refusals. Unit tests with fakes cannot
   show that a `where` clause matches nothing on one release (#264).
5. **Check what else it touches**: other open PRs that edit the same files, the manifest, the docs
   indexes and counts, and what the merge will release.
6. **Write the verdict** for the owner: "safe to merge", "safe after X", or "not safe", followed by the
   evidence (tests run and their counts, live checks and their counts, what was not verified and why).
7. **Post the findings** if the owner wants them on GitHub (below).

## What is critical

Critical, worth blocking the merge:

- A tool that lies: reports success when nothing changed, or failure when the change landed, on a
  supported RouterOS release (#245, #264).
- Caller input that reaches a command unquoted and unvalidated, or a `READ` annotation on something that
  writes (it would bypass `--read-only`).
- Anything that breaks `master` once merged: failing tests after a test-merge, a tool missing from the
  manifest, a stale lockfile.
- Documentation or docstrings that describe a setting wrongly, so a model would misuse the tool. On #257
  the wrong description of `trusted` was kept as a critical thread while wording nits were resolved.
- Workflow changes that give untrusted input (PR text, comments) a shell, network access or secrets (#197).
- Silent data loss or lockout without a refusal.

Not critical, so it goes to the owner in chat rather than to the PR: wording, style, small docs drift
(counts, index descriptions), nice-to-have parameters, follow-ups.

## Posting findings

- Post as `jeff-claude-bot`, switching back to `jeff-nasseri` afterwards.
- One inline comment per finding, anchored to the exact line, at most five lines, with a
  ```` ```suggestion ```` block when the fix is small and was verified. No long top-level review comment.
- When asked for "only the critical issues", post only those. When asked to keep "only the criticals"
  open, resolve the other threads after replying in them.
- Reply to existing comments in their threads.
- Do not push to a contributor's branch unless the owner says so for that PR.

## After the review

- Record the verdict, the evidence and the follow-ups in this memory ([pr-history.md](pr-history.md),
  [../08-open-threads/open-threads.md](../08-open-threads/open-threads.md)).
- If a fix PR is merged without a suggested critical fix, the bug is now on `master`: open the fix as a
  maintainer PR and say so to the owner (this happened with #264 and was fixed by #271).
- **When the owner asks to make a contributor's PR mergeable**, work on the contributor's own branch: rebase it onto
  `master` (keep their commits and authorship, use `--force-with-lease` pinned to the head you reviewed), fix what the
  live checks found in new commits on top, and add a "Maintainer changes" section to the PR body that says what was
  fixed, what was verified (unit tests and live checks with their counts) and the old head, so the author can reset
  their local branch. Re-check the author's branch head and comments right before every push. The owner merges. The
  December 2026 series (#206 to #212, #218, #221, #263) was handled this way, one PR at a time, in an order that
  leaves the fewest conflicts; after each merge the next PR is rebased and its generated coverage file regenerated.
