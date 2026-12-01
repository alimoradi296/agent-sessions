# Changelog

All notable releases of **agent-sessions** (formerly claude-session-exporter).

## [0.5.0] - 2026-12-01

### Added

- **`brief`** — sessions active in the last N hours (default 24), Cursor/Codex only, with suggested `search` queries.
- **`resume --here`** — last N sessions for the current project (`cwd` / slug match), optional `--paste` block for new chats.

### Changed

- README daily workflow and supported surface list.

## [0.4.5] - 2026-12-01

### Fixed

- Claude record coverage: `last-prompt`, `permission-mode`, and thinking/image/document message blocks no longer count as unsupported.
- Claude `install` uses the same Python launcher pattern as Cursor/Codex and refreshes managed Stop hooks on reinstall.

### Changed

- [docs/hooks.md](docs/hooks.md) Claude install and migration notes.

## [0.4.4] - 2026-12-01

### Fixed

- Cursor reconcile: same session ID under multiple project slugs picks the newest JSONL instead of failing.
- Doctor `--skip-sources` skips per-transcript header reads (faster on large archives).

### Changed

- `stats` documents Codex cumulative token snapshots and prints summed `cache_read` when present.
- [roadmap.md](roadmap.md) frozen scope list for generation v4.

## [0.4.3] - 2026-12-01

### Changed

- [hooks.md](docs/hooks.md) documents `pip install --user -e` + reinstall flow.
- [MAINTAINER.md](MAINTAINER.md) personal hook checklist and semver rule.

### Removed

- GitHub release and tag **`v4.0.0`** (wrong semver; use **0.4.x**).

## [0.4.2] - 2026-12-01

### Changed

- Cursor/Codex hook launchers no longer embed a git checkout path; require importable `agent_sessions`.
- Claude `install` writes `python -m agent_sessions hook --agent claude` with explicit export directory.
- `doctor --skip-sources` for fast index/hook checks on large archives.
- [docs/hooks.md](docs/hooks.md) install and migration notes.

### Versioning

- **Generation v4** stays on semver **0.4.x**. Git tags `4.0.0` / `4.0.1` were a mistake; do not use. See [docs/VERSIONING.md](docs/VERSIONING.md).

## [4.0.1] - 2026-12-01 (withdrawn tag)

Superseded by **0.4.2**. Same hook/doctor changes; wrong semver major.

## [4.0.0] - 2026-12-01 (withdrawn tag)

Superseded by **0.4.0** / **0.4.2**. “Generation v4” is **0.4.x**, not semver 4.0.

## [0.4.0] - 2026-12-01

### Generation v4

- Drop large README hero image; document v4 scope in [docs/V4.md](docs/V4.md).
- Stable **archive core** contract (see README stability line).

## [0.3.5] - 2026-12-01

### Changed

- Extract argparse tree construction to `agent_sessions.cli_build.build_parser`.

## [0.3.4] - 2026-12-01

### Changed

- Extract argparse helpers to `agent_sessions.cli_args`.

## [0.3.3] - 2026-12-01

### Added

- `agent_sessions._version` as the single version source (`pyproject` dynamic version).
- GitHub Actions CI (Python 3.10/3.12): public-surface check + unittest.
- `scripts/release_check.sh` and [docs/EXPERIMENTAL.md](docs/EXPERIMENTAL.md).

## [0.3.2] - 2026-12-01

### Removed

- Entire `research/` tree (product screens and evaluation write-ups).
- Research-only `examples/evaluate_*`, `probe_*`, patches, and Node probe assets.
- 19 unittest modules that only exercised those probes.

Kept: core package, operator `docs/`, three synthetic demos (`demo.py`, `family_digest_demo.py`, `continuity_demo.py`), and regression tests for export, search, hooks, family, handoff, restore, and related CLI paths.

## [0.3.1] - 2026-12-01

### Fixed / clarified (generation v3)

- Slim README focused on solo-dev archive workflow; full CLI reference in [docs/guide.md](docs/guide.md).
- Moved product research and evaluation write-ups to [research/](research/); operator docs stay in [docs/](docs/README.md).
- Replaced megatable [roadmap.md](roadmap.md) with maintainable priorities; archive at [research/roadmap-archive.md](research/roadmap-archive.md).
- Added [MAINTAINER.md](MAINTAINER.md) (private data, release checklist).
- Aligned `agent_sessions.__version__` with `pyproject.toml`.
- `agent-sessions --version` reports the installed package version.
- Stricter `scripts/check_public_surface.py` (home export paths and credential-shaped literals).

No intentional CLI behavior changes beyond `--version`.

## [0.3.0] - 2026-10

- Public README/privacy contract and family continuation workflow (`family` bundles, profiles, audits).
- Cited handoffs, topic workspace, claims extraction, restore, doctor, reconcile, multi-agent hooks.

## [0.2.x]

- Knowledge layer: distill, link, Obsidian, reports, context packs, structured handoffs.

## [0.1 / v3 rewrite] - 2026-08

- Universal Python package: Claude, Codex, and Cursor parsers; shared renderers; pip-installable CLI.

## Earlier

- **v2 / v1:** shell-based Claude-only exporters (retained in Git history).

[0.5.0]: https://github.com/alimoradi296/agent-sessions/compare/v0.4.5...v0.5.0
[0.4.5]: https://github.com/alimoradi296/agent-sessions/compare/v0.4.4...v0.4.5
[0.4.4]: https://github.com/alimoradi296/agent-sessions/compare/v0.4.3...v0.4.4
[0.4.3]: https://github.com/alimoradi296/agent-sessions/compare/v0.4.2...v0.4.3
[0.4.2]: https://github.com/alimoradi296/agent-sessions/compare/v0.4.0...v0.4.2
[0.4.0]: https://github.com/alimoradi296/agent-sessions/compare/v0.3.5...v0.4.0
[0.3.5]: https://github.com/alimoradi296/agent-sessions/compare/v0.3.4...v0.3.5
[0.3.4]: https://github.com/alimoradi296/agent-sessions/compare/v0.3.3...v0.3.4
[0.3.3]: https://github.com/alimoradi296/agent-sessions/compare/v0.3.2...v0.3.3
[0.3.2]: https://github.com/alimoradi296/agent-sessions/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/alimoradi296/agent-sessions/compare/v0.3.0...v0.3.1