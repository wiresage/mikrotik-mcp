# VPN

IPsec status, and the PPP accounts and tunnels (SSTP, OpenVPN, L2TP) that run on `/ppp`. WireGuard is an `/interface` type and lives in
[Interfaces](../interfaces/wireguard.md).
Source: [`src/mcp_mikrotik/scope/vpn/`](../../../src/mcp_mikrotik/scope/vpn/).

| Module | What it covers | Reference |
|---|---|---|
| `ipsec` | Read-only views of IPsec security associations, peers, policies, profiles and proposals (`/ip ipsec`) | [IPsec](ipsec.md) |
| `ppp` | PPP secrets, profiles and active sessions (`/ppp`), SSTP, OpenVPN and L2TP clients and servers (`/interface <type>-client`, `<type>-server`) | [PPP and VPN tunnels](ppp.md) |
