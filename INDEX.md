---
id: INDEX
title: Index of every memory file
summary: Every file of this branch with its summary and tags, generated from the front matter.
tags: [index, guide]
as_of: 2026-12-20
sources: [this branch]
---

# Index

Generated from each file's front matter. Start with [README.md](README.md).

## (root)

| File | Summary | Tags |
|---|---|---|
| [Agent memory of wiresage/mikrotik-mcp (start here)](README.md) | What this branch is, how it is organised, how to search it and how far to trust it. | guide, onboarding, index |

## 00-onboarding

| File | Summary | Tags |
|---|---|---|
| [Onboarding paths](00-onboarding/README.md) | Which files to read, in which order, for the job you came to do. | onboarding, guide |
| [Glossary](00-onboarding/glossary.md) | Terms used across this memory, the repository and the health-check kit. | onboarding, glossary |
| [The project at a glance](00-onboarding/project-at-a-glance.md) | What mikrotik-mcp is, how it ships, its feature set and the numbers as of v0.40.0. | onboarding, overview |
| [Roles and working agreements](00-onboarding/roles-and-working-agreements.md) | Who decides what, and the working rules the owner has set for agents in this repository. | onboarding, process, roles, github, code-review |

## 01-history

| File | Summary | Tags |
|---|---|---|
| [Decision log](01-history/decisions.md) | The design and process decisions behind the current code, with dates, reasons and the PRs that carry them. | history, decisions, architecture, process |
| [Release milestones](01-history/releases.md) | Which release shipped which milestone, and the release incidents worth remembering. | history, release |
| [Timeline](01-history/timeline.md) | How the project got here, month by month, with the pull requests behind each step (2025-05 to 2026-12-20). | history, timeline |

## 02-codebase

| File | Summary | Tags |
|---|---|---|
| [Architecture](02-codebase/architecture.md) | How a tool call travels from the MCP client to a router and back, and what each module of src/mcp_mikrotik does. | codebase, architecture, onboarding, code-review |
| [Documentation and the API coverage manifest](02-codebase/docs-and-manifest.md) | Where the docs live, the manifest rules, the numbers that drift by hand, the website repository, and README conventions. | codebase, docs, manifest, code-review |
| [Release pipeline](02-codebase/release-pipeline.md) | What a merge to master does, how the version is computed, how PRs are merged, and how to check a release afterwards. | codebase, release, ci, operations |
| [Testing and CI](02-codebase/testing-and-ci.md) | The test suites and the guard tests that enforce the design, what CI runs on a PR, and how to test a PR properly (test-merge, Python matrix, lab). | codebase, testing, ci, code-review |
| [The tool contract](02-codebase/tool-contract.md) | Everything a tool must do to be accepted, with the reasons and the incidents behind each rule; the companion to AGENTS.md "Writing tools". | codebase, tools, code-review, routeros |

## 03-routeros

| File | Summary | Tags |
|---|---|---|
| [RouterOS knowledge (index)](03-routeros/README.md) | Index of RouterOS behaviours that the code depends on, verified on real routers, with the versions they were seen on. | routeros, index, code-review |
| [Bridge, bridge ports, STP and the VLAN table](03-routeros/bridge-and-stp.md) | RouterOS facts behind the bridge tools (update_bridge, update_bridge_port, the VLAN table), with value ranges and version differences. | routeros, bridge, stp, vlan, code-review |
| [Console behaviour, find and where](03-routeros/console-and-where.md) | What RouterOS prints for writes and refusals, how find/where match values on 7.24 versus 7.25, ids versus positions, get, unsetting and atomic set. | routeros, where, console, code-review, tools |
| [PPP and VPN, certificates, NTP, package updates and connection tracking](03-routeros/ppp-certificates-ntp-and-updates.md) | RouterOS facts behind the tools added in December 2026, verified live on 7.24.8 and 7.25.3 (CHR), with the traps each one set. | routeros, ppp, vpn, certificates, acme, ntp, package-update, conntrack, code-review, tools |
| [Quoting and escaping](03-routeros/quoting-and-escaping.md) | How text must be escaped inside RouterOS commands, what went wrong before #196, and how secrets are kept out of logs. | routeros, quoting, security, code-review, tools |
| [Services, diagnostics and the system](03-routeros/services-and-diagnostics.md) | RouterOS facts for firewall, NAT, DNS, routes, IPsec, netwatch, scheduler, logs, backups, safe mode, SSH and the time-boxed diagnostics. | routeros, firewall, dns, routing, ipsec, diagnostics, safe-mode, ssh, code-review |
| [Wireless and CAPsMAN](03-routeros/wireless-and-capsman.md) | The two Wi-Fi driver families, RouterOS 7 /interface wifi facts, CAPsMAN behaviour, and what a CHR lab can and cannot test. | routeros, wireless, capsman, code-review |

## 04-lab-and-health-check

| File | Summary | Tags |
|---|---|---|
| [The health-check kit](04-lab-and-health-check/health-check-kit.md) | The live-test scripts the maintainer uses against the lab (not in the repository), the old Windows kit and the Ubuntu kit that replaced it, what each proves, and how to point them at a PR's code. | lab, testing, health-check, code-review, operations |
| [Health-check procedure and run history](04-lab-and-health-check/health-check-runs.md) | The owner's standing "full health check" procedure and the result of every run from 0.24 to 0.34, with the PRs each one produced. | health-check, history, testing, operations |
| [The RouterOS lab](04-lab-and-health-check/lab.md) | The two RouterOS containers used for live tests, how to keep them on current releases, and the failure modes met so far. | lab, routeros, testing, operations |

## 05-code-review

| File | Summary | Tags |
|---|---|---|
| [How pull requests are reviewed here](05-code-review/README.md) | The review process used on wiresage/mikrotik-mcp, what counts as critical, and how findings and verdicts are delivered. | code-review, process |
| [Contributors and how to work with their pull requests](05-code-review/contributors.md) | Outside contributors and their areas, plus the mechanics of fork PRs (CI approval, maintainer edits, assignment, credits). | code-review, contributors, process, github |
| [Recurring defect patterns](05-code-review/defect-patterns.md) | The 23 bug classes that have recurred in this repository, with examples, how each was caught and how to spot it in review. | code-review, defects, history, routeros, security |
| [PR history with review verdicts](05-code-review/pr-history.md) | Pull requests the maintainer reviewed or wrote, with the verdict, the outcome and the lesson each one left. | code-review, history, pull-requests |
| [Review checklist](05-code-review/review-checklist.md) | The concrete checks a reviewer runs on a mikrotik-mcp pull request, each tied to a past defect. | code-review, checklist, tools, routeros, security |

## 06-ecosystem

| File | Summary | Tags |
|---|---|---|
| [Related repositories, listings and automation](06-ecosystem/related-repositories.md) | The sibling projects in the wiresage organisation, where the server is listed, and the bots and workflows around the repository. | ecosystem, ci, operations |

## 07-security

| File | Summary | Tags |
|---|---|---|
| [Security process and public lessons](07-security/security-process.md) | How vulnerability reports are handled, what must never be said in public, and the security hardening that is already public and merged. | security, process, code-review |

## 08-open-threads

| File | Summary | Tags |
|---|---|---|
| [Open threads](08-open-threads/open-threads.md) | No known bug on master, open pull requests with their next step, open issues, and the follow-ups the maintainer has queued, as of 2026-12-20. | open-threads, planning, code-review |
