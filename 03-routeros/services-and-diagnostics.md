---
id: 03-routeros/services-and-diagnostics
title: Services, diagnostics and the system
summary: RouterOS facts for firewall, NAT, DNS, routes, IPsec, netwatch, scheduler, logs, backups, safe mode, SSH and the time-boxed diagnostics.
tags: [routeros, firewall, dns, routing, ipsec, diagnostics, safe-mode, ssh, code-review]
as_of: 2026-11-30
sources: ["#123", "#128", "#131", "#132", "#133", "#134", "#137", "#138", "#155", "#168", "#172", "#174", "#176", "#177", "#179", "#186", "#190", "#191", "#245", "#249"]
---

# Services, diagnostics and the system

## Firewall and NAT

- Rule positions from `print` are per-session; tools resolve them to `*ids` (#128) and move rules to the
  requested position, not to a creation-order index (#177).
- `action=jump` needs `jump-target`; `action=reject` takes `reject-with`. Neither parameter exists in the
  filter tools yet (issues #137 and #138; PRs #218 and #221 open).
- A filter rule with no match conditions matches everything; the create tool warns about it (#132).
- `in-interface-list` / `out-interface-list` are supported (#123).
- `create_nat_rule` once appended "no such item" to its success answer because it read the new rule back
  with `print from=<count-1>` in a fresh session. `:put [add ...]` gives the id directly (#245).

## DNS

- Regexp entries are created without a name; the regexp must be escaped (#176).
- RouterOS 7 syntax for the cache commands (#174). Name resolution tests use `:resolve` (#133).
- `set_dns_servers` with an empty list must send `servers=""` to clear (#245).

## Routes

- RouterOS 7 uses `routing-table`, not v6's `routing-mark` (#155). Blackhole routes use v7 syntax (#174).

## IPsec, netwatch, scheduler, system (#168, #185, #186, #190)

- Installed SAs under NAT-T carry the port in their endpoints (`:4500`), so an exact address filter
  never matches them.
- `enc-key` and `auth-key` in SA output are redacted (#190).
- A scheduler's `on-event` can hold credentials (URLs with tokens); treat it as sensitive output.
- A router younger than five minutes holds netwatch probes for `startup-delay=5m`, so a fresh router
  shows no status yet. Netwatch tools read the live state (#186).

## Logs and backups

- `/log print` has no `limit` argument; the log tools were rebuilt on syntax that exists (#134).
- RouterOS cannot clear its log. `clear_logs` only explains that, so it is not a write.
- `restore_backup` on RouterOS 7 needs `password=""` when there is no password, and success is the reply
  "restored, rebooting now" (#179).
- `/export file=...` and `/system backup save` create files on the router, so they are not reads.

## Safe mode (#48, #249)

- Commit only after RouterOS has released safe mode. Hanging up 0 ms after Ctrl+X reverted 7 of 8
  changes in a test; 5 ms or more kept them all.
- The console echo wraps at 220 columns, so long commands (long comments) came back garbled before #249
  read output between per-call markers (41 of 71 long-comment calls were wrong on the old code, 0 after).
- Errors inside safe mode must answer at once (0.1 s after #249, 30 s before).
- The read loop re-normalises the whole buffer on every poll, so very large outputs (about 2 MB) hit the
  30 s timeout. A queued follow-up.

## SSH

- A command the device never answers is cut off by `command_timeout` (#172, default 180 s).
- SFTP refusals caused by the user's `ftp` policy are explained instead of "Channel closed" (#131).
- With SSH agent auth and no key selector, RouterOS drops the connection after the first rejected key
  ("No existing session"); select the key by fingerprint (#187).
- A device that never sends an SSH banner makes paramiko log a traceback; #256 (open) filters that noise.

## Diagnostics (#191, #245)

- Torch and the per-core CPU profile print their first frame after 2 s: runs shorter than 3 s print
  nothing. `/tool profile` accepts `total`, `all` or a CPU number.
- Torch, sniffer and the profiler print nothing when nothing matches. That is an answer, not a failure.
- Torch's `port` filter still lets the CHR's background ICMP and ICMPv6 through; to test "nothing to
  show", filter by `ip-protocol=tcp` as well.
