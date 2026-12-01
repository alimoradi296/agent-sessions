# Roadmap

Package version: **0.3.2** (`pyproject.toml`). Scope: local multi-agent **export archive**, offline search, optional continuation tooling.

## Priorities

### P0 — Trust the archive

- Parser parity as Claude Code, Codex, and Cursor JSONL changes.
- Hooks (pinned launchers, JSON stdout, coexistence with other hooks).
- `doctor`, `reconcile`, locks, atomic index replacement.
- `python3 scripts/check_public_surface.py` before every push.

### P1 — Use when you need them

- Search cache (`index`, FTS5, `--view evidence`).
- `family` on real fork/spawn exports.
- `topic` / `resume` / `handoff` only when you use them weekly.

### P2 — Out of scope for this repo

- Product research notebooks, competitor surveys, evaluate-only probes.
- Cloud upload, team analytics, trace viewers, policy auditors.

## Backlog

- Keep `README.md` and `docs/guide.md` aligned with CLI changes.
- Add parser regression fixtures when a real export shape breaks.
- Optional: split `cli.py` into command modules (refactor only).