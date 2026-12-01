"""CLI entry point for agent-sessions.

Commands:
  export       Export a single session by ID (also used as hook target)
  bulk         Export all sessions for an agent
  search       Search across all exported sessions
  index        Refresh the local passage search cache
  stats        Show aggregate stats across all sessions
  distill      Extract structured knowledge from sessions
  link         Find related sessions / build session graph
  to-obsidian  Export distilled sessions as Obsidian notes
  report       Generate weekly/aggregate report
  context      Build a local pack of cited transcript excerpts
  handoff      Pin critical evidence, build a handoff, and audit retained sources
  init         Create a private workspace outside Git checkouts
  topic        Save queries and evidence requirements for repeated use
  resume       Rebuild a saved topic's handoff and report readiness
  reconcile    Export missing or changed sessions from local sources
  restore      Recover captured file bytes into a new private directory
  family       Build a cited lineage digest from exported parent_id links
  doctor       Inspect sources, exports, indexes, and hooks without changes
  brief        Summarize recent Cursor/Codex sessions in the archive
  install      Install the Stop hook for an agent
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import shlex
import sys
from pathlib import Path
from typing import Optional

from agent_sessions import __version__
from agent_sessions.cli_build import build_parser
from agent_sessions.cli_args import iso_date, lock_timeout, non_negative_int, positive_int
from agent_sessions.analysis.distiller import Distiller, DistilledSession
from agent_sessions.analysis.context import DEFAULT_MAX_CHARS, build_context
from agent_sessions.analysis.handoff import build_handoff
from agent_sessions.analysis.doctor import Doctor, render_doctor
from agent_sessions.analysis.recall import build_brief, build_here_resume
from agent_sessions.analysis.linker import build_graph, load_distilled_sessions, query_graph
from agent_sessions.analysis.obsidian import ObsidianExporter
from agent_sessions.analysis.report import WeeklyReport, week_start
from agent_sessions.analysis.search import search_archive, render_search
from agent_sessions.analysis.continuity import (
    compile_handoff, write_bundle, audit_bundle, pin_requirement, review_requirement,
    link_challenge, load_requirements, note_source_inspection,
)
from agent_sessions.analysis.inspection import inspection_report, render_inspection
from agent_sessions.analysis.suggestions import suggest_requirements
from agent_sessions.analysis.selection_import import prepare_selection_review, import_selection_review
from agent_sessions.analysis.captured_files import recover_captured_adds
from agent_sessions.analysis.family import (
    ALLOWED_SIGNAL_KINDS,
    DEFAULT_MAX_PIN_SUGGESTIONS,
    DEFAULT_MAX_QUOTE_CHARS,
    build_family_digest,
    evaluate_required_signals,
    materialize_pin_suggestions,
    render_family_digest,
)
from agent_sessions.topic_review import prepare_topic_review, import_topic_review, mutate_topic_requirements
from agent_sessions.skill_bundle import continuation_skill
from agent_sessions.reconcile import reconcile
from agent_sessions.history import inspect_history, latest_changes, read_revision
from agent_sessions.workspace import (
    default_workspace, initialize_workspace, load_workspace, add_topic, set_topic, get_topic, resume_topic,
    topic_history_directory,
)
from agent_sessions.models import Session
from agent_sessions.hook_setup import install_claude_hooks, install_hooks
from agent_sessions.parsers import PARSERS
from agent_sessions.parsers.codex import CodexParser
from agent_sessions.renderers.index import IndexRenderer
from agent_sessions.renderers.json_index import JsonIndexRenderer
from agent_sessions.renderers.markdown import MarkdownRenderer
from agent_sessions.storage import (
    DEFAULT_LOCK_TIMEOUT, StorageError, directory_lock, atomic_write_many,
    atomic_write_text, validate_session_id,
)


def resolve_output_dir(cwd: Optional[str]) -> Path:
    if cwd:
        p = Path(cwd)
        if (p / "docs" / "sessions").is_dir():
            return p / "docs" / "sessions"
        if (p / "docs").is_dir():
            out = p / "docs" / "sessions"
            out.mkdir(exist_ok=True)
            return out
    fallback = Path.home() / ".agent-sessions" / "exports"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def export_session(session: Session, out_dir: Path, dry_run: bool = False,
                   lock_timeout: float = DEFAULT_LOCK_TIMEOUT) -> None:
    if dry_run:
        print(f"[dry-run] Would write: {out_dir / f'{session.id}.md'}")
        print(f"  Agent:    {session.agent.value}")
        print(f"  Title:    {session.title}")
        print(f"  Branch:   {session.branch}")
        print(f"  Duration: {session.duration_human}")
        print(f"  Messages: {session.message_count}")
        if session.usage.total_tokens:
            print(f"  Tokens:   {session.usage.total_tokens:,}")
        return

    validate_session_id(session.id)
    md_path = out_dir / f"{session.id}.md"
    with directory_lock(out_dir, timeout=lock_timeout):
        # Validate both existing indexes and prepare every payload before
        # replacing any destination. JSON is the last commit marker.
        json_path = out_dir / "sessions.json"
        md_index_path = out_dir / "SESSION_INDEX.md"
        json_text = JsonIndexRenderer.render_update(session, json_path)
        index_text = IndexRenderer.render_update(session, md_index_path)
        atomic_write_many({md_path: MarkdownRenderer.render(session),
                           md_index_path: index_text, json_path: json_text})
    print(f"Exported → {md_path}")


def load_source_session(agent: str, session_id: str) -> Optional[Session]:
    parser_cls = PARSERS[agent]
    if agent == "codex":
        return CodexParser.parse_many(CodexParser.find_session_files(session_id))
    path = parser_cls.find_session_file(session_id)
    return parser_cls.parse(path) if path else None


# ── Hook entry point ────────────────────────────────────────────────────────
# Called by agent Stop hooks: reads JSON from stdin

def cmd_hook(args: argparse.Namespace) -> None:
    try:
        payload = json.load(sys.stdin)
    except (ValueError, UnicodeError) as error:
        raise StorageError("Hook input must be a JSON object.") from error
    if not isinstance(payload, dict):
        raise StorageError("Hook input must be a JSON object.")
    agent = getattr(args, "agent", None) or "claude"
    keys = ("conversation_id", "session_id", "sessionId", "id") if agent == "cursor" else ("session_id", "sessionId", "id")
    sid = next((payload.get(key) for key in keys if payload.get(key)), None)
    validate_session_id(sid)
    hint = payload.get("transcript_path")
    if hint is not None and not isinstance(hint, str):
        raise StorageError("Hook transcript_path must be a string or null.")
    if hint:
        path = Path(hint).expanduser().resolve()
    else:
        path = None
    # Transcript paths are convenience hints. When an agent supplies text or
    # no current file, discover its supported JSONL by the stable session ID.
    if path is not None and path.suffix == ".jsonl" and path.is_file():
        if agent == "cursor":
            if path.stem != sid or path.parent.name != sid or path.parent.parent.name != "agent-transcripts":
                raise StorageError("Cursor transcript_path does not match the main conversation.")
            session = PARSERS[agent].parse(path)
        elif agent == "codex":
            if CodexParser.session_id(path) != sid:
                raise StorageError("Codex transcript_path does not match the session ID.")
            root = next((p for p in path.parents if p.name == "sessions" and p.parent.name == ".codex"), None)
            if root is None:
                raise StorageError("Codex transcript_path must be under a .codex/sessions directory.")
            paths = [p for p in root.rglob("*.jsonl") if CodexParser.session_id(p) == sid]
            session = CodexParser.parse_many(paths)
        else:
            session = load_source_session(agent, sid)
    else:
        session = load_source_session(agent, sid)
    if session is None:
        raise StorageError("No supported session transcript found. Run doctor to check source discovery.")
    # Automatic hooks use a private global destination, never project docs.
    output = getattr(args, "output", None)
    out_dir = Path(output).expanduser() if output else Path.home() / ".agent-sessions/exports"
    with contextlib.redirect_stdout(io.StringIO()):
        export_session(session, out_dir, lock_timeout=getattr(args, "lock_timeout", DEFAULT_LOCK_TIMEOUT))
    # Codex Stop requires JSON; Cursor stop accepts an empty response object.
    print("{}")


# ── Export command ──────────────────────────────────────────────────────────

def cmd_export(args: argparse.Namespace) -> None:
    parser_cls = PARSERS.get(args.agent)
    if not parser_cls:
        print(f"Unknown agent: {args.agent}", file=sys.stderr)
        sys.exit(1)

    session = load_source_session(args.agent, args.session_id)
    if not session:
        print("Session not found or has no messages.", file=sys.stderr)
        sys.exit(1)

    out_dir = Path(args.output) if args.output else resolve_output_dir(args.cwd)
    export_session(session, out_dir, dry_run=args.dry_run,
                   lock_timeout=getattr(args, "lock_timeout", DEFAULT_LOCK_TIMEOUT))


# ── Bulk command ────────────────────────────────────────────────────────────

def cmd_bulk(args: argparse.Namespace) -> None:
    agents = [args.agent] if args.agent else list(PARSERS.keys())
    out_dir = Path(args.output) if args.output else resolve_output_dir(args.cwd)

    since = getattr(args, "since", None)
    until = getattr(args, "until", None)
    if since and until and since >= until:
        raise ValueError("--until must be after --since")
    coverage = []
    total = 0
    for agent_name in agents:
        parser_cls = PARSERS[agent_name]
        if agent_name == "cursor":
            paths = parser_cls.list_sessions(project_slug=args.project)
        elif agent_name == "claude":
            paths = parser_cls.list_sessions(project_slug=args.project)
        else:
            paths = parser_cls.list_sessions()

        groups: dict[str, list[Path]] = {}
        for path in paths:
            try:
                key = CodexParser.session_id(path) if agent_name == "codex" else str(path)
            except (OSError, UnicodeError) as error:
                coverage.append({"agent": agent_name, "source_path": str(path),
                                 "status": "error", "error_type": type(error).__name__})
                continue
            groups.setdefault(key, []).append(path)
        for group in groups.values():
            diagnostics = {}
            try:
                session = (CodexParser.parse_many(group, diagnostics=diagnostics) if agent_name == "codex"
                           else parser_cls.parse(group[0], diagnostics=diagnostics))
            except (OSError, UnicodeError) as error:
                coverage.extend({"agent": agent_name, "source_path": str(path),
                                 "status": "error", "error_type": type(error).__name__}
                                for path in group)
                continue
            status = "empty"
            if session:
                status = "exported"
                if ((since and session.date_str < since)
                        or (until and session.date_str >= until)):
                    status = "outside_period"
                if status == "exported":
                    export_session(session, out_dir, dry_run=args.dry_run,
                                   lock_timeout=getattr(args, "lock_timeout", DEFAULT_LOCK_TIMEOUT))
                    total += 1
            coverage.extend({
                "agent": agent_name, "source_path": str(path), "status": status,
                "session_id": session.id if session else None,
                "date": session.date_str if session else None,
                "date_source": session.date_source if session else "unknown",
                "record_counts": diagnostics.get(str(path), {}),
            } for path in group)

    if getattr(args, "coverage", False) and not args.dry_run:
        coverage_text = json.dumps({
            "version": 2, "source_files": len(coverage),
            "exported_sessions": total, "sources": coverage,
        }, indent=2) + "\n"
        with directory_lock(out_dir, timeout=getattr(args, "lock_timeout", DEFAULT_LOCK_TIMEOUT)):
            atomic_write_text(out_dir / "coverage.json", coverage_text)

    print(f"\nExported {total} sessions to {out_dir}")
    affected = sum(bool(row.get("record_counts", {}).get("malformed", 0)
                        or row.get("record_counts", {}).get("unsupported", 0)) for row in coverage)
    if affected:
        print(f"Coverage warning: {affected} source file(s) contain malformed or unsupported records. "
              "Run doctor or enable --coverage for details.", file=sys.stderr)
    errors = sum(row["status"] == "error" for row in coverage)
    if errors:
        print(f"Could not read {errors} source file(s). Check coverage.json when enabled.", file=sys.stderr)
        sys.exit(1)


# ── Search command ──────────────────────────────────────────────────────────

def cmd_search(args: argparse.Namespace) -> None:
    directory = Path(args.directory).expanduser() if args.directory else Path.home() / ".agent-sessions" / "exports"
    report = search_archive(directory, args.query, match=args.match, limit=args.limit,
                            agent=args.agent, projects=getattr(args, 'projects', None), since=args.since,
                            until=args.until, role=args.role, view=args.view)
    print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else render_search(report))


def cmd_index(args: argparse.Namespace) -> None:
    directory = Path(args.directory).expanduser() if args.directory else Path.home() / ".agent-sessions" / "exports"
    report = search_archive(directory, rebuild=args.rebuild, projects=args.projects, view=args.view)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        counts = report['index']
        print(f"Search index: {counts['sessions']} sessions / {counts['passages']} passages; "
              f"{counts['updated']} updated, {counts['unchanged']} unchanged, {counts['removed']} removed.")
        for warning in counts['warnings']:
            print(f"Warning: {warning['code']} / {warning['session_id']}")


# ── Stats command ───────────────────────────────────────────────────────────

def cmd_stats(args: argparse.Namespace) -> None:
    search_dir = Path(args.directory) if args.directory else resolve_output_dir(None)
    json_idx = search_dir / "sessions.json"

    if not json_idx.exists():
        print("No sessions.json found. Run 'bulk' first.", file=sys.stderr)
        sys.exit(1)

    data = json.loads(json_idx.read_text())
    sessions = data.get("sessions", []) if isinstance(data, dict) else data

    if not sessions:
        print("No sessions found.")
        return

    by_agent: dict[str, list] = {}
    total_tokens = 0
    total_duration = 0.0
    total_messages = 0

    for s in sessions:
        agent = s.get("agent", "unknown")
        by_agent.setdefault(agent, []).append(s)
        tokens = s.get("tokens", {})
        total_tokens += tokens.get("total", 0)
        dur = s.get("duration_seconds")
        if dur:
            total_duration += dur
        total_messages += s.get("message_count", 0)

    print(f"Total sessions: {len(sessions)}")
    print(f"Total messages: {total_messages:,}")
    print(f"Total tokens:   {total_tokens:,}")
    hours = total_duration / 3600
    print(f"Total duration: {hours:.1f}h")
    print()

    for agent, agent_sessions in sorted(by_agent.items()):
        agent_tokens = sum(s.get("tokens", {}).get("total", 0) for s in agent_sessions)
        agent_dur = sum(s.get("duration_seconds", 0) or 0 for s in agent_sessions)
        print(f"  {agent}: {len(agent_sessions)} sessions, {agent_tokens:,} tokens, {agent_dur/3600:.1f}h")
        if agent == "codex" and agent_sessions:
            cache = sum(s.get("tokens", {}).get("cache_read", 0) for s in agent_sessions)
            if cache:
                print(f"    Codex cache_read (cumulative per thread, summed): {cache:,}")

    if by_agent.get("codex"):
        print()
        print(
            "Codex: each session stores the last total_token_usage snapshot for that thread "
            "(input+output in tokens.total). stats sums exported threads; it does not add "
            "per-turn token_count events. Duration is wall time from first to last parsed event."
        )


def load_sessions_index(directory: Path) -> dict[str, dict]:
    json_idx = directory / "sessions.json"
    if not json_idx.exists():
        return {}
    try:
        data = json.loads(json_idx.read_text(encoding="utf-8"))
        sessions = data.get("sessions", []) if isinstance(data, dict) else data
        return {s["id"]: s for s in sessions if "id" in s}
    except (json.JSONDecodeError, KeyError):
        return {}


def distilled_dir_for(directory: Path) -> Path:
    d = directory / "distilled"
    d.mkdir(exist_ok=True)
    return d


def cmd_distill(args: argparse.Namespace) -> None:
    directory = Path(args.directory) if args.directory else resolve_output_dir(None)
    out_dir = distilled_dir_for(directory)
    index = load_sessions_index(directory)
    count = 0

    if args.session_id:
        targets = [args.session_id]
    else:
        targets = [p.stem for p in directory.glob("*.md") if p.name != "SESSION_INDEX.md"]

    for sid in targets:
        meta = index.get(sid, {})
        md_path = directory / f"{sid}.md"

        distilled: Optional[DistilledSession] = None

        # Try re-parsing from source for richer tool data
        agent = meta.get("agent")
        if agent and agent in PARSERS:
            session = load_source_session(agent, sid)
            if session:
                distilled = Distiller.distill(session)

        if distilled is None and md_path.exists():
            distilled = Distiller.distill_from_markdown(md_path, meta)

        if distilled is None:
            continue

        if args.significant_only and not Distiller.is_significant(distilled, args.min_duration):
            continue

        if args.dry_run:
            print(f"[dry-run] {sid} score={distilled.significance} topic={distilled.topic[:60]}")
            count += 1
            continue

        path = distilled.save(out_dir)
        print(f"Distilled → {path}")
        count += 1

    print(f"\nDistilled {count} session(s) to {out_dir}")


def cmd_link(args: argparse.Namespace) -> None:
    directory = Path(args.directory) if args.directory else resolve_output_dir(None)
    d_dir = distilled_dir_for(directory)

    if args.build or not any([args.prd, args.branch, args.file, args.session_id]):
        distilled = load_distilled_sessions(d_dir)
        if not distilled:
            print("No distilled sessions. Run 'distill --all' first.", file=sys.stderr)
            sys.exit(1)
        graph = build_graph(distilled)
        graph_path = directory / "sessions_graph.json"
        graph.save(graph_path)
        print(f"Graph built → {graph_path}")
        print(f"  {len(graph.nodes)} nodes, {len(graph.edges)} edges")
        if not any([args.prd, args.branch, args.file, args.session_id]):
            return

    distilled = load_distilled_sessions(d_dir)
    graph_path = directory / "sessions_graph.json"
    graph = build_graph(distilled)
    if graph_path.exists():
        try:
            from agent_sessions.analysis.linker import SessionGraph
            graph = SessionGraph.load(graph_path)
        except (json.JSONDecodeError, TypeError, KeyError):
            pass

    results = query_graph(
        graph, distilled,
        prd=args.prd,
        branch=args.branch,
        file_path=args.file,
        session_id=args.session_id,
    )

    if not results:
        print("No linked sessions found.")
        return

    for d in sorted(results, key=lambda x: x.get("date", ""), reverse=True):
        prds = ", ".join(d.get("prds", [])[:2]) or "-"
        print(f"  [{d.get('agent')}] {d.get('date')} score={d.get('significance')}  {d.get('topic', '')[:60]}")
        print(f"           PRDs: {prds}  branch: {d.get('branch', '?')}")
    print(f"\n{len(results)} session(s) linked.")


def cmd_to_obsidian(args: argparse.Namespace) -> None:
    directory = Path(args.directory) if args.directory else resolve_output_dir(None)
    d_dir = distilled_dir_for(directory)
    vault = Path(args.vault).expanduser()

    if not vault.is_dir():
        print(f"Vault not found: {vault}", file=sys.stderr)
        sys.exit(1)

    since = args.since or ""
    count = 0

    for path in sorted(d_dir.glob("*.distilled.json")):
        try:
            distilled = DistilledSession.load(path)
        except (json.JSONDecodeError, TypeError, KeyError):
            continue

        if since and (distilled.date or "") < since:
            continue

        if args.significant_only and distilled.significance < args.min_significance:
            continue

        session_md = directory / f"{distilled.session_id}.md"
        md_ref = str(session_md) if session_md.exists() else None

        if args.dry_run:
            note = ObsidianExporter.note_path(vault, distilled, args.folder)
            print(f"[dry-run] Would write → {note}")
            count += 1
            continue

        out = ObsidianExporter.write(vault, distilled, args.folder, md_ref)
        print(f"Obsidian → {out}")
        count += 1

    print(f"\nExported {count} note(s) to {vault / (args.folder or ObsidianExporter.DEFAULT_FOLDER)}")


def cmd_report(args: argparse.Namespace) -> None:
    directory = Path(args.directory) if args.directory else resolve_output_dir(None)

    since = args.since
    if args.week:
        since = week_start(7)
        label = f"Week of {since}"
    elif since:
        label = f"Since {since}"
    else:
        label = "All time"

    report = WeeklyReport.from_directory(directory, since=since)
    text = report.render(label)

    if args.output:
        out = Path(args.output)
        report.save(out, label)
        print(f"Report → {out}")
    else:
        print(text)


def cmd_context(args: argparse.Namespace) -> None:
    directory = Path(args.directory) if args.directory else Path.home() / ".agent-sessions" / "exports"
    try:
        builder = build_handoff if args.format == "handoff" else build_context
        text = builder(directory, args.query, args.last, args.max_chars, projects=getattr(args, 'projects', None))
    except ValueError as error:
        raise StorageError(str(error)) from error
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(out, text)
        print(f"Context pack → {out}")
    else:
        print(text, end="")


def cmd_family(args: argparse.Namespace) -> None:
    directory = Path(args.directory) if args.directory else Path.home() / ".agent-sessions" / "exports"
    profile = args.profile or "balanced"
    profile_signal_kinds = None
    profile_pin_signal_kinds = None
    profile_focus_bonus = args.focus_priority_bonus
    if profile == "questions":
        profile_signal_kinds = ["open_question", "scope_boundary"]
        profile_pin_signal_kinds = ["open_question"]
        profile_focus_bonus = max(profile_focus_bonus, 20)
    elif profile == "blockers":
        profile_signal_kinds = ["reported_blocker", "next_action", "scope_boundary"]
        profile_pin_signal_kinds = ["reported_blocker", "next_action"]
        profile_focus_bonus = max(profile_focus_bonus, 25)
    elif profile == "strict":
        profile_signal_kinds = ["scope_boundary", "reported_blocker", "open_question", "next_action"]
        profile_pin_signal_kinds = ["scope_boundary", "reported_blocker", "open_question", "next_action"]
        profile_focus_bonus = max(profile_focus_bonus, 20)
    profile_min_priority = args.min_signal_priority
    if profile == "strict":
        profile_min_priority = max(profile_min_priority, 90)
    report = build_family_digest(
        directory,
        args.session_id,
        max_quote_chars=args.max_quote_chars,
        max_signals=args.max_signals,
        max_pin_suggestions=args.max_pin_suggestions,
        signal_kinds=args.signal_kinds or profile_signal_kinds,
        pin_signal_kinds=args.pin_signal_kinds or profile_pin_signal_kinds,
        focus_priority_bonus=profile_focus_bonus,
        min_signal_priority=profile_min_priority,
    )
    report["signal_profile"] = profile
    required_check = None
    if args.require_signal_kinds:
        required_check = evaluate_required_signals(report, args.require_signal_kinds)
        report["required_signals"] = required_check
    if required_check is not None and not required_check["passed"] and (
        args.requirements_out or args.bundle_out
    ):
        text = json.dumps(report, indent=2, ensure_ascii=False) + "\n" if args.json else render_family_digest(report)
        if args.output:
            out = Path(args.output)
            out.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_text(out, text)
            print(f"Family digest → {out}")
        else:
            print(text, end="")
        missing = ", ".join(required_check["missing"])
        print(
            f"agent-sessions: required signal kind(s) missing: {missing}. "
            "Refused requirements/bundle generation.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    if args.requirements_out:
        generated = materialize_pin_suggestions(
            directory,
            report,
            Path(args.requirements_out),
            overwrite=args.overwrite_requirements,
        )
        report["generated_requirements"] = generated
    requirements_path = Path(args.requirements_out).expanduser() if args.requirements_out else None
    if args.bundle_out:
        bundle = Path(args.bundle_out).expanduser()
        if requirements_path is None:
            requirements_path = bundle.parent / f"{args.session_id}.family-requirements.json"
            generated = materialize_pin_suggestions(directory, report, requirements_path, overwrite=True)
            report["generated_requirements"] = generated
        query = args.query if args.query else f"family:{args.session_id}"
        handoff, manifest = compile_handoff(
            directory,
            query,
            requirements_path,
            last=args.last,
            max_chars=args.max_chars,
            max_total_chars=args.max_total_chars,
        )
        write_bundle(bundle, handoff, manifest)
        report["family_bundle"] = dict(
            path=str(bundle),
            query=query,
            ready=manifest["ready"],
            verification=manifest.get("verification", "not_checked"),
        )
        if args.audit_family_bundle:
            audit = audit_bundle(bundle, directory)
            report["family_bundle"]["audit"] = audit
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n" if args.json else render_family_digest(report)
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(out, text)
        print(f"Family digest → {out}")
        if args.requirements_out:
            print(f"Family requirements → {args.requirements_out}")
        if args.bundle_out:
            print(f"Family handoff bundle → {args.bundle_out}")
    else:
        print(text, end="")
        if args.requirements_out and not args.json:
            print(f"\nGenerated requirements: {args.requirements_out}")
        if args.bundle_out and not args.json:
            print(f"Family handoff bundle: {args.bundle_out}")
    if required_check is not None and not required_check["passed"] and not (
        args.requirements_out or args.bundle_out
    ):
        raise SystemExit(1)


def _workspace_directory(args):
    return Path(args.workspace).expanduser() if args.workspace else default_workspace()


def cmd_init(args: argparse.Namespace) -> None:
    root = _workspace_directory(args)
    config = initialize_workspace(root, Path(args.archive))
    print(json.dumps(config, indent=2) if args.json else f"Private workspace → {root}\nArchive → {config['archive']}")


def cmd_topic(args: argparse.Namespace) -> None:
    workspace = _workspace_directory(args)
    if args.topic_command in ('pin', 'link', 'review', 'acknowledge'):
        def operation(archive, requirements, topic):
            projects = topic.get('projects')
            if args.topic_command == 'pin':
                return pin_requirement(archive, requirements, args.id, args.session, args.section,
                                       args.quote, unit=args.unit, projects=projects)
            if args.topic_command == 'link':
                return link_challenge(archive, requirements, args.id, args.target, args.session, args.section,
                                      args.quote, args.note, unit=args.unit, projects=projects)
            if args.topic_command == 'review':
                return review_requirement(archive, requirements, args.id, args.candidate, args.note, projects=projects)
            return note_source_inspection(archive, requirements, args.session, args.snapshot, args.note, projects=projects)
        result = mutate_topic_requirements(workspace, args.name, operation)
        print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else
              f"{args.topic_command.capitalize()} recorded for {args.name}. Evidence remains not checked.")
        return
    if args.topic_command in ('prepare-review', 'import-review'):
        if args.topic_command == 'prepare-review':
            result = prepare_topic_review(workspace, args.name, max_prompt_chars=args.max_prompt_chars, batch_review=args.batch_review,
                                          compact_review=args.compact_review, max_total_prompt_chars=args.max_total_prompt_chars, view=args.view)
        else:
            result = import_topic_review(workspace, args.name, Path(args.packet).expanduser(), Path(args.answer).expanduser())
        print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else
              json.dumps(result, ensure_ascii=False))
        if result.get('status') == 'over_budget':
            raise SystemExit(1)
        return
    if args.topic_command == 'list':
        _, config = load_workspace(workspace)
        if args.json:
            print(json.dumps(config['topics'], indent=2, ensure_ascii=False))
        elif not config['topics']:
            print('No saved topics. Use topic add NAME --query TEXT.')
        else:
            for name, topic in sorted(config['topics'].items()):
                boundary = json.dumps(topic['projects'], ensure_ascii=False) if topic.get('projects') else 'all indexed sources'
                print(f"{name}: {topic['query']} / metadata scope: {boundary}")
    elif args.topic_command == 'add':
        topic = add_topic(workspace, args.name, args.query, requirements=args.requirements,
                          limits=dict(last=args.last, max_chars=args.max_chars, max_total_chars=args.max_total_chars),
                          projects=args.projects)
        print(json.dumps(topic, indent=2) if args.json else f"Saved topic {args.name}. Pin evidence with topic pin {args.name}.")
    elif args.topic_command == 'set':
        limits = {key: getattr(args, key) for key in ('last', 'max_chars', 'max_total_chars')
                  if getattr(args, key) is not None}
        topic = set_topic(workspace, args.name, query=args.query, limits=limits,
                          projects=[] if args.all_projects else args.projects)
        print(json.dumps(topic, indent=2) if args.json else f"Updated topic {args.name}. Evidence requirements remain linked.")
    else:
        _, archive, topic = get_topic(workspace, args.name)
        requirements = Path(topic['requirements'])
        if args.topic_command == 'search':
            report = search_archive(archive, args.query or topic['query'], match=args.match, limit=args.limit,
                                    projects=topic.get('projects'), view=args.view)
            print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else render_search(report))
        elif args.topic_command == 'inspect':
            contract = load_requirements(requirements)
            report = inspection_report(archive, contract.get('source_inspections', []),
                                       projects=topic.get('projects'), session_id=args.session,
                                       changed_only=args.changed_only)
            print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else render_inspection(report), end='\n' if args.json else '')
        elif args.topic_command == 'history':
            history = inspect_history(topic_history_directory(workspace, args.name))
            if args.json:
                print(json.dumps(history, indent=2))
            else:
                print('Historical captures. Recorded readiness does not establish current validity.')
                for item in history['revisions']:
                    status = 'ready at capture' if item['ready'] else 'draft at capture'
                    marker = ' / head' if item['id'] == history['head'] else ''
                    print(f"{item['id']} / {status}{marker}")
                if not history['revisions']:
                    print('No captures yet. Run resume NAME first.')
        elif args.topic_command == 'changes':
            report = latest_changes(topic_history_directory(workspace, args.name), include_diff=args.diff)
            if args.json:
                print(json.dumps(report, indent=2, ensure_ascii=False))
            else:
                print('Changes between captured handoffs. Historical evidence remains not checked.')
                for key, value in report['changes'].items():
                    if value or key in ('readiness_before', 'readiness_after'):
                        print(f"{key}: {json.dumps(value, ensure_ascii=False)}")
                if args.diff:
                    print(report['diff'], end='')
        elif args.topic_command == 'show':
            text, manifest = read_revision(topic_history_directory(workspace, args.name), args.revision)
            if args.json:
                print(json.dumps(dict(historical=True, verification='not_checked', revision=args.revision,
                                      handoff=text, manifest=manifest), indent=2, ensure_ascii=False))
            else:
                print('Historical capture. Audit against current exports before use.\n')
                print(text, end='')


def _archive_directory(args: argparse.Namespace) -> Path:
    if getattr(args, "directory", None):
        return Path(args.directory).expanduser()
    return Path.home() / ".agent-sessions" / "exports"


def render_brief(report: dict) -> None:
    print(f"Brief: {report['session_count']} session(s) in the last {report['since_hours']}h")
    cache = report.get("search_cache") or {}
    if cache.get("status") == "stale":
        print(f"Note: {cache.get('hint', 'Search cache may be stale.')}")
    elif cache.get("status") == "missing_cache" and report["session_count"]:
        print(f"Tip: {cache.get('hint', 'Build search cache with agent-sessions index.')}")
    print()
    for row in report.get("sessions") or []:
        when = row.get("when", "")[:16].replace("T", " ")
        print(f"  [{row.get('agent')}] {when}  {row.get('title')}")
        print(f"           {row.get('id')}")
        if row.get("excerpt"):
            print(f"           → {row['excerpt']}")
    queries = report.get("suggested_search_queries") or []
    if queries:
        print()
        print("Try search:")
        for query in queries:
            print(f'  agent-sessions search "{query}" -d {report["directory"]}')


def render_here(report: dict) -> None:
    print(f"Project: {report['cwd']}")
    print(f"Matches: {report['match_count']} exported session(s)")
    if report.get("project_selectors"):
        print(f"Selectors: {', '.join(report['project_selectors'][:4])}")
    print()
    if not report.get("sessions"):
        print("No matching sessions in this archive. Run reconcile after working in this repo.")
        return
    for row in report["sessions"]:
        when = (row.get("when") or "unknown")[:16].replace("T", " ")
        print(f"  [{row.get('agent')}] {when}  {row.get('title')}")
        print(f"           {row.get('id')}")
        if row.get("excerpt"):
            print(f"           → {row['excerpt']}")
    print()
    print("Open transcript:")
    for row in report["sessions"]:
        print(f"  less {report['directory']}/{row['id']}.md")


def cmd_brief(args: argparse.Namespace) -> None:
    directory = _archive_directory(args)
    if not (directory / "sessions.json").is_file():
        print("No sessions.json found. Run hooks or reconcile first.", file=sys.stderr)
        sys.exit(1)
    report = build_brief(
        directory,
        since_hours=float(args.hours),
        agents=getattr(args, "agents", None),
        limit=args.limit,
    )
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return
    render_brief(report)


def cmd_resume(args: argparse.Namespace) -> None:
    if getattr(args, "here", False):
        directory = _archive_directory(args)
        if not (directory / "sessions.json").is_file():
            print("No sessions.json found. Run hooks or reconcile first.", file=sys.stderr)
            sys.exit(1)
        cwd = Path(args.cwd).expanduser() if getattr(args, "cwd", None) else Path.cwd()
        report = build_here_resume(
            directory,
            cwd,
            agents=getattr(args, "agents", None),
            last=args.last,
        )
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        elif getattr(args, "paste", False):
            print(report["paste_block"], end="")
        else:
            render_here(report)
        return
    if not getattr(args, "name", None):
        print("resume requires a topic name, or use --here for project recall.", file=sys.stderr)
        sys.exit(2)
    report, text = resume_topic(_workspace_directory(args), args.name)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif args.print_context and report['ready']:
        print(text, end='')
    else:
        stream = sys.stderr if args.print_context else sys.stdout
        status = 'Ready' if report['ready'] else 'Draft — review required'
        print(f"{status}: {report['handoff_path']}", file=stream)
        scope = report['manifest']['scope']
        inspection = report['manifest']['source_inspection']
        if inspection['pending']:
            print(f"  {inspection['pending']} source(s) have no current inspection note. "
                  f"Use topic inspect {args.name}. This queue is independent of readiness.", file=stream)
        if scope['projects']:
            print(f"  Project metadata scope: {scope['in_scope_sources']} matching sessions, "
                  f"{scope['excluded_sources']} excluded, {scope['missing_project_metadata']} without project metadata.", file=stream)
        history = report['history']
        if history['changed'] and history['previous_revision']:
            changes = history['changes']
            print(f"  Since previous capture: {len(changes['requirements_changed'])} requirement change(s), "
                  f"{len(changes['review_opened'])} new review candidate(s).", file=stream)
            if changes['scope_changed']:
                print('  The declared project metadata boundary changed.', file=stream)
        if not report['ready'] and report['last_ready_handoff_path']:
            print(f"  Previous ready capture retained for historical inspection: {report['last_ready_handoff_path']}", file=stream)
        for item in report['manifest']['requirements']:
            if item['status'] != 'covered':
                print(f"  {item['id']}: {item['status']}", file=stream)
            for candidate in item.get('unreviewed_candidates', []):
                print(f"  {item['id']}: review candidate {candidate['review_id']} ({candidate['kind']})", file=stream)
        if not report['manifest']['total_budget_passed']:
            print('  The complete handoff exceeds the saved total character limit.', file=stream)
        for warning in report['manifest']['relationship_scan_warnings']:
            print(f"  Archive scan incomplete: {warning['code']}", file=stream)
    if not report['ready']:
        raise SystemExit(1)


def cmd_handoff(args: argparse.Namespace) -> None:
    if args.handoff_command == 'import-review':
        report = import_selection_review(Path(args.packet).expanduser(), Path(args.answer).expanduser(),
                                         Path(args.output).expanduser())
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return
    directory = Path(args.directory).expanduser() if args.directory else Path.home() / ".agent-sessions" / "exports"
    if args.handoff_command == 'suggest':
        report = suggest_requirements(directory, args.query, projects=args.projects,
                                      limit=args.limit, max_paragraph_chars=args.max_paragraph_chars)
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif args.handoff_command == 'prepare-review':
        report = prepare_selection_review(directory, Path(args.output).expanduser(), args.query,
                                          projects=args.projects, max_prompt_chars=args.max_prompt_chars, batch_review=args.batch_review,
                                          compact_review=args.compact_review, max_total_prompt_chars=args.max_total_prompt_chars, view=args.view)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        if report.get('status') == 'over_budget':
            raise SystemExit(1)
    elif args.handoff_command == 'pin':
        anchor = pin_requirement(directory, Path(args.output).expanduser(), args.id,
                                 args.session, args.section, args.quote, unit=args.unit, projects=args.projects, view=args.view)
        print(json.dumps(anchor, indent=2, ensure_ascii=False) if args.json else
              f"Pinned {anchor['id']}: {anchor['session_id']} / section {anchor['section']}")
    elif args.handoff_command == 'link':
        anchor = link_challenge(directory, Path(args.requirements).expanduser(), args.id, args.target,
                                args.session, args.section, args.quote, args.note, unit=args.unit,
                                projects=args.projects)
        print(json.dumps(anchor, indent=2, ensure_ascii=False) if args.json else
              f"Linked {anchor['id']} as a challenge to {anchor['challenge_for']}. Review remains pending.")
    elif args.handoff_command == 'review':
        review = review_requirement(directory, Path(args.requirements).expanduser(), args.id, args.candidate, args.note, projects=args.projects)
        print(json.dumps(review, indent=2) if args.json else
              f"Review note recorded for {review['requirement_id']} / {review['candidate_id']}. Statements remain not checked.")
    elif args.handoff_command == 'build':
        text, manifest = compile_handoff(directory, args.query, Path(args.requirements),
                                         last=args.last, max_chars=args.max_chars, max_total_chars=args.max_total_chars,
                                         projects=args.projects)
        output = Path(args.output).expanduser()
        write_bundle(output, text, manifest)
        if args.json:
            print(json.dumps(manifest, indent=2, ensure_ascii=False))
        else:
            status = 'PASS' if manifest['ready'] else 'FAIL — draft only'
            print(f"Handoff readiness: {status}. Bundle → {output}")
            for item in manifest['requirements']:
                print(f"  {item['id']}: {item['status']}")
                for candidate in item.get('unreviewed_candidates', []):
                    print(f"    Review required: {candidate['kind']} / {candidate['witness']['session_id']}")
        if not manifest['ready']:
            raise SystemExit(1)
    elif args.handoff_command == 'audit':
        report = audit_bundle(Path(args.bundle).expanduser(), directory)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print('Handoff evidence: ' + ('current' if report['coverage_passed'] else 'needs review'))
            for finding in report['findings']:
                print('  ' + json.dumps(finding))
        if report['exit_code']:
            raise SystemExit(report['exit_code'])
    else:
        raise ValueError('Use handoff pin, handoff build, or handoff audit.')


def cmd_reconcile(args: argparse.Namespace) -> None:
    directory = Path(args.output).expanduser() if args.output else Path.home() / ".agent-sessions" / "exports"
    report = reconcile(directory, [args.agent] if args.agent else None,
                       dry_run=args.dry_run, lock_timeout=args.lock_timeout)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        counts = report['counts']
        changed = counts['would_export'] if args.dry_run else counts['exported']
        action = 'Would export' if args.dry_run else 'Exported'
        print(f"{action} {changed} session(s); unchanged: {counts['unchanged']}; empty: {counts['empty']}; errors: {counts['error']}.")
        for row in report['discovery'] + report['sources']:
            if row['status'] == 'error':
                print(f"Source error: {row['agent']} {row.get('session_id', '')} {row.get('error_type', 'source directory absent')}", file=sys.stderr)
    if report['exit_code']:
        raise SystemExit(report['exit_code'])


def cmd_doctor(args: argparse.Namespace) -> None:
    # Do not call resolve_output_dir: diagnostics must not create a directory.
    directory = Path(args.directory).expanduser() if args.directory else Path.home() / ".agent-sessions" / "exports"
    agents = [args.agent] if args.agent else None
    project = Path(args.project_dir).expanduser() if args.project_dir else None
    report = Doctor(
        directory,
        agents=agents,
        project_dir=project,
        skip_source_scan=getattr(args, "skip_sources", False),
    ).run()
    print(json.dumps(report, indent=2) if args.json else render_doctor(report))
    if report["exit_code"]:
        sys.exit(report["exit_code"])


def cmd_restore(args: argparse.Namespace) -> None:
    report = recover_captured_adds(args.source, args.source_root, args.output)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        files = report["files"]
        current = report["current_comparison"]
        print(f"Recovered {len(files)} file(s) to {report['output']}.")
        print("Current project comparison: " + ", ".join(
            f"{count} {status}" for status, count in current.items()))
        print(f"Captured updates applied exactly: {report['exact_updates_applied']}; "
              f"blocked paths: {report['blocked_update_paths']}; "
              f"failed operations skipped: {report['failed_operations_skipped']}.")
        print(f"Execution verified: {'yes' if report['execution_verified'] else 'no'}; "
              f"latest state verified: {'yes' if report['latest_state_verified'] else 'no'}.")
        for item in files:
            status = item["current_status"].upper()
            if item["status"] == "captured_prefix":
                status += ", CAPTURED PREFIX"
            if item["execution_status"] != "confirmed_success":
                status += f", EXECUTION {item['execution_status'].upper()}"
            print(f"[{status}] {item['path']}")
        for item in report["deleted_files"]:
            print(f"[CAPTURED DELETION, EXECUTION {item['execution_status'].upper()}] {item['path']}")


# ── Install command ─────────────────────────────────────────────────────────

def cmd_install(args: argparse.Namespace) -> None:
    agent = args.agent

    if agent == "claude":
        output = Path(args.output) if getattr(args, "output", None) else None
        result = install_claude_hooks(output=output, dry_run=getattr(args, "dry_run", False))
        action = ("Would update" if result["dry_run"] else "Updated") if result["changed"] else "Already current"
        print(f"{action}: {result['config_path']}")
        print(f"Launcher: {result['script_path']}")
        print(f"Private exports: {result['output']}")
        for backup in result["backups"]:
            print(f"Backup: {backup}")

    elif agent in ("cursor", "codex"):
        output = Path(args.output) if getattr(args, "output", None) else None
        result = install_hooks(agent, output=output, dry_run=getattr(args, "dry_run", False))
        action = ("Would update" if result["dry_run"] else "Updated") if result["changed"] else "Already current"
        print(f"{action}: {result['config_path']}")
        print(f"Launcher: {result['script_path']}")
        print(f"Private exports: {result['output']}")
        for backup in result["backups"]:
            print(f"Backup: {backup}")
        if agent == "codex":
            print("Review changed hooks with /hooks before relying on automatic execution.")

    else:
        print(f"Unknown agent: {agent}", file=sys.stderr)
        sys.exit(1)


# ── Main ────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = build_parser()

    args = parser.parse_args()
    if args.command == "bulk" and args.since and args.until and args.since >= args.until:
        parser.error("--until must be after --since")

    commands = {
        "init": cmd_init, "topic": cmd_topic, "resume": cmd_resume, "brief": cmd_brief,
        "skill": lambda args: print(continuation_skill(), end=''),
        "hook": cmd_hook, "export": cmd_export, "bulk": cmd_bulk,
        "search": cmd_search, "index": cmd_index, "stats": cmd_stats, "distill": cmd_distill,
        "link": cmd_link, "to-obsidian": cmd_to_obsidian, "report": cmd_report,
        "reconcile": cmd_reconcile, "handoff": cmd_handoff, "context": cmd_context,
        "family": cmd_family, "doctor": cmd_doctor,
        "install": cmd_install, "restore": cmd_restore,
    }
    if args.command not in commands:
        parser.print_help()
        return
    try:
        commands[args.command](args)
    except (StorageError, ValueError, OSError) as error:
        parser.exit(1, f"agent-sessions: {error}\n")


if __name__ == "__main__":
    main()
