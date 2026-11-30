---
id: 02-codebase/release-pipeline
title: Release pipeline
summary: What a merge to master does, how the version is computed, how PRs are merged, and how to check a release afterwards.
tags: [codebase, release, ci, operations]
as_of: 2026-11-30
sources: [AGENTS.md, CONTRIBUTING.md, ".github/workflows/publish.yml", ".github/workflows/docker-publish.yml", "#47", "#64", "#87", "#103", "#162", "#167", "#180"]
---

# Release pipeline

## A merge to master

1. `publish.yml` and `docker-publish.yml` run on a push to `master` **only if** the push changes a
   shipped file: `src/**`, `pyproject.toml`, `uv.lock`, `Dockerfile`, `.dockerignore`,
   `docker-entrypoint.sh`, `server.json` (#162). The list is identical in both files on purpose.
2. GitVersion computes the version from the commit messages since the last tag: `feat` raises the
   minor, `fix`, `chore`, `refactor`, `perf`, `style`, `test`, `ci`, `build`, `revert` raise the patch,
   `docs` does not bump. PyPI gets four parts (`0.34.0.0`), tags and images three (`v0.34.0`, `0.34.0`).
   Never edit the version in `pyproject.toml` or `server.json`; CI writes it.
3. It publishes to PyPI (trusted publishing for the `wiresage` organisation), the MCP registry
   (`mcp-publisher`, pinned by version and SHA-256), and GHCR (multi-arch, tags `latest`, `x.y`, `x.y.z`,
   with the release version baked in, #103), then creates the tag and the GitHub release.
4. Releases are queued (#180). If several merges land within minutes, a waiting run is cancelled and the
   newest run ships everything merged so far under one version. Cancelled runs are expected.

So: a `docs:` PR never releases; a `test:` or `ci:` PR touching only tests or workflows does not
release either (paths guard); a `fix:` touching `src/` makes a patch release; a `feat:` a minor one.

## How PRs are merged

- `master` usually gets one linear commit per PR (rebase-merge of single-commit PRs). A contributor PR
  with many commits that conflict when replayed is collapsed into one commit (#47).
- Master protection (2026-11-30): a PR is required with 0 approvals; every review conversation must be
  resolved; no required status checks; "require code owner reviews" is on but there is no CODEOWNERS
  file; administrators are not enforced; force pushes are blocked.
- Only the owner merges. A merge is a release decision.

## Checking a release afterwards

This is what the health checks verify (see
[../04-lab-and-health-check/health-check-runs.md](../04-lab-and-health-check/health-check-runs.md)):

- Both release runs finished green (the last one, if several were queued).
- PyPI has the new version; the wheel and sdist hashes match what PyPI lists; the wheel's files are
  byte-identical to the tag's source (compare git blobs).
- The MCP registry entry `io.github.wiresage/mikrotik-mcp` is active and `isLatest` at the new version.
- The GHCR image's revision label is the release commit and `python` inside reports the same version.
- `uvx mcp-server-mikrotik@latest` resolves the new version (plain `uvx` reuses its cache).

## History

Release incidents (version stuck, docs-only releases, the 2026-10-18 race, version inside the image) are
in [../01-history/releases.md](../01-history/releases.md).
