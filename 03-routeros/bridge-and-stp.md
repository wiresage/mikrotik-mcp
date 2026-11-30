---
id: 03-routeros/bridge-and-stp
title: Bridge, bridge ports, STP and the VLAN table
summary: RouterOS facts behind the bridge tools (update_bridge, update_bridge_port, the VLAN table), with value ranges and version differences.
tags: [routeros, bridge, stp, vlan, code-review]
as_of: 2026-11-30
sources: ["#127", "#257", "#264"]
---

# Bridge, bridge ports, STP and the VLAN table

## Bridge settings (`/interface bridge`, tools `list_bridges`, `update_bridge`, #264)

Verified on 7.24.7 and 7.25.2:

- `forward-delay` accepts 4s to 30s, `max-message-age` 6s to 40s. Out of range, RouterOS refuses with a
  clear message (`value of forward-delay is out of range (00:00:04 .. 00:00:30)`). A bare number means seconds.
- `priority` accepts 0 to 65535 in decimal or hex and stores hex (`4096` is shown as `0x1000`). Values
  that are not multiples of 4096 are accepted as they are (no RSTP rounding). Above 65535 is refused.
- With `protocol-mode=none`, `get ... priority` returns an empty string.
- `protocol-mode=mstp` is refused unless VLAN filtering is on ("failure: mstp requires vlan-filtering");
  setting both in one `set` works.
- `where port-cost-mode=short` (unquoted) matches nothing on 7.24.7; quote the value. `where priority=<decimal>`
  matches only on 7.25.2; compare in hex. `where disabled=no` and the boolean settings
  (`vlan-filtering=yes` and so on) match on both.
- Defaults on a new bridge: `protocol-mode=rstp`, `priority=0x8000`, `fast-forward=yes`,
  `port-cost-mode=long`, VLAN filtering, IGMP and DHCP snooping off.
- `update_bridge` can cut off management access when it disables a bridge or turns on VLAN filtering on
  the bridge that carries management traffic. The project has no lockout-warning convention yet; the
  safe-mode tools exist for this.

## Bridge ports (`/interface bridge port`, `update_bridge_port`, #257)

Verified on 7.24.7 and 7.25.2:

- `trusted` is DHCP snooping trust only. Router advertisements and DHCPv6 have their own `trusted-ra`
  and `trusted-dhcpv6`; `trusted-arp` exists only on 7.25.2.
- `internal-path-cost` matters only with `protocol-mode=mstp`.
- `path-cost` is unset by default, which means automatic from link speed (a VLAN port showed
  `actual-path-cost` 20000). `set ... !path-cost` returns to automatic; `where !path-cost` matches the
  unset state; `where path-cost=20000` does **not** match an automatic cost. The tool cannot yet return a
  port to automatic (a queued follow-up).
- `edge` takes `auto`, `no`, `no-discover`, `yes`, `yes-discover`; `point-to-point` `auto`, `no`, `yes`.
- An interface belongs to one bridge at most, so the interface name identifies the bridge port.

## The VLAN table (`/interface bridge vlan`, #127)

- `vlan-ids` is a list property matched exactly: an entry holding `20,30` is found by `vlan-ids=20,30`,
  not by `20`. Tools validate `vlan_ids` (an id, a range or a comma list) before it reaches a `where`.
- Dynamic entries (D flag), created from port PVIDs, cannot be updated or removed.
- Filter values (`bridge_filter`, `interface_filter`) must be quoted. They were raw in the first version
  of #127, which let a `READ` tool run a second command; fixed before the merge.
