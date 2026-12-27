# API Reference

Complete reference documentation for all MikroTik MCP tools, grouped by feature area.

The areas are the same ones as the packages under `src/mcp_mikrotik/scope/`, so the code, its unit tests
(`tests/unit/scope/<area>/`) and its reference pages (`docs/reference/<area>/`) are easy to find from one another.
An area with several modules has an overview page (its `README.md`) that lists the modules and their pages; in an
area with a single module the `README.md` is the page itself. See
[Feature areas](../../CONTRIBUTING.md#feature-areas) for how the areas are laid out and where a new module goes.

## Available Tool Categories

### [Containers](container/README.md)

- **[Containers](container/README.md)** - RouterOS container management
- **[Container lifecycle](container/container.md)** - Discovery, creation, startup, stop and removal
- **[Global settings](container/config.md)** - Registry, extraction directory, memory limit and credentials
- **[Environment lists](container/envs.md)** - Variable list management with values hidden
- **[Mount lists](container/mounts.md)** - Persistent RouterOS directory mounts

### [Devices](devices/README.md)

- **[Inventory](devices/inventory.md)** - Managing multiple MikroTik devices
- **[Safe Mode](devices/safe-mode.md)** - Safe Mode Session Management

### [DHCP](dhcp/README.md)

- **[DHCP](dhcp/README.md)** - DHCP Server Management

### [DNS](dns/README.md)

- **[DNS](dns/README.md)** - DNS Management

### [Firewall](firewall/README.md)

- **[Filter rules](firewall/filter.md)** - Firewall Filter Rules Management
- **[IPv6 filter rules](firewall/ipv6-filter.md)** - IPv6 Firewall Filter Rules Management
- **[NAT](firewall/nat.md)** - NAT Rules Management
- **[Raw rules](firewall/raw.md)** - IPv4 and IPv6 Firewall Raw Rules (pre-conntrack)
- **[Address Lists](firewall/address-list.md)** - IPv4 and IPv6 Firewall Address Lists
- **[Connection Tracking](firewall/connection.md)** - Tracked IPv4 connections and tracking settings

### [Interfaces](interfaces/README.md)

- **[Interfaces](interfaces/generic.md)** - All Interface Management (ethernet, bridge, PPPoE, SFP, LTE …)
- **[VLAN](interfaces/vlan.md)** - VLAN Interface Management
- **[VETH](interfaces/veth.md)** - Virtual Ethernet interfaces for containers
- **[Bridge](interfaces/bridge.md)** - Bridge VLAN Table and Bridge Port PVID Management
- **[WireGuard](interfaces/wireguard.md)** - WireGuard VPN Management
- **[Wireless](interfaces/wireless.md)** - Wireless/WiFi Interface Management
- **[CAPsMAN](interfaces/capsman.md)** - RouterOS 7 Wi-Fi Controller, Configuration Profiles, Provisioning and CAP Mode
- **[PoE](interfaces/poe.md)** - Power over Ethernet monitoring

### [IP](ip/README.md)

- **[IP Address](ip/address.md)** - IPv4 Address Management
- **[IPv6 Address](ip/ipv6-address.md)** - IPv6 Address Management
- **[IP Pool](ip/pool.md)** - IP Pool Management
- **[Neighbors](ip/neighbors.md)** - ARP, IPv6 Neighbors and MNDP/CDP/LLDP Neighbor Discovery
- **[IP Services](ip/services.md)** - Management Services Exposure

### [Monitoring](monitoring/README.md)

- **[Logs](monitoring/logs.md)** - Log Management
- **[Netwatch](monitoring/netwatch.md)** - Netwatch Probes and Liveness
- **[Diagnostics](monitoring/diagnostics.md)** - Ping, Traceroute, Torch, Quick Packet Capture, CPU Profile

### [Queue](queue/README.md)

- **[Queue](queue/README.md)** - Queue Types, Trees, and Simple Queues

### [Routing](routing/README.md)

- **[Routes](routing/README.md)** - Route Management

### [System](system/README.md)

- **[System](system/info.md)** - System Resource, Health, Clock, Packages
- **[Scheduler](system/scheduler.md)** - Scheduled Tasks and Scripts
- **[Backup](system/backup.md)** - Backup and Export Management
- **[Certificates](system/certificates.md)** - Certificates, ACME and CRL
- **[NTP & Clock](system/ntp.md)** - NTP Client and Server, Time Zone

### [Users](users/README.md)

- **[Users](users/README.md)** - User Management

### [VPN](vpn/README.md)

- **[IPsec](vpn/ipsec.md)** - IPsec VPN Status
- **[PPP and VPN tunnels](vpn/ppp.md)** - PPP Accounts, Active Sessions, SSTP, OpenVPN and L2TP Clients and Servers
