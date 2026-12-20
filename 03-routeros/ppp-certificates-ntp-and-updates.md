---
id: 03-routeros/ppp-certificates-ntp-and-updates
title: PPP and VPN, certificates, NTP, package updates and connection tracking
summary: RouterOS facts behind the tools added in December 2026, verified live on 7.24.8 and 7.25.3 (CHR), with the traps each one set.
tags: [routeros, ppp, vpn, certificates, acme, ntp, package-update, conntrack, code-review, tools]
as_of: 2026-12-20
sources: ["#206", "#207", "#209", "#210", "#212", "#263", "#271"]
---

# PPP and VPN, certificates, NTP, package updates and connection tracking

Every fact here was seen on the lab routers, RouterOS 7.25.3 (stable) and 7.24.8 (long-term), unless another
version is named. Where a menu needs hardware or the internet, the file says how it was tested instead.

## PPP secrets and VPN servers and clients (#209)

- **A secret is not unique by name.** The same `name` can exist for two `service` values, and
  `set [find name=x]` or `remove [find name=x]` hits all of them. A tool must count first, and when a name is shared
  stop, list the services and ask for the one (`current_service` on update, `service` on remove).
- **A new VPN client interface is created disabled** (SSTP, OpenVPN and L2TP clients), and nothing is printed. A
  tool that documents "enabled by default" must send `disabled=no` or `disabled=yes` every time.
- **Names such as `user@example.com` and names with spaces are valid.** Quote them (`ros_quoted`), do not filter them.
- **RouterOS 7 has a list of named OpenVPN servers.** They are addressed by `name` and reject `enabled=` (a named
  server is switched with `disabled`). The tools read and change them; they do not create them.
- **L2TP has no `port` and no certificate property** in the server settings. The tool says so instead of sending
  them.
- **Disconnecting a session is confirmed** by checking that the session is gone.
- Shared secrets and passwords appear in the log in two forms, as typed and as RouterOS-escaped (a quote, a
  backslash or `$` doubles or escapes). Redact both (see [quoting-and-escaping.md](quoting-and-escaping.md)).
- Enumerations inside `where` are quoted (`service="sstp"`), like everywhere else on 7.24.
- A real SSTP tunnel between the two lab routers, both directions, was needed to test the session tools (a client
  that never connects has no session to disconnect).

## NTP client, NTP server and the clock (#212)

- Menus: `/system ntp client`, `/system ntp client servers`, `/system ntp server` and `/system clock`.
- The client takes IPv6 server addresses (no zone ids) and the mode `manycast`.
- A synchronised client really synchronises on the lab (time.cloudflare.com, 150 live checks), so the status can be
  read.
- **Reading a router that cannot be reached is not "disabled" and not "no servers".** It is a failure.
- `/system ntp server` answers on every interface the firewall lets through; enabling it is not a local change.
- Adding and removing a server were not confirmed; they now count the entry with the values that were sent, or count it gone.

## Certificates, ACME and CRLs (#210)

- An expired certificate can show as valid if the code compares dates. Use the router's own `expired` flag, and a
  `days` window for "expires soon". Failing ACME renewals and unsigned templates are separate findings.
- The ACME tool takes `domain_names`, `name` and `directory_url`, which replace the earlier `domain` and `email`
  (the call with `email` reported success). The request runs until the certificate is issued or fails, so follow it. Test it against a local ACME server (the
  kit's `fake_acme.py`); **never test ACME against Let's Encrypt** (rate limits, real validation).
- Exporting a missing certificate, importing a missing file and importing with a wrong passphrase all print
  something harmless and exit 0. Every write is confirmed by counting the certificate afterwards.
- The private key is exported only when `export-passphrase` is set. Say whether it was written.
- A passphrase containing `"` or `$` reached the server log through the command line; redact in both forms.
- `import_certificate` is annotated `DANGEROUS`.

## Package updates (#263)

- **`download` with no internet prints progress blocks, no error line, and leaves the stored status empty.** Judge the
  result from `/system package update print` after the command, not from the output. A downloaded update installs at
  the next reboot; `/system package update cancel` discards it.
- The tools judge success from the stored status fields, so a download that never reached the update server is
  reported as a failure instead of success.

## Connection tracking (#207)

- `/ip firewall connection print` with `where src-address~"198.51.100.1"` is a regular expression: it matches
  `198.51.100.10` too, and removing by it removes both. A single address uses `=` and a subnet uses `in`.
- `remove` of several ids in one command fails for all of them when one connection ends mid-way (connections end at
  any moment). Remove entry by entry, then check that the matched entries are gone.
- `print from=<n>` comes back empty if the connection that held position `n` ended in between. Read per connection
  with `limit` on the router instead.
- `/ip firewall connection tracking set max-entries=...` is read-only; RouterOS answers with a message that does not
  contain "error", so a check for that word calls it a success. Any output from a write is a refusal.
- `enabled=no` in the tracking settings stops NAT. The settings tool is `DANGEROUS`.

## Interface traffic (#206)

- `/interface monitor-traffic interface=x` accepts a unique prefix and also answers for the wrong interface.
  Select with an exact `[find name="x"]` first.
- `print stats` hides or cuts counter columns on a narrow terminal. The tool asks for a wide terminal so no column is
  dropped.
- Interface names with spaces, brackets, `@` or accented letters are valid; quote them.

## Found by the 0.34.0 health check on the Ubuntu lab (#271)

- **PoE:** `/interface ethernet poe` is missing on a CHR ("bad command name poe"). A tool for PoE must treat that
  answer as "this router has no PoE", not as a broken tool.
- **WireGuard peers:** `/interface wireguard peers print` without `detail` drops columns on the lab routers. Use
  `print detail`.
- **Bridge ports:** `port-cost-mode` must be quoted in `where` on 7.24 (see [console-and-where.md](console-and-where.md)).
