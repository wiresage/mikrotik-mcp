---
id: 03-routeros/console-and-where
title: Console behaviour, find and where
summary: What RouterOS prints for writes and refusals, how find/where match values on 7.24 versus 7.25, ids versus positions, get, unsetting and atomic set.
tags: [routeros, where, console, code-review, tools]
as_of: 2026-12-20
sources: [AGENTS.md, "#207", "#209", "#218", "#221", "#271", "#128", "#135", "#169", "#177", "#178", "#245", "#257", "#264", "#265"]
---

# Console behaviour, find and where

## Writes and refusals

- A successful `add`, `set` or `remove` prints nothing. A refusal prints text with exit status 0. The
  text does not always contain "error" or "failure": `not enough permissions (9)`,
  `expected end of command`, `no such item`, `bad parameter ssid`, `input does not match any value of X`,
  `value of forward-delay is out of range (00:00:04 .. 00:00:30)`, `failure: mstp requires vlan-filtering`.
  (Verified on 7.24.6 to 7.25.2.)
- A `set` is atomic: if one argument is refused, nothing in that `set` changes. (7.24.7, 7.25.2)
- `set`/`remove` through `[find ...]` that matches nothing succeeds silently. An id that does not exist
  (`*FFFF`) or a position that does not exist (`77`) answers `no such item`. (7.24.6, 7.25.1)
- `:put [<menu> add ...]` prints the new `*id`.
- There is no `unset` command: `set <item> !prop` unsets a property, and `where !prop` matches items
  where it is unset. (7.24.7, 7.25.2) **Not for every property:** `set <rule> !jump-target` and
  `set <rule> !reject-with` are syntax errors on 7.24.8 and 7.25.3. A rule stops jumping or rejecting only by changing
  its `action`. (#218, #221)
- A property that the rule's action does not use (`jump-target` on `accept`, `reject-with` on `drop`) is **accepted
  and hidden**: the add succeeds, the property is stored and never printed. Refuse such a create; read an update
  back with `print count-only where .id=... prop="x"`. (7.24.8, 7.25.3)
- `jump-target` values containing `$` or non-ASCII characters are stored cut off; a backslash is a syntax error
  unless the value goes through `ros_quoted`. (7.24.8, 7.25.3)

## Reading

- `print detail` prints the Flags legend even when nothing matches (#178).
- `print count-only where ...` counts; `:put [:len [<menu> find where ...]]` is equivalent.
- `print detail show-ids` prints `*ids` in place of row positions. (7.24.7, 7.25.2)
- `proplist=` on `print detail` leaves fields out of a result.
- Positions (`0`, `1`, ...) are a per-session map that any `print` rebuilds, and every command here uses
  a new SSH session. Use `*ids`, or `:pick [find] N` in the same command (#128, #177).
- `:put [<menu> get <item> <prop>]` and `:tostr`: lists come back joined with `;`, booleans as
  `true`/`false`, an unset value as an empty string, durations as `00:00:15`, bridge priority as hex
  (`0x1000`). On `/interface wifi capsman` and `cap`, `enabled` comes back as `yes`/`no`. (7.24.7, 7.25.2)
- Reading several values in one command saves SSH round trips:
  `:put ("a=" . [:tostr [<menu> get <item> a]])` and so on, one line per property.

## Matching in `where` (the version differences)

These caused real bugs. When in doubt, read the value back with `get` and compare it in Python.

| Case | 7.24.7 (long-term) | 7.25.2 (stable) | Rule |
|---|---|---|---|
| Unquoted enum value, `port-cost-mode=short` on `/interface bridge` | matches **nothing** | matches | Always quote: `port-cost-mode="short"` (matches on both). Same rule as `protocol="udp"` (#135, #169). The unquoted check shipped in v0.34.0 (#264). |
| Bridge `priority=32768` (decimal) | no match | match | Stored as hex; `priority=0x8000` matches on both. |
| List property, comma form: `supported-bands="5ghz-ax,5ghz-ac"`, also `slave-configurations`, `address-ranges`, `channel.frequency` | no match | match | Read lists back with `get`, compare as sets (#265). |
| One element of a list, `supported-bands=5ghz-ax` | never tests membership | never tests membership | Use `[:find $list "x"]` in a script. |
| Lower-case MAC, `radio-mac=aa:bb:...` | no match | match | Send MACs in upper case. |
| `/interface wifi provisioning where disabled=no` | 0 even for an enabled rule | 0 even for an enabled rule | Use the bare flags `disabled` / `!disabled` there. On `/interface bridge` `disabled=no` works on both. |
| `comment=""` | does not match an item without a comment | same | Match such items another way. |
| `src-address~"198.51.100.1"` | regular expression: also matches `198.51.100.10` | same | Use `=` for one address, `in` for a subnet (#207). |
| `where dst-port=5555` unquoted | no match | match | Quote it: `dst-port="5555"`. |

## Values RouterOS stores differently from what you send

- Bridge priority: decimal or hex in, hex out (`4096` becomes `0x1000`, `65535` becomes `0xFFFF`).
- Durations: `15`, `15s` become `00:00:15`. A bare number means seconds.
- `country` (Wi-Fi) is case-sensitive: `Netherlands`, `"United States"`.
- RouterOS ends every console line with CR LF and pads lines to the terminal width. Compare printed values after
  stripping, and never test a value with `in` on the raw text (#212).

## Things that hang or mislead

- Interactive or streaming commands (`follow`, `monitor` without `once`) hang the non-interactive session.
- A router's Flags legend, banners or echoed fragments are not data. Decide "found" by real fields.
