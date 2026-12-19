# PPP and VPN tunnels

Tools for PPP accounts (`/ppp secret`), the sessions that are connected (`/ppp active`), PPP profiles, and the SSTP, OpenVPN and L2TP
tunnels that run on them: outgoing client interfaces (`/interface <type>-client`) and the servers (`/interface <type>-server server`).

What to know before using them:

- **Passwords are never shown.** RouterOS does not print them and the tools do not repeat them; with `--sensitive-hiding` the `password`
  argument is also kept out of the answers. A password you set is checked on the router after the write.
- **Every write is read back.** The answer says "created", "updated" or "removed" only after the router shows the new state; a refusal is
  reported with RouterOS's own words, and a name that does not exist is reported as not found, not as a success.
- **Names are free text.** `user@example.com` and names with spaces are valid RouterOS names, so they are quoted, not filtered.
- **A secret is unique by name and service**: `alice` for `sstp` and `alice` for `any` are two accounts. `update_ppp_secret` and
  `remove_ppp_secret` act on one account; when the name is shared and no service is given they change nothing and list the services.
- **A client is created enabled.** RouterOS itself creates a new client interface disabled, so `create_vpn_client` always sends `disabled`
  and `disabled=False` (the default) really means enabled, and dialling.
- **Enabling a server opens its port** (TCP 443 for SSTP, TCP 1194 for OpenVPN, UDP 1701 for L2TP by default).

## Active sessions (`/ppp active`)

### `list_ppp_active`
Lists the connected PPP and VPN sessions: user, service, caller id, assigned address, uptime and encoding.

- Parameters:
  - `service` (optional): `any`, `sstp`, `ovpn`, `l2tp`, `pptp` or `pppoe`; `any` (or none) lists every service
  - `name` (optional): matches the user name (a RouterOS regular expression, so `med` finds `medulin`)
  - `device` (optional): target device

### `get_ppp_active`
Details of the sessions of one user: session id, uptime, encoding and the byte limits.

- Parameters: `name`, `device` (optional)

### `disconnect_ppp_session`
Ends every session of a user and checks that those sessions are gone. A client that is set to reconnect dials in again by itself, as a
new session with a new id, so this does not keep a user out. To do that, disable the secret first (`update_ppp_secret(..., disabled=True)`;
a disabled secret does not end a session that is already up) and then disconnect.

- Parameters: `name`, `device` (optional)

## Accounts (`/ppp secret`)

### `list_ppp_secrets` and `get_ppp_secret`
Name, service, profile, addresses, comment, disabled state and last logout. No password.

```
list_ppp_secrets()
list_ppp_secrets(service="sstp")
get_ppp_secret(name="alice")        # every account with that name, one per service
```

### `create_ppp_secret`
- Parameters:
  - `name`, `password`
  - `service` (optional): `any` (default), `sstp`, `ovpn`, `l2tp`, `pptp` or `pppoe`
  - `profile` (optional): a PPP profile, see `list_ppp_profiles`
  - `local_address`, `remote_address` (optional): one IP address each; RouterOS refuses subnets and pool names here
  - `comment` (optional), `disabled` (optional, default `False`), `device` (optional)

A second account with the same name and service is refused by RouterOS.

### `update_ppp_secret`
Changes the fields that are given and checks each of them on the router.

- Parameters:
  - `name`
  - `current_service` (optional): which account to change when several share the name
  - `password`, `service` (the new one), `profile`, `local_address`, `remote_address`, `comment`, `disabled` (all optional)
  - `device` (optional)
- `local_address=""` and `remote_address=""` remove the address; `comment=""` removes the comment.

```
update_ppp_secret(name="alice", current_service="sstp", password="a new password", disabled=False)
```

### `remove_ppp_secret`
- Parameters: `name`, `service` (optional, needed when the name is shared), `device` (optional)

### `list_ppp_profiles`
Encryption, DNS, rate limit and bridge settings of the PPP profiles. Read-only.

## Client tunnels (`/interface sstp-client`, `ovpn-client`, `l2tp-client`)

`vpn_type` is `sstp` (default), `ovpn` or `l2tp` in all of these. Certificates, ciphers and authentication methods are not exposed.

### `list_vpn_clients`
- Parameters: `vpn_type`, `device` (optional)

### `monitor_vpn_client`
One status snapshot: `status` (`connected`, `disconnected`, `disabled`, ...), and when it is up the uptime, encoding, local and remote address.

- Parameters: `name`, `vpn_type`, `device` (optional)

### `create_vpn_client`
- Parameters:
  - `name`, `connect_to` (a host name or an IPv4 or IPv6 address), `user`, `password`
  - `vpn_type`
  - `port` (optional, 1 to 65535): SSTP and OpenVPN only. The L2TP client has no port and the tool says so instead of sending it.
  - `profile`, `comment` (optional)
  - `disabled` (optional, default `False`): `True` creates the interface without dialling
  - `device` (optional)

### `update_vpn_client`
Changes the fields that are given and checks them on the router: `connect_to`, `user`, `password`, `port`, `profile`, `comment` (`""`
removes it), `disabled`.

```
update_vpn_client(name="to-hq", connect_to="vpn2.example.com", disabled=False)
```

### `remove_vpn_client`
- Parameters: `name`, `vpn_type`, `device` (optional)

## Servers (`/interface sstp-server server`, `ovpn-server server`, `l2tp-server server`)

SSTP and L2TP have one settings block each. OpenVPN has a list of named servers on RouterOS 7, none by default; the tools read and change
a named server but do not add or remove one.

### `get_vpn_server_settings`
- Parameters: `vpn_type`, `name` (optional, OpenVPN only), `device` (optional)

### `update_vpn_server_settings`
Changes the fields that are given and reads each of them back with `get`.

- Parameters:
  - `vpn_type`
  - `name`: the OpenVPN server to change; required for `ovpn`, refused for the others
  - `enabled` (optional): enables or disables the server and its listening port
  - `port` (optional, 1 to 65535): not for L2TP (it listens on UDP 1701)
  - `default_profile` (optional): the PPP profile for users that do not have their own
  - `certificate` (optional): the name of a certificate on the router, or `none`; not for L2TP
  - `device` (optional)

```
update_vpn_server_settings(vpn_type="sstp", enabled=True, certificate="sstp-server", default_profile="default-encryption")
update_vpn_server_settings(vpn_type="ovpn", name="ovpn1", enabled=True, port=1195)
```
