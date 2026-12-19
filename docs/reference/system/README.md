# System

`/system`: resource information, the scheduler and scripts, backups, exports and files, NTP and the time zone. Also `/certificate`.
Source: [`src/mcp_mikrotik/scope/system/`](../../../src/mcp_mikrotik/scope/system/).

| Module | What it covers | Reference |
|---|---|---|
| `info` | Resource usage, health, clock, RouterBOARD and package information | [System](info.md) |
| `scheduler` | Scheduler entries and scripts (read-only) | [Scheduler](scheduler.md) |
| `backup` | Backups, exports, import and file transfer | [Backup](backup.md) |
| `certificates` | Certificates, ACME, CRL and certificate settings | [Certificates](certificates.md) |
| `ntp` | NTP client and server, clock health check and time zone | [NTP & Clock](ntp.md) |
