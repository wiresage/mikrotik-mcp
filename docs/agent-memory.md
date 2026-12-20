# Agent memory (the `agent-memory` branch)

The [`agent-memory`](https://github.com/wiresage/mikrotik-mcp/tree/agent-memory) branch of this repository is **for
agent memory**. It is not part of the software. It holds the notes the maintainer agent keeps about this project, as
markdown files, so that another agent (or a person) can pick up the context without reading months of pull requests.

## What the branch is, and what it is not

- It is an **orphan branch**: it shares no history with `master`.
- It holds **only markdown files**. There is no source code, no test and no documentation that the website is built
  from.
- It is **never merged into `master` and never released**. Nothing on it ends up in the PyPI package, the Docker image
  or the website, and pushing to it does not start a release.
- Do not open a pull request against `master` that edits it, and do not target it with a feature or a fix. The
  owner and the maintainer agent keep it current with commits on the branch itself.

## Who it is for

- **A review agent** (or a reviewer) that needs this project's standards, the defects found here before, and the
  RouterOS behaviour behind them. Start with `05-code-review/README.md` on the branch.
- **An agent or a person new to the repository** who wants the reasons behind the design, the release history and
  what is still open. Start with the branch's `README.md`.

You do not need it to contribute. [CONTRIBUTING.md](../CONTRIBUTING.md) and [AGENTS.md](../AGENTS.md) are the rules;
the branch is background that explains them.

## What it holds

| Folder | Contents |
|---|---|
| `00-onboarding` | Reading paths, the project at a glance, roles and working agreements, glossary |
| `01-history` | Timeline, release milestones, the decision log with reasons and pull request numbers |
| `02-codebase` | Architecture, the tool contract, testing and CI, the release pipeline, docs and the API coverage manifest |
| `03-routeros` | RouterOS behaviour verified on real routers, by topic, with the versions it was seen on |
| `04-lab-and-health-check` | The RouterOS lab, the health-check kit and the results of every health-check run |
| `05-code-review` | The review process, the checklist, recurring defect patterns, pull request history, contributors |
| `06-ecosystem`, `07-security`, `08-open-threads` | Sibling repositories and automation, the public side of the security process, what is open now |

`README.md` on the branch is the guide (file format, how to search, how far to trust it) and `INDEX.md` lists every
file with a one-line summary.

## How to read it

```bash
git fetch origin agent-memory
git show origin/agent-memory:README.md                            # the guide
git ls-tree -r --name-only origin/agent-memory                    # every file
git grep -n "port-cost-mode" origin/agent-memory                  # search it
git worktree add ../mikrotik-mcp-agent-memory origin/agent-memory # or check it out next to this clone
```

It can also be browsed on GitHub: [github.com/wiresage/mikrotik-mcp/tree/agent-memory](https://github.com/wiresage/mikrotik-mcp/tree/agent-memory).

## How far to trust it

- Every file has front matter with an `as_of` date and the `sources` (pull request and issue numbers) its facts come
  from. Check the date before you rely on a fact; it goes stale as the code changes.
- **When the branch and this repository disagree, the repository is right.** Fix the branch's note rather than the
  code to match it, or tell the owner.
- RouterOS facts name the versions they were seen on. A behaviour verified on one release may differ on another.

## What is deliberately left out

No secrets or credentials, no personal details beyond the owner's public GitHub handle, no details of privately
reported security issues, and no raw conversation transcripts. Security reports go through the private channel in
[SECURITY.md](../SECURITY.md), not through this branch.
