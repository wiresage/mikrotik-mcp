---
id: 02-codebase/tool-contract
title: The tool contract
summary: Everything a tool must do to be accepted, with the reasons and the incidents behind each rule; the companion to AGENTS.md "Writing tools".
tags: [codebase, tools, code-review, routeros]
as_of: 2026-12-20
sources: [AGENTS.md, "#206", "#207", "#209", "#210", "#212", "#218", "#221", "#263", "#272", "#273", "#169", "#178", "#196", "#245", "#248", "#264", "#265"]
---

# The tool contract

`AGENTS.md` ("Writing tools", "Pick the annotation honestly", "Declare the tool in the API coverage
manifest", "RouterOS behaviour that has caused bugs here") is the rulebook. This page lists the same
contract as checks, adds what was learned after those sections were written, and says why each rule
exists.

## 1. Shape

- Function `mikrotik_<verb>_<resource>`, registered as `@mcp.tool(name="<verb>_<resource>",
  annotations=annotate(PRESET, "Title"))`. Verb first: the reviewer asked for `monitor_wireless_frequency`
  instead of `frequency_monitor` (#229). Enforced by `tests/unit/scope/test_tool_names.py` (#248).
- `ctx: Context` first, `device: Optional[str] = None` last and passed on to the connector.
- Return a string. Message shapes used across the tools:
  `"Failed to <verb> <thing>: <router text>"`, `"<Thing> '<name>' not found."`,
  `"No <things> found matching the criteria."`, `"<Thing> updated successfully:\n\n<details>"`.
- One-sentence docstring. A `Notes:` block only for what a model would get wrong otherwise (exact versus
  substring filters, required combinations, what a scan interrupts). Every word is sent with every request.

## 2. Inputs are validated before anything is sent

- `Literal[...]` for fixed sets; `Annotated[int, Field(ge=..., le=...)]` for ranges. The MCP SDK
  validates both against the schema before the function runs, so a wrong value never reaches the router.
- Anchored regexes with `re.fullmatch` for ids, durations, priorities, MACs, address ranges, VLAN lists.
  `fullmatch` matters: `re.match(r"^\d+$", "15\n")` succeeds, `fullmatch` does not, and a newline in a
  command starts a second command.
- Let RouterOS refuse what it refuses clearly (out of range, unknown interface) and report its text.
  Validate up front what it would refuse with a confusing message or, worse, accept wrongly.

## 3. Every interpolated value is quoted or validated

- Free text (comments, log prefixes, TXT records, SSIDs, passwords, regexps) goes through `ros_quoted`
  (#196). See [../03-routeros/quoting-and-escaping.md](../03-routeros/quoting-and-escaping.md).
- Names, filter values and ids are caller input too. Quote them (`name="{ros_quoted(x)}"`) or validate
  them with a regex. A raw `where name="{x}"` lets a quote in `x` end the string and start a new
  command, even in a `READ` tool, which then bypasses `--read-only` (#127 review).
- Enum values in `where` are quoted (`protocol="udp"`, #169). An unquoted enum can match nothing
  without an error. #264 broke this rule: `port-cost-mode=short` matches nothing on RouterOS 7.24.7.

## 4. Writes tell the truth (#245)

- **Any output from `add`, `set` or `remove` is a refusal** (`refused()`). Refusals do not always contain
  "error" or "failure" (`not enough permissions (9)`, `bad parameter ssid`, `no such item`).
- **Count before `set`/`remove` through `[find ...]`** (`is_missing()`): a `find` that matches nothing is
  silent, so without the count the tool would report success for a missing item.
- **Confirm after the write.** Count the item with every field you set in the `where` clause, or read the
  values back. Report success only then. Every field you set should be checked, not only some.
- **`add`:** `:put [<menu> add ...]` echoes the new `*id`; confirm by `.id=`.
- **Lists:** read them back with `get` and compare them in Python as sets. `where` compares list
  properties differently on 7.24 and 7.25 (see
  [../03-routeros/console-and-where.md](../03-routeros/console-and-where.md)).
- **Stored forms differ from what you sent.** Priorities are stored as hex (`4096` becomes `0x1000`),
  durations as `00:00:15`, MACs in upper case. Compare in the stored form or normalise first.
- The contract test `tests/unit/scope/test_write_tools_tell_the_truth.py` calls every write tool against
  a router that holds nothing and one that refuses every write. It finds new tools by itself. Since #272 and
  #273 it reaches every tool (it used to retry only on one wording) and no longer excuses a success claim that
  just repeats the router's refusal text.

## 5. Reads say what they found

- `print detail` prints the Flags legend even when nothing matches; decide "nothing found" by looking
  for real data (`"name=" in result`), not for an empty string (#178).
- Never return print positions as ids. Use `print detail show-ids` (prints `*ids` in place of positions)
  or `:put [find ...]`.
- No interactive or streaming commands (`follow`, `monitor` without `once`). Time-boxed tools such as
  torch and the CPU profile need at least 3 seconds, because RouterOS prints the first frame at 2 s (#245).

## 6. Annotation and modes

- The preset is a safety control: `--read-only` exposes `READ` tools only. Anything that creates a file
  (`/export file=`, backups) is not `READ`. Scans that occupy a radio briefly stay `READ` when the
  docstring says what they interrupt.
- A tool whose output can contain secrets must work with `--sensitive-hiding`, or be listed in
  `SENSITIVE_TOOLS` so that mode hides it. Pass secrets in `redact=`, raw and escaped.

## 7. Everything that ships with a tool

- Tests in `tests/unit/scope/<area>/test_<module>.py`: the exact command string, the refusal path, the
  nothing-matched path, a read-back mismatch, validation refusals. A bug fix comes with a test that
  fails without it.
- Manifest entry in `docs/api-coverage.yml`, then `scripts/api_coverage.py --write` and `--check`.
- Reference page `docs/reference/<area>/<module>.md`, linked from the area README and
  `docs/reference/README.md`. If the module's scope changes, update the one-line descriptions in those
  indexes too (they still described bridge as "VLAN table and PVID" after #264 added bridge settings).
- The tool counts in `docs/getting-started/context-optimization.md` are written by hand and drift with
  every new tool (see [docs-and-manifest.md](docs-and-manifest.md)).
- Live verification for anything new on RouterOS: both lab routers, long-term and stable (see
  [../04-lab-and-health-check/lab.md](../04-lab-and-health-check/lab.md)). Unit tests with fakes cannot
  catch a `where` clause that matches nothing on one RouterOS release (#264).

## 8. Lessons added in December 2026

Each comes from a defect found by live checks on both lab RouterOS releases, in contributors' PRs that had green CI.

- **Run the clear path live.** `set ... !jump-target` and `set ... !reject-with` are syntax errors on RouterOS 7.24
  and 7.25, so the documented "pass an empty string to clear" could never work. Unit tests that assert the command
  string pass anyway. Refuse the empty value and say what to change instead (the action).
- **RouterOS accepts a property on an action that does not use it, and hides it.** `jump-target` and `reject-with`
  on an `accept` rule are stored invisibly. Refuse such a create, and read an update back
  (`print count-only where .id=... reject-with="x"`), or the argument is dropped while the tool says success.
- **Enumerations are `Literal`s checked on both releases**, not free text behind a blacklist (#221). The client
  then sees the choices and a bad value never reaches the router.
- **Names are quoted, never filtered** (#206, #209). An allow-list refuses names RouterOS allows. A selector is
  exact: `[find name="x"]`; `interface="x"` accepts a unique prefix and answers about another interface.
- **A `~` filter is a regular expression.** An address filter that must hit one address uses `=`, and a subnet
  uses `in` (#207); `192.0.2.1` also matches `192.0.2.10`.
- **A command that prints progress and no error proves nothing.** `/system package update download` without an
  internet connection prints its progress blocks and leaves the stored status empty. Read the status afterwards
  and judge that (#263).
- **An unreadable router is not a verdict** (#212). An unreachable or unknown device must never be shown as
  "disabled" or "no servers"; answer "Failed to read ...".
- **A settings read-back compares the printed value exactly.** A substring test passes when the print does not
  show the setting at all (#212). RouterOS ends every line with CR LF and pads it.
- **Do not offer what RouterOS makes read-only** (`max-entries`, #207) and do not claim a default RouterOS does
  not have: new PPP client interfaces are created *disabled* by RouterOS, so the tool sends `disabled` always (#209).
- **A name can be shared.** A PPP secret is identified by name and service; `set [find name=...]` hits all of them.
  Stop, list the services and ask for the one (#209).
- **One dead id breaks a list.** `connection remove` of several ids fails with "no such item" and removes none if
  one id has vanished; loop per entry with `on-error` (#207).
- **Declare the tools under their real menus in the manifest.** Five of six contributor PRs put them under
  `server_tools` with a note, which left the menus "not implemented" in the coverage picture.
