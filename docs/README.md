# MikroTik MCP Documentation

Complete documentation for MikroTik MCP.

## Getting Started

- **[Installation](getting-started/installation.md)** - Install MikroTik MCP
- **[Connection reuse](getting-started/connection-reuse.md)** - Fewer SSH logins in the router's log
- **[Testing](getting-started/testing.md)** - Run unit and integration tests
- **[Context Length Optimization](getting-started/context-optimization.md)** - Reduce token usage for local LLMs

## Integrations

- **[Claude Code](integrations/claude-code.md)** - Configure for Claude Code
- **[Claude Desktop](integrations/claude-desktop.md)** - Configure for Claude Desktop
- **[MCP Inspector](integrations/inspector.md)** - Interactive testing tool
- **[MCPO](integrations/mcpo.md)** - REST API for ChatGPT and other platforms

## API Reference

Complete tool documentation, organized by feature area ([full index](reference/README.md)):

- **[Devices](reference/devices/README.md)** - [Inventory](reference/devices/inventory.md) · [Safe Mode](reference/devices/safe-mode.md)
- **[DHCP](reference/dhcp/README.md)** - DHCP Server Management
- **[DNS](reference/dns/README.md)** - DNS Management
- **[Firewall](reference/firewall/README.md)** - [Filter rules](reference/firewall/filter.md) · [IPv6 filter rules](reference/firewall/ipv6-filter.md) · [NAT](reference/firewall/nat.md) · [Raw rules](reference/firewall/raw.md) · [Address lists](reference/firewall/address-list.md)
- **[Interfaces](reference/interfaces/README.md)** - [Interfaces](reference/interfaces/generic.md) · [VLAN](reference/interfaces/vlan.md) · [Bridge](reference/interfaces/bridge.md) · [WireGuard](reference/interfaces/wireguard.md) · [Wireless](reference/interfaces/wireless.md) · [PoE](reference/interfaces/poe.md)
- **[IP](reference/ip/README.md)** - [IP Address](reference/ip/address.md) · [IPv6 Address](reference/ip/ipv6-address.md) · [IP Pool](reference/ip/pool.md) · [Neighbors](reference/ip/neighbors.md) · [IP Services](reference/ip/services.md)
- **[Monitoring](reference/monitoring/README.md)** - [Logs](reference/monitoring/logs.md) · [Netwatch](reference/monitoring/netwatch.md) · [Diagnostics](reference/monitoring/diagnostics.md)
- **[Queue](reference/queue/README.md)** - Queue Types, Trees, and Simple Queues
- **[Routing](reference/routing/README.md)** - Route Management
- **[System](reference/system/README.md)** - [System](reference/system/info.md) · [Scheduler](reference/system/scheduler.md) · [Backup](reference/system/backup.md)
- **[Users](reference/users/README.md)** - User Management
- **[VPN](reference/vpn/README.md)** - [IPsec](reference/vpn/ipsec.md) · [PPP and VPN tunnels](reference/vpn/ppp.md)

## Examples

- **[Usage Examples](examples/usage-examples.md)** - Complete mcp-cli usage examples

## Contributing

- **[Contributing Guide](../CONTRIBUTING.md)** - Learn how to contribute
- **[Project Structure](../CONTRIBUTING.md#project-structure)** - How the code, tests and reference docs are organized by feature area
- **[Agent Memory](agent-memory.md)** - The `agent-memory` branch: the maintainer agent's notes on this project, not part of the software
- **[API Coverage](api-coverage.md)** - List of implemented and planned RouterOS features
- **[Maintainer memory](https://github.com/wiresage/mikrotik-mcp/tree/agent-memory)** - The maintainer agent's notes on the `agent-memory` branch: decisions, review checklist, RouterOS behaviour verified on real routers

## Learning Resources

- **[Articles](articles/README.md)** - Tutorials and learning materials
- **[Diagrams](diagrams/README.md)** - Architecture and design diagrams (draw.io)
