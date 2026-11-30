---
id: 03-routeros/wireless-and-capsman
title: Wireless and CAPsMAN
summary: The two Wi-Fi driver families, RouterOS 7 /interface wifi facts, CAPsMAN behaviour, and what a CHR lab can and cannot test.
tags: [routeros, wireless, capsman, code-review]
as_of: 2026-11-30
sources: ["#124", "#129", "#227", "#229", "#255", "#256", "#259", "#260", "#265"]
---

# Wireless and CAPsMAN

## Two driver families

| Hardware | Menu | Notes |
|---|---|---|
| Wi-Fi 6/7 and current devices | `/interface wifi` | Packages `wifi-qcom`, `wifi-qcom-be`, `wifi-mediatek`, `wifi-qcom-ac`. Before 7.13 the menu was `/interface wifiwave2`. |
| 802.11a/b/g/n and older Wi-Fi 5 | `/interface wireless` | Legacy `wireless` package, legacy CAPsMAN under `/caps-man`. |

Never send one family's syntax to the other. The project's new Wi-Fi work targets `/interface wifi`
(7.13 and later); `wifiwave2` and the legacy `/caps-man` are out of scope for the CAPsMAN tools (#265).

## RouterOS 7 `/interface wifi` facts (verified on 7.24.7 and 7.25.2 unless noted)

- The SSID is `configuration.ssid`; `ssid=` is refused with "bad parameter ssid" (#129, #255).
- Creating a virtual interface also needs `master-interface` (or `radio-mac` or `mld-name`).
- Security profiles exist (`/interface wifi security`) and so does the access list
  (`/interface wifi access-list`). Tools that said "not used in RouterOS v7" or "use firewall rules" gave
  wrong advice and were replaced by real tools (#259).
- `set_wireless_passphrase` sets `security.passphrase` (#124). `print` never shows passphrases.
- `configuration.manager=capsman` or `capsman-or-local` on a radio is what lets a CAP's radios take their
  settings from the controller.

## CAPsMAN (`/interface wifi capsman`, `configuration`, `provisioning`, `cap`) (#265)

- `/interface wifi capsman set certificate=none` is invalid; use `auto` or a certificate name.
  `ca-certificate=auto` generates `WiFi-CAPsMAN-CA-*` certificates, sometimes with a status line
  ";;; failed to create CA certificate: name must be unique".
- `/interface wifi cap set lock-to-caps-man=yes` needs a certificate (`certificate=request` works).
  `caps-man-addresses` accepts DNS names.
- Configuration names must be unique ("must use unique name").
- Removing a configuration that a provisioning rule names succeeds **silently** and leaves the rule
  pointing at a dangling id (`master-configuration=*5`). Check for users before removing.
- `address-ranges` on a provisioning rule takes ranges only (`start-end`, IPv6 too), not single
  addresses or prefixes.
- `country` is case-sensitive (`Netherlands`, `"United States"`; `etsi` is invalid).
- List matching, lower-case MACs and `disabled=no` behave differently in `where`; see
  [console-and-where.md](console-and-where.md).

## Detecting which menu a router has

- A CHR answers on `/interface wifi` **and** on `/interface wifiwave2` with empty menus (7.24, 7.25).
  Detection must look for real entries, not just for the absence of an error (#227, #256).
- A CHR has no radios and runs no CAP, so registration of a real access point
  (`/interface wifi capsman remote-cap`) cannot be seen in the lab. The manager-side menus exist and are
  testable. Legacy `/interface wireless` and `/caps-man` do not exist on a CHR.

## Parsing wireless output

- `list_wireless_interfaces` annotates each radio with its active channel (#229). The first version took
  the channel from the record **above** when two radios were on auto (the dual-band default), so one
  radio got both channels and the other none. Parse per record, never across records, and do not show an
  error reply (`expected end of command`) as data.
- Without hardware it is unverified whether `print proplist=name` prints `name="..."` on every device;
  the code fails safe if it prints a table.
