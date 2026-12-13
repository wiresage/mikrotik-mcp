# Firewall Connection Tracking

Tools for the connections RouterOS tracks (`/ip firewall connection`) and the tracking settings
(`/ip firewall connection tracking`). IPv4 only: `/ipv6 firewall connection` is not exposed.

RouterOS tracks connections when tracking is on, or `auto` and the router has firewall or NAT rules.

The connection tools share these filters. They combine with AND:

- `src_address`, `dst_address`: one IPv4 address (`"192.168.88.10"`) or a subnet (`"192.168.88.0/24"`). An address
  matches only that address.
- `src_port`, `dst_port`: 1 to 65535.
- `protocol`: `"tcp"`, `"udp"`, `"icmp"`, `"gre"`, `"ipsec-esp"`.
- `tcp_state` (count and list only): `"established"`, `"syn-sent"`, `"syn-received"`, `"fin-wait"`, `"close-wait"`,
  `"last-ack"`, `"time-wait"`, `"close"`.

## `get_connection_tracking_count`

Counts the connections that match, without listing them.

```
get_connection_tracking_count()                                      # all connections
get_connection_tracking_count(protocol="tcp", tcp_state="established")
get_connection_tracking_count(src_address="192.168.88.0/24")         # one LAN
```

## `list_firewall_connections`

Lists matching connections, one line each: protocol, source and destination, TCP state, time left, bytes and packets
sent and received, and the reply addresses when NAT applies.

- Parameters: the filters above, and `limit` (1 to 200, default 50). The header says how many matched.

```
list_firewall_connections(src_address="192.168.88.10")
list_firewall_connections(dst_port=443, limit=20)
```

## `remove_firewall_connections`

Terminates matching connections and checks that they are gone. Needs an address or a port; `protocol` only narrows the
match. Traffic that is still flowing is tracked again as new connections, but NAT'd sessions break.

```
remove_firewall_connections(src_address="192.168.88.50")             # everything from one host
remove_firewall_connections(dst_port=5060, protocol="udp")           # stale SIP connections
```

## `get_connection_tracking_settings`

Reports whether tracking is on, the timeouts, and the table size (`total-entries`, `max-entries`).

## `update_connection_tracking_settings`

Changes the settings and reads each changed value back.

- Parameters (all optional):
  - `enabled`: `"yes"`, `"no"` or `"auto"`. **`"no"` stops NAT and connection-state firewall rules, which can cut
    access to the router.** Consider `enable_safe_mode` first.
  - `loose_tcp_tracking`: `true` or `false`
  - `tcp_established_timeout`, `tcp_syn_sent_timeout`, `tcp_close_wait_timeout`, `udp_timeout`, `udp_stream_timeout`,
    `icmp_timeout`, `generic_timeout`: RouterOS durations such as `"30s"`, `"10m"`, `"1d"`

`max-entries` is set by RouterOS from the router's memory and cannot be changed.

```
update_connection_tracking_settings(tcp_established_timeout="12h", udp_timeout="30s")
```
