# agent-sessions

<p align="center">
  <strong>Local transcript archive for Claude Code, Codex, and Cursor (generation v4).</strong><br/>
  Stdlib-only Python. Export to private Markdown + <code>sessions.json</code>, search offline, optional family/handoff workflows.
</p>

<p align="center">
  <img src="docs/assets/workflow.svg" alt="Export, search, optional family handoff" width="560" />
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0b3d2e" alt="MIT license" /></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.10%2B-1f6f5a" alt="Python 3.10+" /></a>
  <a href="docs/privacy.md"><img src="https://img.shields.io/badge/privacy-local--first-c4b59a" alt="Local-first privacy" /></a>
</p>

Formerly `claude-session-exporter`. Package version **0.5.0** — generation v4 archive + **0.5.x recall** (`agent_sessions._version`).

**Stability:** `export`, `bulk`, `install`, `hook`, `search`, `index`, `stats`, `doctor`, `reconcile`, **`brief`**, and **`resume --here`** are the supported archive surface. `family`, `topic`, `handoff`, `restore`, `distill`, and related commands are optional/experimental for local workflows.

This is a **solo-developer utility**, not a hosted product. Transcripts stay on your machine. Never commit real exports.

## What you get

| Layer | Commands | Purpose |
|--------|-----------|---------|
| **Archive** | `install`, `export`, `bulk`, `reconcile`, `doctor` | Auto-export on session end; keep indexes consistent |
| **Recall** | `brief`, `resume --here`, `search`, `index`, `stats` | Daily summary and per-project context without session IDs |
| **Continuation** | `family`, `topic`, `resume`, `handoff` | Fork/spawn digests and cited handoffs (optional) |
| **Recovery** | `restore` | Rebuild captured file bodies from tool evidence (optional) |
| **Extras** | `distill`, `link`, `report`, `to-obsidian`, `context` | Local knowledge extraction; no cloud |

Full command reference: **[docs/guide.md](docs/guide.md)**.

## Daily workflow (real machine)

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -e .

# Private export directory — keep outside any git repo you push
export AS_EXPORTS="$HOME/.agent-sessions/exports"

agent-sessions install cursor    # and/or: install codex | install claude
agent-sessions doctor -d "$AS_EXPORTS" --skip-sources
agent-sessions reconcile -o "$AS_EXPORTS"
agent-sessions brief -d "$AS_EXPORTS"
agent-sessions resume --here -d "$AS_EXPORTS"
agent-sessions search "your query" -d "$AS_EXPORTS"
```

Hooks default to `~/.agent-sessions/exports/`. Override with `install … --output /path/to/private-exports/`.

**Before every `git push`:**

```bash
python3 scripts/check_public_surface.py
```

See [docs/privacy.md](docs/privacy.md) for what must never land in Git.

## Try it without your history (synthetic)

```bash
python examples/demo.py
agent-sessions search "retry" -d demo-output
python examples/family_digest_demo.py --output-dir /tmp/as-family-demo
agent-sessions family synthetic-family-child -d /tmp/as-family-demo/exports
```

## Supported agents

| Agent | Source | Hook | Tokens in export |
|--------|--------|------|------------------|
| Claude Code | `~/.claude/projects/<slug>/*.jsonl` | Stop | Yes |
| Codex | `~/.codex/sessions/…/*.jsonl` | Stop | Yes |
| Cursor | `~/.cursor/projects/…/agent-transcripts/` | `hooks.json` | No (format limitation) |

## Architecture

```text
JSONL (per agent)  →  parser  →  Session  →  markdown + SESSION_INDEX + sessions.json
```

One parser file per agent (`agent_sessions/parsers/`). Renderers are shared. Adding an agent means implementing `parse_*` → `Session`.

Optional analysis (family, handoff, distill, …) lives under `agent_sessions/analysis/` and reads **exported** archives only.

## Documentation

| Doc | Topic |
|-----|--------|
| [docs/guide.md](docs/guide.md) | All CLI flags and behaviors |
| [docs/privacy.md](docs/privacy.md) | What stays local; push checklist |
| [docs/family-digest.md](docs/family-digest.md) | Fork/spawn continuation |
| [docs/workspace.md](docs/workspace.md) | Saved topics and `resume` |
| [docs/continuity.md](docs/continuity.md) | Handoff gates and audits |
| [docs/handoff.md](docs/handoff.md) | Evidence rules |
| [docs/EXPERIMENTAL.md](docs/EXPERIMENTAL.md) | Optional / heuristic commands |
| [docs/V4.md](docs/V4.md) · [docs/VERSIONING.md](docs/VERSIONING.md) | Generation v4 and semver |
| [docs/captured-file-restoration.md](docs/captured-file-restoration.md) | `restore` |
| [docs/reconciliation.md](docs/reconciliation.md) | Scheduled reconcile |
| [MAINTAINER.md](MAINTAINER.md) | Solo maintainer playbook |
| [roadmap.md](roadmap.md) | What we work on next |

## Project layout

```text
agent_sessions/   Package + CLI
  parsers/        claude, codex, cursor
  renderers/      markdown, indexes
  analysis/       Family, handoff, search cache, restore, …
docs/             Operator guides
examples/         demo.py, family_digest_demo.py, continuity_demo.py
scripts/          check_public_surface.py
tests/            unittest suite (synthetic data only)
```

## Development

```bash
python3 -m unittest discover -s tests -q
python3 scripts/check_public_surface.py
```

Do not add real `.jsonl`, exports, `SESSION_INDEX.md`, or `sessions.json` to the tree. Tests use temporary directories.