# Maintainer playbook (solo dev)

You use Claude Code, Codex, and Cursor on real projects. This repo is the **private archive + optional handoff** tooling—not something that should carry employer transcripts on GitHub.

## Private data boundaries

| Safe in Git | Never commit |
|-------------|----------------|
| Source code, tests, synthetic `examples/` | `*.jsonl` from real agents (except named synthetic samples) |
| `docs/` with synthetic IDs | `exports/`, `demo-output/`, `SESSION_INDEX.md`, `sessions.json` |
| Hero assets, workflow SVG | `.agent-sessions/`, handoff bundles, doctor/reconcile reports with paths |

Default export location: `~/.agent-sessions/exports/` (created by hooks). Keep that path **outside** repositories you push.

## Release checklist

1. `python3 -m unittest discover -s tests -q`
2. `python3 scripts/check_public_surface.py`
3. `git status` — no accidental `exports/` or jsonl
4. Bump `agent_sessions/_version.py` only (`pyproject.toml` reads it dynamically)
5. Tag **`v0.4.x` only** — never `v4.0.x` (generation v4 ≠ semver 4)
6. Push only after step 2 passes

## Personal machine (hooks)

```bash
python3 -m pip install --user -e . --break-system-packages
agent-sessions install cursor
agent-sessions install codex
agent-sessions install claude
agent-sessions doctor -d ~/.agent-sessions/exports --skip-sources
```

Backfill Claude sessions once after parser updates:

```bash
agent-sessions reconcile --agent claude
```

## What to work on

Follow [roadmap.md](roadmap.md) P0 first. Add CLI surface only when **you** used the feature twice in a week.

## Optional local git hook

```bash
cat > .git/hooks/pre-push <<'EOF'
#!/bin/sh
python3 scripts/check_public_surface.py || exit 1
EOF
chmod +x .git/hooks/pre-push
```

Hooks under `.git/` are local and are not committed.

## Employer / client code

- Do not embed client names, internal URLs, or real project slugs in tracked markdown.
- If a doc needs a path example, use `example-project` or synthetic UUIDs like the demos.
- Company-specific rules belong in your private Cursor rules, not in this public repo.