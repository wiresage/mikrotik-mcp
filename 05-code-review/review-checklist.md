---
id: 05-code-review/review-checklist
title: Review checklist
summary: The concrete checks a reviewer runs on a mikrotik-mcp pull request, each tied to a past defect.
tags: [code-review, checklist, tools, routeros, security]
as_of: 2026-12-20
sources: [AGENTS.md, "#127", "#145", "#156", "#169", "#178", "#188", "#192", "#196", "#197", "#217", "#224", "#229", "#245", "#257", "#264", "#265"]
---

# Review checklist

Each item names the defect that taught it. "Pattern" links go to [defect-patterns.md](defect-patterns.md).

## A. Before reading the code

- [ ] Test-merged onto current `master`; full unit suite passes; `api_coverage.py --check` and
      `uv lock --check` pass. (#156, #188: green PR checks, red after merge.)
- [ ] The PR has one concern and targets `master`. Its commit types match what it does (`feat` = minor
      release, `fix` = patch, `docs` = none).
- [ ] Which other open PRs touch the same files? Shared lines that conflict often: area `__init__.py`
      import lists, `docs/api-coverage.yml` and `.md`, `docs/getting-started/context-optimization.md`,
      README contributors.

## B. Placement and shape

- [ ] Module in the right area, named after its RouterOS menu, imported one name per line in the area
      `__init__.py` (#224; `test_layout.py` checks most of this).
- [ ] Tool name verb first, function `mikrotik_<name>`, `ctx` first, `device` last and passed on (#229, #248).
- [ ] One-sentence docstring; `Notes:` only for the non-obvious; no repeated `device` explanation.
- [ ] Every tool the PR adds is mentioned in its body, tests and docs. (#229 added a second tool that none
      of them mentioned.)

## C. Inputs and quoting

- [ ] Every value interpolated into a command is quoted with `ros_quoted` or validated with an anchored
      regex and `re.fullmatch`: free text, **names, ids, filters**, regexps. (#196, #127, #229)
- [ ] Enum values in `where` are quoted: `x="value"`. (#169; #264 shipped `port-cost-mode=short`, which
      matches nothing on 7.24.7.)
- [ ] Fixed sets use `Literal`, ranges use `Field(ge=, le=)`.
- [ ] Secrets are passed in `redact=` raw and escaped; nothing secret goes into `ctx.info` (#156).

## D. Writes tell the truth (#245)

- [ ] Any output from a write is treated as a refusal (`refused()`), not only "error"/"failure" text.
- [ ] `set`/`remove` through `[find]` counts first and answers "not found".
- [ ] Success is reported only after a read-back or count that covers **every field that was set**.
      Ask which fields are not checked and why (#264 left `priority` and durations unchecked; fine only
      because they cannot silently differ).
- [ ] The read-back matches the stored form: hex priorities, `00:00:15` durations, upper-case MACs,
      `;`-joined lists from `get`.
- [ ] List values are compared as sets after `get`, not with a `where` (#265).
- [ ] `remove` of something other items reference: does RouterOS leave a dangling reference silently?
      (CAPsMAN configurations do, #265.)
- [ ] A clear or unset path exists in RouterOS before the docstring promises it (`!jump-target` and `!reject-with` do
      not, #218, #221). Run it on both routers.
- [ ] An optional property that only some actions use is refused when the action does not use it (RouterOS stores and
      hides it).
- [ ] A `where` built from a caller's value uses `=` (or `in` for a subnet), never `~` (#207).
- [ ] A name is quoted, not filtered, and a name that can repeat is counted before `set` or `remove [find name=...]`
      (#206, #209).
- [ ] An unreadable router answers "Failed to read ...", never "disabled" or "none configured" (#212).
- [ ] A settings read-back compares the printed value exactly (#212).

## E. RouterOS versions

- [ ] Every new `where`/`find` condition is known to match on **both** the long-term and the stable
      release. Unquoted enums, decimal priorities, lists, lower-case MACs and `disabled=no` on some menus
      do not (see [../03-routeros/console-and-where.md](../03-routeros/console-and-where.md)).
- [ ] RouterOS 7 syntax, not v6 (`routing-table`, `configuration.ssid`, v7 cache and blackhole syntax).
- [ ] The author says which RouterOS versions they tested on, and on what (CHR or hardware). Hardware-only
      features (radios, PoE) need real output in tests, not hand-written fixtures (#229).

## F. Reads

- [ ] "Nothing found" is decided by real data, not by an empty string (the Flags legend, #178, #182).
- [ ] Output is parsed per record; nothing is taken from a neighbouring record (#229 dual-band bug).
- [ ] No print positions handed out as ids; `show-ids` or `*ids` (#128, #219).
- [ ] No interactive commands; time-boxed commands run at least 3 s (#245).

## G. Annotations, modes, secrets

- [ ] The preset is honest: nothing that writes, including a file, is `READ` (#145 review: `create_export`).
      Lockout-capable changes (`disabled`, VLAN filtering on a management bridge) are at least
      `WRITE_IDEMPOTENT`; `DANGEROUS` is for restore, import, reset.
- [ ] Output that can contain credentials works with `--sensitive-hiding` or is in `SENSITIVE_TOOLS`.

## H. Tests

- [ ] Tests assert exact command strings, cover the refusal path, the nothing-matched path and a
      read-back mismatch. A bug fix includes a test that fails without it.
- [ ] No test was weakened while keeping its name. (#217 replaced the assertions of a regression test
      and kept its name and docstring.)
- [ ] Free-text parameters of a new module are covered by `test_free_text_quoting.py` (its `MODULES` list).

## I. Docs and manifest

- [ ] New tools are declared under their real menus in `docs/api-coverage.yml`, not under `server_tools` (#209, #212).
- [ ] Manifest entry with the right status, tools and manual parameter names; `api-coverage.md`
      regenerated; the manifest claims only parameters the code sends (#255).
- [ ] Reference page names every new tool and parameter correctly; the area README and
      `docs/reference/README.md` descriptions still fit the module (#264 left them stale).
- [ ] Hand-written counts in `context-optimization.md` (tools, read-only tools) updated or noted.
- [ ] Docstrings and docs describe each setting's real meaning (#257: `trusted` is DHCP snooping trust only).

## J. Workflows and supply chain

- [ ] A workflow that runs on PR or comment events gives untrusted text no shell, network or secrets;
      third-party actions and plugins are pinned by commit; publishing runs in a separate job with the
      least permissions (#197).
- [ ] Dependency changes come with `uv.lock` regenerated by the pinned uv minor.

## K. Contributor etiquette

- [ ] Author not mid-fix before you push, reply or resolve.
- [ ] First-time contributor's CI may sit in `action_required`; say so, do not approve without the owner.
- [ ] After the merge of a first PR, the contributor gets a README contributors entry (small docs PR).
