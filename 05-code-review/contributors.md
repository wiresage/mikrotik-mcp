---
id: 05-code-review/contributors
title: Contributors and how to work with their pull requests
summary: Outside contributors and their areas, plus the mechanics of fork PRs (CI approval, maintainer edits, assignment, credits).
tags: [code-review, contributors, process, github]
as_of: 2026-11-30
sources: [README "Contributors" section, "gh pr list --state all", "#214", "#257"]
---

# Contributors and how to work with their pull requests

## Who has contributed

GitHub logins are public; they are written in backticks here so nothing notifies anyone.

| Contributor | Merged work | Open on 2026-11-30 |
|---|---|---|
| `mkranjcic` | DNS detail listing (#220), IP address ids (#219), wireless detection (#227), wireless monitors (#229), STP on bridge ports (#257), bridge settings (#264) | #206 to #212 (traffic monitors, connection tracking, scheduler, PPP, certificates, neighbours, NTP), #218 (`jump_target`), #221 (`reject_with`), #263 (package updates) |
| `pdostal` | Read-only mode (#145), client IP allowlist (#160), sensitive hiding (#159), write selectors (#164), DHCP lease and neighbour tools (#163) | |
| `inistor` | IPv6 firewall filter (#139), address lists (#149); reviewed #127 on a switch replica and #224 | |
| `lilianmoraru` | SSH agent auth (#187), IPsec key redaction (#190), API coverage manifest (#192) | |
| `lucasholman` | Read-only scopes (#168), netwatch live state (#186) | #240 (argument hardening) |
| `Kn-ut99` | Firewall raw tools (#188), diagnostics (#191) | |
| `DmitryBondarenko` | Safe-mode commit fix (#249) | #247 (`device_name`, louder failures) |
| `WatchDogsDev` | Docs sync (#239) | #244 (dynamic device management by default) |
| `tdabasinskas` | Explicit annotation hints (#225) | |
| `vanelin` | uv migration (#47) | |
| `siderakis` | `@claude` explainer videos (#197) | |
| `paoValle` | Flags legend not read as a created queue (#182) | |
| `hassankhurram` | Real SFTP transfer (#95) | |
| `goto1134`, `oronfman`, `nieomylnieja`, `vavan11`, `shahabbahojb`, `lwsinclair` | Multi-transport (#34), queues (#51), SSH keys (#13), Docker support (#18), RouterOS on macOS (#16), MseeP badge (#11) | |

## Mechanics of fork pull requests

- **CI approval.** A first-time contributor's workflow run sits in `action_required` until a maintainer
  approves it. Tell the owner; do not approve it yourself unless he says so.
- **Maintainer edits.** Most contributors allow edits by maintainers, so the maintainer *can* push to
  their branch. It does so only when the owner asks for that PR, and only after re-checking that the
  author is not pushing at the same time (#257). Prefer `--force-with-lease` and keep the author's
  commits.
- **Assignment.** `CONTRIBUTING.md` asks for each PR to be assigned to its contributor (#214), but
  outside contributors who are not collaborators cannot be assigned; GitHub ignores the request
  silently. Leave it unassigned and say so in the body.
- **Credits.** After a contributor's first merged PR, a small `docs(readme)` PR adds them to the README
  "Contributors" section, in the same format as the existing entries.
- **Stacked series.** `mkranjcic`'s #206 to #212 were opened before #224 split `scope/` into areas.
  They add flat modules (for example `firewall_connection`, `ppp`, `certificates`, `ntp`) that belong in
  areas now (`firewall/connection.py`, `vpn/ppp.py`, `system/certificates.py`, `system/ntp.py`) and will
  conflict on the manifest. They need a rebase onto the area layout before review.
- **The bot.** In #192 the bot told the author they could tag `jeff-claude-bot` and reply in its threads.
  The bot answers through the maintainer's sessions, not around the clock.
