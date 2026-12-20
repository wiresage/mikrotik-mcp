---
id: 02-codebase/docs-and-manifest
title: Documentation and the API coverage manifest
summary: Where the docs live, the manifest rules, the numbers that drift by hand, the website repository, and README conventions.
tags: [codebase, docs, manifest, code-review]
as_of: 2026-12-20
sources: [AGENTS.md, "docs/README.md", "docs/api-coverage.yml", "#209", "#212", "#192", "#215", "#224", "#239", "#242", "#261", "#266", "#267"]
---

# Documentation and the API coverage manifest

## Where things live

| Path | What |
|---|---|
| `AGENTS.md` | Rules for coding agents. Changes with the design, in the same PR. |
| `CONTRIBUTING.md` | Rules for people: setup, feature areas, versioning, branching. The copy under `docs/` was removed as a duplicate (#215). |
| `docs/README.md` | Index of the documentation. |
| `docs/getting-started/` | Installation, testing, context-length optimisation. |
| `docs/integrations/` | Claude Code, Claude Desktop, MCP Inspector, MCPO. |
| `docs/reference/<area>/` | `README.md` per area plus one page per module (#224). Every tool must be named on its module's page. |
| `docs/examples/usage-examples.md` | Example tool calls. Every call must use a real tool and real parameters (#239 found 170 calls with a wrong prefix and 23 with parameters that did not exist). |
| `docs/articles/`, `docs/diagrams/` | Articles (fleet management, #117) and draw.io diagrams (#118). |
| `docs/api-coverage.yml` / `.md` | The manifest and its generated checklist. |
| `SECURITY.md` | Reporting process (see [../07-security/security-process.md](../07-security/security-process.md)). |

The website mikrotik-mcp.com is built from the separate repository `wiresage/mikrotik-mcp-website`.
A change to the `scope/` layout or to the contributor workflow needs a matching change there. On
2026-11-18 it still described the layout from before #224. Issue #216 asks to automate the sync.

## The API coverage manifest (#192)

- `docs/api-coverage.yml` lists RouterOS menus and commands with a `status` (`implemented`, `partial`,
  `planned`, `legacy`, `not_applicable`), the MCP `tools` that implement them, the manual argument names
  in `params`, deliberate omissions in `accepted_gaps`, and `notes`. Tools that do not map to one command
  are under `server_tools`; deliberately out-of-scope menus under `excluded`.
- `uv run python scripts/api_coverage.py --write` regenerates `docs/api-coverage.md`; `--check` fails CI
  when the checklist is stale, a registered tool is undeclared, a declared tool does not exist, or the
  file is invalid. A PR that adds tools without manifest entries fails once rebased (#188 did).
- **Declare tools under their real menus**, not under `server_tools` with a note. Five of six contributor PRs of
  December 2026 (#209, #210, #212, #206, #207) put new tools under `server_tools`, which left `/system/ntp`,
  `/ppp`, `/certificate` and `/ip/firewall/connection` shown as "not implemented" while the tools existed.
- **The progress line is generated, so every merge conflicts the next PR.** Each PR that adds commands changes the
  `Progress:` line in `docs/api-coverage.md`; after one merges, every waiting PR conflicts there. Resolve by
  regenerating (`--write`), never by hand. See "Rebasing a contributor's branch" in
  [testing-and-ci.md](testing-and-ci.md).
- Progress on 2026-12-20: 237 of 399 in-scope commands implemented (59%), 6 partial, 148 planned (181 of 348, 52%, on 2026-11-30).
- Known limits (2026-11-03): the counts cover only declared menus; the manual drift check only notices
  new direct sub-menus of menus that already have an implemented or partial command; `params` is not
  compared with the tools' schemas, so a manifest can claim a parameter the code does not send (#255
  found `configuration.ssid` claimed but not sent).
- The manual corpus (`manual.mikrotik.com/llms-full.txt`) is downloaded by the manual-only workflow and
  never committed; `docs/manual.lock.yml` changes only after a reviewed drift report.
- #267 (open) adds a Mermaid bar chart of coverage per section to the README, generated between markers
  by `--write` and guarded by `--check`. GitHub renders it; PyPI shows it as code because the README is
  also the PyPI description.

## Numbers that are written by hand and drift

`docs/getting-started/context-optimization.md` states the tool count, the read-only count and catalogue
sizes in several places. Nothing tests them. On 2026-12-20 it still says 253 tools and 114 read-only; master
has 302 and 137. #256 (open) refreshes the size figures and adds `scripts/catalogue_size.py`.
A test for these numbers is a queued follow-up (see [../08-open-threads/open-threads.md](../08-open-threads/open-threads.md)).

## Checking docs against code

A docs audit (#242) compared every reference page with the registered tools and found seven real
mismatches: parameters that did not exist, missing ones, "all parameters from create" on update pages
whose tools take fewer. Lessons:

- Reference pages use three formats for parameters (bullets, tables, inline lists); an audit has to read all three.
- A `(required)` marker can be conditional (on legacy wireless `radio_name` really is required). Check
  the source before calling a page wrong.

## README conventions

- Badge row at the top: website, presentations (#266), build, tests, PyPI monthly downloads (#261),
  licence, Discord, MCP Toplist, AddonAudit, mseep.ai (as a tag, #234).
- The `mcp-name` marker in the README must name the same registry entry as `server.json`.
- **Contributors section:** after an outside contributor's first merged PR, a small `docs(readme)` PR
  adds them (#152, #157, #183, #189, #193, #223, #230, #241, #253).
- A curated "Used by" list was tried and dropped for the downloads badge (#261). If it comes back:
  find users with code search for the package and image names, list only real deployments (not
  registries, crawlers or copies of the source), and never link a personal dotfiles repository that
  exposes someone's router address.
