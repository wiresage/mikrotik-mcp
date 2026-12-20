---
id: 05-code-review/defect-patterns
title: Recurring defect patterns
summary: The 23 bug classes that have recurred in this repository, with examples, how each was caught and how to spot it in review.
tags: [code-review, defects, history, routeros, security]
as_of: 2026-12-20
sources: ["#206", "#207", "#209", "#210", "#212", "#218", "#221", "#263", "#127", "#128", "#145", "#155", "#156", "#162", "#169", "#178", "#180", "#182", "#192", "#196", "#197", "#217", "#224", "#227", "#229", "#245", "#255", "#257", "#264"]
---

# Recurring defect patterns

Ordered by how much damage they did. Each has: what happens, examples, how it was caught, and the cue to
look for in a diff.

## 1. A write that reports success when nothing happened

- **What:** the tool looks for "error"/"failure" in the output, finds none, says success. But RouterOS
  refusals do not always use those words, and a `set` through a `[find]` that matches nothing prints
  nothing at all.
- **Examples:** 41 write tools in v0.29.5 (#245); IPv4 `update_filter_rule` and `remove_user_ssh_key` on a
  missing id; `add_ip_address` and four others treated any reply without "error" as success.
- **Caught by:** the negative sweep (calls that cannot succeed, router compared before and after). Now
  guarded by the contract test over every write tool.
- **Cue:** `if "failure" in result` or `if "error" in result.lower()`; a `set [find ...]` without a count
  before it; a success message right after the write with no read-back.

## 2. Caller text that changes the command

- **What:** a value is put into a command without quoting. A `"` ends the string and the rest runs as
  more command; `$` expands; non-ASCII becomes blanks; passwords are stored wrong.
- **Examples:** free text in 17 write tools (#196); bridge filters in `READ` tools in the first version
  of #127; a wireless `name_filter` copied raw into a second command in #229 (fixed before merge).
- **Caught by:** the escape grid (nine kinds of text through every tool, read back) and code review.
- **Cue:** any `f'...="{x}"'` or `f"... {x}"` where `x` is a parameter and no `ros_quoted` or regex
  check is visible.

## 3. A `where` that matches nothing on one RouterOS release

- **What:** an unquoted enum, a decimal number stored as hex, a list, or a lower-case MAC in a `where`.
  The count is 0, so the tool reports a failure that did not happen (or "not found" for an item that exists).
- **Examples:** `protocol=udp` (#135, fixed in #169); `port-cost-mode=short` on 7.24.7 in `update_bridge`
  (#264, shipped in v0.34.0); list and MAC matching in CAPsMAN (#265, handled with `get` read-backs);
  `disabled=no` on Wi-Fi provisioning rules.
- **Caught by:** live checks on both the long-term and the stable release. Unit tests with fakes cannot see it.
- **Cue:** new `where` conditions with unquoted values; a PR tested on one RouterOS version only.

## 4. Reading the legend as data

- **What:** `print detail` prints "Flags: ..." even when nothing matches; code that checks for an empty
  string thinks something was found.
- **Examples:** 14 `get_*` tools never said "not found" (#178); a created queue "found" in the legend (#182).
- **Cue:** `if result.strip()` or `if not result` deciding "found".

## 5. Positions used as ids

- **What:** `print` positions are per session; every command here is a new session.
- **Examples:** filter rule numbers (#128), rule moves to a creation-order index (#177), IP address
  removal (#219), `create_nat_rule` reading `print from=<count-1>` (#245).
- **Cue:** a numeric `number` parameter passed straight into `set`/`remove`.

## 6. RouterOS 6 syntax or the wrong Wi-Fi family

- **Examples:** `routing-mark` instead of `routing-table` (#155); v6 blackhole and DNS cache syntax (#174);
  `ssid=` on `/interface wifi` and eight stub tools that told models security profiles do not exist on
  RouterOS 7 (#129, #255, fixed in #259).
- **Cue:** syntax copied from forum posts; a tool that returns advice instead of doing the work.

## 7. An annotation that does not match the behaviour

- **Examples:** `create_export` annotated `READ` while it writes a file (#145 review); `rollback_safe_mode`
  moved from `WRITE` to `DESTRUCTIVE` (#225).
- **Why it matters:** `--read-only` trusts the annotation.

## 8. Green checks on an old master

- **Examples:** #156 (12 failures once merged), #188 (5 failures after the manifest of #192 landed),
  #127, #191 (same manifest gap).
- **Cue:** the PR's last CI run predates recent merges; it adds tools and master requires manifest entries.

## 9. Parsing across records

- **Example:** the active-channel annotation of #229 took the channel from the record above when two
  radios were on auto, so one radio got both channels.
- **Cue:** a regex over the whole output with alternatives, instead of splitting per record first.

## 10. Docs that describe a setting wrongly

- **Examples:** `trusted` described as DHCP, RA and ARP trust (#257; it is DHCP snooping only); usage
  examples with tool names that did not exist (#239); update pages claiming "all parameters from create" (#242).
- **Why it matters:** the docstring is what the model reads; a wrong description becomes a wrong call.

## 11. Tests that stopped testing

- **Example:** #217 replaced the assertions of a regression test but kept its name and docstring, and
  duplicated a 23- and a 25-parameter signature (drift risk). Closed.
- **Cue:** a diff in a test file that removes asserts; copied long signatures.

## 12. Detecting a feature by the absence of an error

- **Example:** a CHR answers on `/interface wifi` and on `wifiwave2` with empty menus, so detection that
  only checks for "no error" picks a menu with nothing in it (#227, #256).
- **Cue:** "if the command does not fail, the feature exists".

## 13. Time-boxed tools shorter than their first frame

- **Example:** torch and the per-core profile print their first frame at 2 s; runs under 3 s returned
  nothing (#245).

## 14. Pipeline and workflow mistakes

- **Examples:** every merge released, even docs (#162); merges seconds apart released the same version
  and skipped PyPI uploads (#180); a comment-triggered workflow gave the model a shell and network access
  while reading untrusted PR text (#197, first version).
- **Cue:** `on: push` without a paths guard; no `concurrency`; `--allowedTools` with `Bash(...)` or
  `WebFetch` in a comment-triggered job; unpinned plugins or actions.

## 15. Secrets in logs

- **Examples:** escaped passwords logged although the raw form was redacted (#156); IPsec keys in SA
  output (#190); scheduler `on-event` holding tokens (#168 review).
- **Cue:** a new parameter named password, key, secret or passphrase without `redact=`.

## 16. A clear, remove or reset path that RouterOS does not have

- **Examples:** "pass an empty string to clear `jump_target`" and "`reject_with=''` clears it" sent `!jump-target` /
  `!reject-with`, which are syntax errors on 7.24 and 7.25 (#218, #221).
- **Cue:** a docstring promising that an empty value clears something. Run the clear path on both routers.

## 17. A property RouterOS stores and hides

- **Examples:** `jump-target` on an `accept` rule and `reject-with` on a `drop` rule are accepted and never printed,
  so the tool said "created" with a value that is not there (#218, #221).
- **Cue:** an optional property that only some actions use. Refuse the combination on create; read an update back.

## 18. A name filter, or a name that is not unique

- **Examples:** allow-list regexes that refused `user@example.com`, names with spaces and accented letters (#206, #209);
  `interface="x"` matching a unique prefix and answering for another interface (#206); a PPP secret identified by name
  only, so `set [find name=x]` edited two services (#209).
- **Cue:** a regex on a name; `[find name=...]` on a menu where the same name can repeat. Quote, count, and when more
  than one matches stop and say how to choose.

## 19. A regular expression where a value was meant

- **Examples:** `src-address~"198.51.100.1"` matched `198.51.100.10` too, and removing by it removed both (#207).
- **Cue:** `~` in a `where` built from a caller's value. Use `=`, or `in` for a subnet.

## 20. Judging a command by its output

- **Examples:** a package download without internet printed progress and no error (#263); `max-entries` is read-only and
  the check looked only for "error" and "failure" (#207); an ACME call with `email` reported success (#210); a
  read-back that compared substrings passed when the setting was not printed at all (#212).
- **Cue:** success decided by the absence of a word. Read the stored status, compare the printed value exactly.

## 21. An unreadable router described as a state

- **Examples:** an unreachable or unknown device answered "disabled" or "no servers configured" (#212).
- **Cue:** a read tool whose error path returns text that looks like data. Failures say "Failed to read ...".

## 22. A manifest that hides the work

- **Examples:** nine NTP tools, sixteen PPP tools and the certificate tools declared under `server_tools` with a note,
  so their menus stayed "not implemented" (#209, #212, #210).
- **Cue:** new tools in `server_tools`. Declare them under the real menus.

## 23. A fix that was reviewed and not made

- **Examples:** #264 was merged with an open critical thread about `port-cost-mode`; the next full check found it
  broken on 7.24 (#271).
- **Cue:** a critical review thread with no resolution at merge time. Fix it on the branch, or do not merge.

