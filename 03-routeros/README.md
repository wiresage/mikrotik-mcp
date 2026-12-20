---
id: 03-routeros/README
title: RouterOS knowledge (index)
summary: Index of RouterOS behaviours that the code depends on, verified on real routers, with the versions they were seen on.
tags: [routeros, index, code-review]
as_of: 2026-12-20
sources: [AGENTS.md "RouterOS behaviour that has caused bugs here", this folder]
---

# RouterOS knowledge

`AGENTS.md` lists the RouterOS behaviours that caused bugs early on. These files collect everything
learned since, with the RouterOS versions each fact was seen on. Most were verified live on the lab
routers (see [../04-lab-and-health-check/lab.md](../04-lab-and-health-check/lab.md)):

| Period | Versions in the lab |
|---|---|
| until 2026-11-01 | 7.21.4 on both routers |
| 2026-11-01 | 7.25 (stable) and 7.23.8 (long-term) |
| 2026-11-11 to 2026-11-27 | 7.25.1 and 7.24.6 |
| 2026-11-28 to 2026-12-12 | 7.25.2 (RouterA, stable) and 7.24.7 (RouterB, long-term); one-off passes on 7.26beta5 and 7.26beta7 |
| from 2026-12-13 | 7.25.3 (RouterA, stable, local build) and 7.24.8 (RouterB, long-term), on the Ubuntu workstation |

| File | Topics |
|---|---|
| [console-and-where.md](console-and-where.md) | What a write prints, `find`/`where` matching and its version differences, ids and positions, `get`, unsetting, atomic `set` |
| [quoting-and-escaping.md](quoting-and-escaping.md) | Strings inside commands: quotes, backslashes, `$`, non-ASCII, line breaks, secrets in logs |
| [wireless-and-capsman.md](wireless-and-capsman.md) | `/interface wifi` versus legacy wireless, RouterOS 7 Wi-Fi facts, CAPsMAN |
| [bridge-and-stp.md](bridge-and-stp.md) | Bridge settings, bridge ports, STP/RSTP/MSTP, DHCP snooping trust, the VLAN table |
| [services-and-diagnostics.md](services-and-diagnostics.md) | Firewall, NAT, DNS, routes, IPsec, netwatch, logs, backups, safe mode, SSH, torch and the profiler |
| [ppp-certificates-ntp-and-updates.md](ppp-certificates-ntp-and-updates.md) | PPP and VPN, certificates and ACME, NTP and the clock, package updates, connection tracking, interface traffic, and the 0.34.0 health-check findings |

## How to verify a fact yourself

1. Use a CHR of the release you target (long-term and stable at least). Hardware-only features
   (radios, PoE) cannot be verified on a CHR.
2. Run the exact command over SSH. Check both what it prints and what the router holds afterwards
   (`print count-only where ...`, `:put [get ...]`).
3. Where a fact has a version, say so in code comments and tests.
