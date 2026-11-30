---
id: 04-lab-and-health-check/lab
title: The RouterOS lab
summary: The two RouterOS containers used for live tests, how to keep them on current releases, and the failure modes met so far.
tags: [lab, routeros, testing, operations]
as_of: 2026-11-30
sources: ["routeros-docker/", AGENTS.md, "#143", "#175", "#198", "#202", "#256"]
---

# The RouterOS lab

## What it is

Two RouterOS CHR (Cloud Hosted Router) virtual machines in Docker containers, from
`routeros-docker/docker-compose.yml` in the repository (image `evilfreelancer/docker-routeros`).
SSH is published on host ports **2222 (RouterA)** and **2223 (RouterB)**. A fresh repository lab uses
`admin` with an empty password (`AGENTS.md`); the maintainer's lab uses its own credentials, kept in an
inventory file outside the repository. Never copy that file or its contents anywhere.

On the maintainer's workstation the routers follow two RouterOS channels:

| Router | Channel | Version on 2026-11-30 | Image |
|---|---|---|---|
| RouterA | stable | 7.25.2 | built locally: `docker build --build-arg ROUTEROS_VERSION=7.25.2 -t local/docker-routeros:7.25.2 https://github.com/EvilFreelancer/docker-routeros.git#master` |
| RouterB | long-term | 7.24.7 | Docker Hub `evilfreelancer/docker-routeros:latest` |

A CHR has no radios and no PoE, so those features are only tested for clean "not supported" answers.

## Keeping it current

- `docker compose up -d` never pulls a newer `latest`, and the named volumes keep the disk of the image
  that first filled them. A newer image on an old volume fails at once (`Could not open
  '/routeros/chr-<version>.vdi'`). Upgrading means `pull`, `down -v`, `up -d`, then restoring the
  router identities and any demo state.
- Docker Hub's `latest` follows MikroTik's **long-term** channel; stable releases get no tag, so stable
  is built locally (command above). Old Hub images (7.14.3, 6.49.23) need KVM; rebuild them with the
  current Dockerfile instead.
- MikroTik publishes the newest version per channel at
  `https://upgrade.mikrotik.com/routeros/NEWESTa7.<channel>` (long-term, stable, testing, development).
  The `NEWEST7.*` files are frozen at 7.12.1. PR #198 (open) adds `routeros-docker/check_versions.py`
  and per-router image variables; issue #202 suggests a wiresage-owned RouterOS image.
- The integration tests start `evilfreelancer/docker-routeros:latest` through testcontainers, so they
  use whatever `latest` the machine already has.

## Failure modes met so far

- **Fresh 7.25 disk loses SSH (root-caused 2026-11-28).** With two Docker networks each router had two
  NICs: the user-mode NIC that carries SSH (fixed MAC `52:54:00:12:34:56`) and a tap NIC nobody uses.
  On a fresh disk RouterOS 7.25 names the NICs in the order it *detects* them at first boot; in 6 of 11
  fresh 7.25.2 disks the tap became `ether1`, received the DHCP client, and SSH died for good. One
  network per router fixes it (10 of 10 fresh disks, 10 restarts, 6 recreates). The repository compose
  still has two networks until #256 merges.
- **"No SSH banner" after a start** (issue #143 and earlier sessions): `docker restart routeros-a`
  usually helps; when it does not, the console shows which NIC holds the DHCP client. Lesson: an ordering
  theory needs more than four samples; look at `default-name` versus `name` on the console.
- **Both routers share one MAC** (the QEMU default), so tests cannot tell the routers apart by MAC
  (#256 changes the multi-device smoke test to tell them apart by a VLAN it creates).
- After a reboot test, NIC default names can swap in `/export`; compare ports by name.
- Boot takes about two minutes. Docker Desktop must be running.
- On a two-network lab both containers' DHCP servers answer on the shared segment.

## Using the lab safely

- Name everything you create with a throw-away prefix (the kit uses `mcpt`) and remove it afterwards.
- Never touch `ether1` on a lab router: it carries the SSH connection.
- Save the router state before a long run and diff it afterwards (the kit's `lab_state.py`).
