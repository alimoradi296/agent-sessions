# Roadmap

Package version: **0.3.1** (`pyproject.toml`). Solo-maintainer scope: **reliable local archive first**, optional continuation tooling second.

Archived product-research tables and closed feature screens live in [research/roadmap-archive.md](research/roadmap-archive.md) and [research/product-direction.md](research/product-direction.md). They are decision logs, not commitments.

## Priorities

### P0 — Trust the archive

- Keep parsers aligned with Claude Code, Codex, and Cursor JSONL as vendors change.
- Hooks: pinned launchers, JSON stdout, Codex/Cursor coexistence with other hooks.
- `doctor`, `reconcile`, atomic index writes, and lock behavior under concurrent export.
- Run `python3 scripts/check_public_surface.py` before every public push.

### P1 — Recall and continuation (use if you need them)

- Search cache (`index`, FTS5) correctness and `--view evidence`.
- `family` over real `parent_id` / fork metadata — validate on your private exports only.
- `topic` / `resume` / `handoff` readiness gates; no new subcommands without a weekly personal use case.

### P2 — Explicitly not growing on main

- New product “screens”, competitor surveys, or evaluate-only CLI features.
- Paid-product positioning, cloud upload, or team analytics.
- Duplicating trace viewers, cost dashboards, or policy auditors documented in `research/screens/`.

## Backlog (small, concrete)

- Align `agent_sessions.__version__` with `pyproject.toml` on each release.
- Cursor/Codex format drift: add regression fixtures when a real export shape breaks a test.
- README and `docs/guide.md` stay in sync when CLI flags change.
- Optional: split `cli.py` into command modules when touch frequency justifies it (refactor only).

## How to reopen a “product” idea

Only from `research/`: pick a screen, reproduce one **current** incident with **your** private exports, measure whether this repo changes a decision vs `search` alone. If not, leave it closed.