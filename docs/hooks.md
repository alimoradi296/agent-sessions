# Hooks setup

Automatic exports write to **`~/.agent-sessions/exports/`** (override with `-o` on install).

## Install (recommended)

Stable layout on one machine:

```bash
cd /path/to/agent-sessions
python3 -m pip install --user -e . --break-system-packages   # Arch / PEP 668
agent-sessions --version

agent-sessions install cursor -o ~/.agent-sessions/exports
agent-sessions install codex  -o ~/.agent-sessions/exports
agent-sessions install claude -o ~/.agent-sessions/exports
```

A project `.venv` also works; re-run `install` after recreating the venv.

Launchers import `agent_sessions` from the **same Python** that ran `install`. They do not depend on a git checkout path.

## After moving Python or the package

Re-run the same `install` commands. Codex may require `/hooks` review after config changes.

## Verify

```bash
agent-sessions doctor -d ~/.agent-sessions/exports --agent cursor --skip-sources
```

`--skip-sources` skips native JSONL scans and per-transcript header reads (fast on large archives). Omit it for a full source-vs-export audit.

## Claude

`install claude` writes `~/.claude/hooks/agent-sessions-export.py` and updates `~/.claude/settings.json` Stop hooks.
It replaces older `~/.claude/scripts/export-session.sh` entries managed by agent-sessions.
Re-run `install claude` after upgrading Python or changing the export directory (same as Cursor/Codex).

You can ignore Claude if you do not use it; the other agents are independent.