---
id: 06-ecosystem/related-repositories
title: Related repositories, listings and automation
summary: The sibling projects in the wiresage organisation, where the server is listed, and the bots and workflows around the repository.
tags: [ecosystem, ci, operations]
as_of: 2026-11-30
sources: ["#64", "#170", "#194", "#195", "#197", "#213", "#231", "#250", "#252", "#254", "#258"]
---

# Related repositories, listings and automation

## Sibling repositories in the `wiresage` organisation

| Repository | What it is | Notes |
|---|---|---|
| `wiresage/mikrotik-mcp-website` | Source of mikrotik-mcp.com | Must follow layout and workflow changes of this repo (issue #216 asks to automate it). |
| `wiresage/routeros-lsp` | A Language Server for RouterOS `.rsc` scripts, Python, on PyPI as `routeros-lsp` | Same release pipeline shape (GitVersion, paths guard, trusted publishing) but three-part versions. Never put LSP code into this repo. |
| `wiresage/routeros-skills` | RouterOS knowledge as Claude skills (34 skills) | |
| `wiresage/claude-plugins` | Claude Code plugin marketplace named `wiresage` (the name `claude-plugins` is reserved by Claude Code) | One plugin, `mikrotik@wiresage`: the skills, plus this server (`uvx mcp-server-mikrotik`) and the LSP (`uvx routeros-lsp --stdio`) wired in. Uses an HTTPS `url` source because the `github` source clones over SSH. |
| `wiresage/wiresage.dev`, `wiresage/.github` | Organisation website and profile | |

## Where the server is listed

- MCP registry: `io.github.wiresage/mikrotik-mcp`, published by CI (#64). The old
  `io.github.jeff-nasseri/mikrotik-mcp` entry is deprecated.
- MCP Toplist (issue #170: listing still to be moved to the new owner), Glama (issue #194: quality
  score), MseeP.ai (issue #213: path still names the old owner), AddonAudit (#195). Badges for these are
  in the README.

## Automation around pull requests

| Workflow | Trigger | What it does |
|---|---|---|
| `ci.yml` | PR to `master` | Unit tests 3.10 to 3.12, lockfile gate, install path, GitVersion. |
| `claude.yml` | `@claude` in a comment by an account with write access | Runs Claude on the PR. With the explainer prompt it writes a narrated video, and a separate `publish` job posts it to bisque.today/p/wiresage/mikrotik-mcp (#197). Costs about $0.50 and 3 to 5 minutes per PR; run one at a time. The bot account cannot trigger it. |
| `pr-demo.yml` | PR opened or updated | Comments an illustrated GIF of the change (#231). Issue #258: show the real tool change and skip PRs without one. |
| `discord-pr.yml` | PR opened, updated, closed | Posts to the community Discord, one thread per PR, every commit in the thread, author and committer named (#250, #252, #254). |
| `publish.yml`, `docker-publish.yml` | Push to `master` that changes a shipped file | Releases (see [../02-codebase/release-pipeline.md](../02-codebase/release-pipeline.md)). |
| `check-api-coverage.yml` | Manual only | Compares the manifest with MikroTik's manual corpus. |

Explainer runs: if a run ends with `claude=success publish=skipped`, read Claude's reply; it usually
means the session tried a command its allow-list denies. Do not widen the allow-list: it is the security
design of #197.
