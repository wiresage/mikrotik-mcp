# NTP and clock

Tools for the router's time: the NTP client and its upstream servers (`/system ntp client`), the NTP server the router
can run for its network (`/system ntp server`) and the time zone (`/system clock`). They never set the date or the time
by hand; the client does that. Every change is read back from the router before it is reported as done.

## `check_clock_sync`

A health check of the clock. It reads the NTP client and the clock and answers with one of three verdicts:

- `[SYNCED]`: the client is enabled and synchronised. Shows the date, time and zone, the peer (`synced-server`) with its
  stratum, and the offset.
- `[UNSYNCHRONIZED]`: the client is enabled but not synchronised, for example `status: waiting`.
- `[DISABLED]`: the client is off.

A router that cannot be read (unknown device, unreachable, no permission) is reported as a failure, never as one of
these verdicts.

```
check_clock_sync()
```

## `get_ntp_status` and `get_ntp_client_settings`

`get_ntp_status` prints the NTP client as the router holds it: `enabled`, `mode`, `servers`, `vrf`, `status` (`stopped`,
`waiting`, `synchronized`), `synced-server`, `synced-stratum`, `system-offset` and `freq-drift`.
`get_ntp_client_settings` adds the list of upstream servers with their polling and `iburst` settings.

```
get_ntp_status()
get_ntp_client_settings()
```

## `update_ntp_client`

Turns the client on or off and sets its mode and VRF.

- `mode`: `unicast` (the default: ask the configured servers), `broadcast`, `multicast` or `manycast`. In the other
  three modes the client does not synchronise with the server list: on RouterOS 7.24 and 7.25 its `status` went to
  `waiting` as soon as the mode changed.
- A client that is enabled with no server stays at `status: waiting`: add one with `add_ntp_server`.
- `vrf`: the routing table the client uses (`main` by default). An unknown VRF is refused by RouterOS and reported.

```
update_ntp_client(enabled=True)
update_ntp_client(enabled=True, mode="unicast", vrf="main")
```

## `add_ntp_server` and `remove_ntp_server`

`address` is a host name, an IPv4 address or an IPv6 address. Names are matched exactly as they were entered (`Pool.NTP.org`
is not `pool.ntp.org`).

- `iburst` (default on) sends a burst of packets at start, so the first synchronisation is quick.
- `min_poll` and `max_poll` are exponents of two seconds, 4 to 17 (RouterOS defaults: 6 and 10). `min_poll` must be smaller
  than `max_poll`; RouterOS refuses anything else and the refusal is reported.
- `add_ntp_server` says so when the address is already in the list, and confirms a new entry by counting it with the
  values that were sent. `remove_ntp_server` says so when there is no such entry, and confirms that it is gone.

```
add_ntp_server(address="time.cloudflare.com")
add_ntp_server(address="2606:4700:f1::1", iburst=False, min_poll=6, max_poll=10)
remove_ntp_server(address="time.cloudflare.com")
```

## `get_ntp_server_settings` and `update_ntp_server`

The router can serve time to the devices behind it. The server has no interface setting: `enabled=True` answers NTP
requests on **every interface the firewall lets through, the WAN included**. Allow UDP port 123 only from your own
networks.

- `broadcast`, `multicast` and `manycast`: turn on that mode of the server.
- `use_local_clock`: keep serving the router's own clock when no upstream server answers, at `local_clock_stratum` (1 to 15,
  default 5).

```
get_ntp_server_settings()
update_ntp_server(enabled=True)
update_ntp_server(use_local_clock=True, local_clock_stratum=8)
```

## `update_system_clock`

Sets the time zone: `time_zone_name` is a name from the tz database (`Europe/Zagreb`, `UTC`, `Etc/GMT+5`) or `manual`; a
name RouterOS does not know is refused and reported. The date and time the router shows, and the times of its scheduled
tasks, follow the zone, so change it with care. `time_zone_autodetect` lets RouterOS pick the zone itself; pass `False` as well to keep a name you set.

```
update_system_clock(time_zone_name="Europe/Zagreb", time_zone_autodetect=False)
```

`get_system_clock` ([System](info.md)) reads the date, the time and the zone.
