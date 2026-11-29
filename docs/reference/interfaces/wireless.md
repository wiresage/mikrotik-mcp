# Wireless

Wireless interface management. RouterOS 7 has replaced the old
`/interface wireless` menu with `/interface wifi`, and the tool names and
security model changed with it. The interface tools detect which of the two
menus your device has and translate automatically; run
`check_wireless_support` first to see which one applies.

> On RouterOS 7, security is set either inline with `set_wireless_passphrase`
> or as a named security profile (`/interface wifi security`) created with
> `create_wireless_security_profile` and assigned with
> `set_wireless_security_profile`. The security-profile and access-list tools
> work on RouterOS 7 only; on the legacy `/interface wireless` menu they answer
> with an error and change nothing.
>
> CAPsMAN (one controller configuring several access points), configuration
> profiles and provisioning rules have their own page: [CAPsMAN](capsman.md).

## `check_wireless_support`

Checks if the device supports wireless and reports the RouterOS version and
the wireless menu in use.

- Example:
  ```
  check_wireless_support()
  ```

## `create_wireless_interface`

Creates a wireless interface. On RouterOS 7 this is a virtual AP on an
existing radio interface: RouterOS needs to know which radio, so
`master_interface` is required there.

- Parameters:
  - `name` (required)
  - `ssid` (optional)
  - `comment` (optional)
  - `disabled` (optional, default `False`)
  - `security_profile` (optional): on RouterOS 7 a profile from
    `create_wireless_security_profile`, on legacy devices a security profile
  - On RouterOS 7 (`/interface wifi`) only: `master_interface` (required
    there), the radio the new interface runs on, e.g. `wifi1`
  - On legacy (`/interface wireless`) devices only: `radio_name` (required
    there), `mode`, `frequency`, `band`, `channel_width`. RouterOS 7 refuses
    these with an error instead of ignoring them.

- Example:
  ```
  create_wireless_interface(name="guest", ssid="Guest", master_interface="wifi1", security_profile="guest-sec")
  ```

## `list_wireless_interfaces`

Lists wireless interfaces.

On legacy wireless (`/interface wireless`), a running interface set to
`frequency=auto` is shown with the channel it is on right now, for example
`frequency=auto (active: 5180/20-Ceee/ac/P(23dBm))`. That costs one extra
command per such interface.

- Parameters:
  - `name_filter` (optional): substring match
  - `disabled_only`, `running_only` (optional, default `False`)

- Example:
  ```
  list_wireless_interfaces()
  list_wireless_interfaces(disabled_only=True)
  ```

## `get_wireless_interface`

Gets detailed information about one wireless interface.

- Parameters:
  - `name` (required): exact interface name

- Example:
  ```
  get_wireless_interface(name="wlan1")
  ```

## `update_wireless_interface`

Updates an existing wireless interface's name, SSID, enabled state or
comment, and on RouterOS 7 the configuration profile it uses and who
configures it.

- Parameters:
  - `name` (required): the interface to update
  - `new_name`, `ssid`, `disabled`, `comment` (optional)
  - On RouterOS 7 (`/interface wifi`) only: `configuration`, a profile from
    `create_wifi_configuration`, and `configuration_manager`: `local`,
    `capsman` or `capsman-or-local`. The radios of a CAP need `capsman` or
    `capsman-or-local` to take their settings from the controller, see
    [CAPsMAN](capsman.md).

- Example:
  ```
  update_wireless_interface(name="wlan1", ssid="NewNetwork")
  update_wireless_interface(name="wifi1", configuration_manager="capsman-or-local")
  ```

## `set_wireless_passphrase`

Sets the WiFi passphrase directly on a RouterOS v7 wireless interface.

- Parameters:
  - `name` (required): the interface
  - `passphrase` (required)
  - `authentication_types` (optional): comma list of `wpa-psk`, `wpa2-psk`,
    `wpa3-psk`, `owe`, `wpa-eap`, `wpa2-eap`, `wpa3-eap`, `wpa3-eap-192`;
    anything else is refused

- Example:
  ```
  set_wireless_passphrase(name="wlan1", passphrase="change-me", authentication_types="wpa2-psk")
  ```

## `enable_wireless_interface` / `disable_wireless_interface`

Enables or disables a wireless interface.

- Parameters:
  - `name` (required): exact interface name

## `remove_wireless_interface`

Removes a wireless interface.

- Parameters:
  - `name` (required): exact interface name

## `scan_wireless_networks`

Scans for nearby wireless networks using the specified interface. The
command blocks for the scan duration (seconds, default 5).

- Parameters:
  - `interface` (required)
  - `duration` (optional, default 5)

- Example:
  ```
  scan_wireless_networks(interface="wlan1", duration=10)
  ```

## `get_wireless_registration_table`

Gets the wireless registration table (connected clients).

- Parameters:
  - `interface` (optional): filter to one interface

- Example:
  ```
  get_wireless_registration_table(interface="wlan1")
  ```

## `monitor_wireless_interface`

Monitors real-time wireless status, frequency, CCQ, noise floor, and client
counts for an interface (single snapshot via `once`).

- Parameters:
  - `interface` (required): wireless interface name
  - `device` (optional): target device

- Example:
  ```
  monitor_wireless_interface(interface="wlan1")
  ```

## `monitor_wireless_frequency`

Monitors wireless frequency usage and noise floor across channels on legacy
wireless interfaces (`/interface wireless frequency-monitor`). Running
`frequency-monitor` briefly interrupts connected wireless clients on the
monitored radio during the scan.

- Parameters:
  - `interface` (required): wireless interface name
  - `duration` (optional, 1–30s, default 5)
  - `device` (optional): target device

- Example:
  ```
  monitor_wireless_frequency(interface="wlan1", duration=5)
  ```

## Security profiles (RouterOS 7)

Named security settings in `/interface wifi security`, shared by any number of
interfaces. Passphrases are never printed by these tools.

### `create_wireless_security_profile`
- Parameters:
  - `name` (required)
  - `authentication_types` (optional): list, e.g. `["wpa2-psk", "wpa3-psk"]`
  - `passphrase` (optional): 8-63 characters
  - `comment` (optional)
- Example:
  ```
  create_wireless_security_profile(name="guest-sec", authentication_types=["wpa2-psk", "wpa3-psk"], passphrase="change-me-please")
  ```

### `list_wireless_security_profiles` / `get_wireless_security_profile`
List all profiles, or show one by `name`: name, authentication types and
comment.

### `set_wireless_security_profile`
Assigns a profile to an interface.
- Parameters: `interface_name`, `security_profile` (both required)
- Example:
  ```
  set_wireless_security_profile(interface_name="wifi1", security_profile="guest-sec")
  ```

### `remove_wireless_security_profile`
Removes a profile by `name`.

## Access list (RouterOS 7)

Rules in `/interface wifi access-list` that accept or reject clients.

### `create_wireless_access_list`
- Parameters (all optional):
  - `mac_address`: e.g. `AA:BB:CC:DD:EE:FF`
  - `action`: `accept` (default) or `reject`
  - `interface`: limit the rule to one interface
  - `comment`
- A rule with neither `mac_address` nor `interface` matches every client.
- Returns the new rule's id.
- Example:
  ```
  create_wireless_access_list(mac_address="AA:BB:CC:DD:EE:FF", action="reject", comment="blocked laptop")
  ```

### `list_wireless_access_list`
Lists the rules, each with the id that `remove_wireless_access_list_entry`
takes.

### `remove_wireless_access_list_entry`
Removes a rule by `entry_id`, e.g. `*1`.
