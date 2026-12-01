# Roadmap (generation v4)

Package version: **0.5.0** (`agent_sessions._version`). Semver stays on **0.4.x** for generation v4. See [docs/VERSIONING.md](docs/VERSIONING.md).

## In scope

- **Parsers** — Claude Code, Codex, Cursor JSONL → canonical `Session`
- **Export** — `export`, `bulk`, hooks, atomic indexes (`{id}.md`, `SESSION_INDEX.md`, `sessions.json`)
- **Reconcile** — backfill and refresh from native sources; Codex multi-file merge; Cursor duplicate-ID resolution
- **Doctor** — read-only archive and hook diagnostics; `--skip-sources` for large archives
- **Search** — index cache, FTS, evidence view
- **Recall** — `brief`, `resume --here` for Cursor/Codex habit loops
- **Safety** — `scripts/check_public_surface.py` before push; no private paths in git

## Optional (use when needed)

- `family`, `topic`, `resume`, `handoff`, distillation, Obsidian, weekly reports
- CLI modularization refactors (behavior unchanged)

## Out of scope (do not grow the repo)

- Product research notebooks, evaluation probes, benchmark harnesses in-tree
- Cloud upload, team analytics, trace UIs, policy auditors
- New experimental CLI commands without a stated archive use case

## Next maintainers

- Parser regression fixtures when a real export shape breaks
- Keep `README.md` and `docs/guide.md` aligned with CLI changes