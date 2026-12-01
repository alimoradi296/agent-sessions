"""Construct the agent-sessions argparse tree."""

from __future__ import annotations

import argparse

from agent_sessions import __version__
from agent_sessions.analysis.context import DEFAULT_MAX_CHARS
from agent_sessions.analysis.family import (
    ALLOWED_SIGNAL_KINDS,
    DEFAULT_MAX_PIN_SUGGESTIONS,
    DEFAULT_MAX_QUOTE_CHARS,
)
from agent_sessions.cli_args import iso_date, lock_timeout, non_negative_int, positive_int
from agent_sessions.parsers import PARSERS
from agent_sessions.storage import DEFAULT_LOCK_TIMEOUT


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-sessions",
        description="Universal AI agent session exporter",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    sub = parser.add_subparsers(dest="command")

    p_init = sub.add_parser("init", help="Create private workspace state outside Git checkouts")
    p_init.add_argument("--archive", required=True, help="Explicit local export archive")
    p_init.add_argument("--workspace", help="Private workspace directory (default: ~/.agent-sessions/workspace)")
    p_init.add_argument("--json", action="store_true")

    p_topic = sub.add_parser("topic", help="Save queries and evidence requirements for repeated use")
    topic_commands = p_topic.add_subparsers(dest="topic_command", required=True)
    p_topics = topic_commands.add_parser("list", help="List saved topics without changing files")
    p_topics.add_argument("--workspace")
    p_topics.add_argument("--json", action="store_true")
    p_add_topic = topic_commands.add_parser("add", help="Save a topic query and handoff limits")
    p_add_topic.add_argument("name")
    p_add_topic.add_argument("--query", required=True)
    p_add_topic.add_argument("--requirements", help="Reuse an explicit existing requirements file")
    p_add_topic.add_argument("--last", type=positive_int, default=5)
    p_add_topic.add_argument("--max-chars", type=positive_int, default=DEFAULT_MAX_CHARS)
    p_add_topic.add_argument("--max-total-chars", type=positive_int, default=64_000)
    p_add_topic.add_argument("--workspace")
    p_add_topic.add_argument("--json", action="store_true")
    p_add_topic.add_argument("--project", dest="projects", action="append", help="Exact cwd or project slug. Repeat for explicit aliases.")
    p_set_topic = topic_commands.add_parser("set", help="Change a saved query or limit without replacing its evidence requirements")
    p_set_topic.add_argument("name")
    p_set_topic.add_argument("--query")
    p_set_topic.add_argument("--last", type=positive_int)
    p_set_topic.add_argument("--max-chars", type=positive_int)
    p_set_topic.add_argument("--max-total-chars", type=positive_int)
    p_set_topic.add_argument("--workspace")
    p_set_topic.add_argument("--json", action="store_true")
    project_scope = p_set_topic.add_mutually_exclusive_group()
    project_scope.add_argument("--project", dest="projects", action="append", help="Replace the project selectors. Repeat for explicit aliases.")
    project_scope.add_argument("--all-projects", action="store_true", help="Explicitly clear the project metadata boundary")
    for action in ('history', 'changes', 'show'):
        command = topic_commands.add_parser(action, help=f"{action.capitalize()} private captured handoffs")
        command.add_argument("name")
        command.add_argument("--workspace")
        command.add_argument("--json", action="store_true")
        if action == 'changes':
            command.add_argument("--diff", action="store_true", help="Include a unified diff of historical handoff text")
        elif action == 'show':
            command.add_argument("--revision", required=True, help="Complete revision hash from topic history")
    for action in ('prepare-review', 'import-review'):
        command = topic_commands.add_parser(action, help=f"{action.capitalize()} source-bound assistant evidence for a saved topic")
        command.add_argument("name")
        command.add_argument("--workspace")
        command.add_argument("--json", action="store_true")
        if action == 'prepare-review':
            command.add_argument("--view", choices=("dialogue", "evidence"), default=None)
            command.add_argument("--max-prompt-chars", type=positive_int, default=32000)
            command.add_argument("--batch-review", action="store_true", help="Split evidence into at most 32 bounded review prompts")
            command.add_argument("--compact-review", action="store_true", help="Use exact text references only when the complete plan is smaller without extra omissions")
            command.add_argument("--max-total-prompt-chars", type=positive_int, help="Do not publish a packet when routing plus all prompts exceed this explicit input budget")
        else:
            command.add_argument("packet")
            command.add_argument("--answer", required=True)
    for action in ('search', 'pin', 'link', 'review', 'inspect', 'acknowledge'):
        command = topic_commands.add_parser(action, help=f"{action.capitalize()} a saved topic's evidence")
        command.add_argument("name")
        command.add_argument("--workspace")
        command.add_argument("--json", action="store_true")
        if action == 'search':
            command.add_argument("--view", choices=("dialogue", "evidence"), default="dialogue")
            command.add_argument("query", nargs="?", help="Words to find (default: the saved topic query)")
            command.add_argument("--match", choices=("all", "any", "phrase"), default="all")
            command.add_argument("--limit", type=positive_int, default=10)
        elif action == 'inspect':
            command.add_argument("--session", help="Show current cleaned dialogue and its inspection snapshot id")
            command.add_argument("--changed-only", action="store_true", help="Omit complete sections unchanged since the last inspection note")
        elif action == 'acknowledge':
            command.add_argument("--session", required=True)
            command.add_argument("--snapshot", required=True, help="Exact inspection snapshot id from topic inspect")
            command.add_argument("--note", required=True, help="Operator inspection note. Does not resolve challenges or prove understanding.")
        else:
            command.add_argument("--id", required=True)
            if action in ('pin', 'link'):
                command.add_argument("--session", required=True)
                command.add_argument("--section", type=positive_int, required=True)
                command.add_argument("--quote", required=action == 'link')
                command.add_argument("--unit", choices=("section", "paragraph"), default="section")
                if action == 'link':
                    command.add_argument("--target", required=True, help="Existing requirement challenged by this passage")
                    command.add_argument("--note", required=True, help="Why this passage challenges the target. Not acceptance.")
            else:
                command.add_argument("--candidate", required=True)
                command.add_argument("--note", required=True)

    p_resume = sub.add_parser(
        "resume",
        help="Recall recent project sessions (--here) or rebuild a saved topic handoff",
    )
    p_resume.add_argument("name", nargs="?", help="Saved topic name (omit with --here)")
    p_resume.add_argument("--here", action="store_true", help="Show recent Cursor/Codex sessions for this project directory")
    p_resume.add_argument("--last", type=positive_int, default=3, help="With --here, how many sessions to include (default: 3)")
    p_resume.add_argument("--cwd", help="Project directory for --here (default: current working directory)")
    p_resume.add_argument("-d", "--directory", help="Export archive (default: ~/.agent-sessions/exports)")
    p_resume.add_argument("--workspace", help="Private workspace for topic resume")
    p_resume.add_argument("--paste", action="store_true", help="With --here, print a paste-ready context block on stdout")
    p_resume.add_argument(
        "--agent",
        dest="agents",
        action="append",
        choices=("cursor", "codex"),
        help="With --here, filter agents (repeatable; default: cursor and codex)",
    )
    resume_format = p_resume.add_mutually_exclusive_group()
    resume_format.add_argument("--json", action="store_true")
    resume_format.add_argument("--print", dest="print_context", action="store_true", help="Print handoff text only when all readiness gates pass")

    p_brief = sub.add_parser("brief", help="Summarize recent Cursor/Codex sessions in the export archive")
    p_brief.add_argument("-d", "--directory", help="Export archive (default: ~/.agent-sessions/exports)")
    p_brief.add_argument("--hours", type=positive_int, default=24, help="Include sessions active within this many hours (default: 24)")
    p_brief.add_argument("--limit", type=positive_int, default=20, help="Maximum sessions listed (default: 20)")
    p_brief.add_argument(
        "--agent",
        dest="agents",
        action="append",
        choices=("cursor", "codex"),
        help="Filter agents (repeatable; default: cursor and codex)",
    )
    p_brief.add_argument("--json", action="store_true")

    # hook (stdin-driven, used by Stop hooks)
    p_hook = sub.add_parser("hook", help="Hook entry point (reads JSON from stdin)")
    p_hook.add_argument("-o", "--output", help="Private export directory (default: ~/.agent-sessions/exports)")
    p_hook.add_argument("--agent", choices=list(PARSERS.keys()), default="claude", help="Which agent (default: claude)")
    p_hook.add_argument("--lock-timeout", type=lock_timeout, default=DEFAULT_LOCK_TIMEOUT, help="Seconds to wait for the export lock (default: 10)")

    # export
    p_export = sub.add_parser("export", help="Export a single session")
    p_export.add_argument("agent", choices=list(PARSERS.keys()))
    p_export.add_argument("session_id")
    p_export.add_argument("-o", "--output", help="Output directory")
    p_export.add_argument("--cwd", help="Project working directory (for auto-detection)")
    p_export.add_argument("--dry-run", action="store_true", help="Show what would be exported")
    p_export.add_argument("--lock-timeout", type=lock_timeout, default=DEFAULT_LOCK_TIMEOUT, help="Seconds to wait for the export lock (default: 10)")

    # bulk
    p_bulk = sub.add_parser("bulk", help="Export all sessions")
    p_bulk.add_argument("--agent", choices=list(PARSERS.keys()), help="Only this agent (default: all)")
    p_bulk.add_argument("--project", help="Project slug to filter by")
    p_bulk.add_argument("-o", "--output", help="Output directory")
    p_bulk.add_argument("--cwd", help="Project working directory")
    p_bulk.add_argument("--dry-run", action="store_true", help="Show what would be exported")
    p_bulk.add_argument("--since", type=iso_date, help="Session date on/after YYYY-MM-DD")
    p_bulk.add_argument("--until", type=iso_date, help="Session date before YYYY-MM-DD (exclusive)")
    p_bulk.add_argument("--coverage", action="store_true", help="Write local coverage.json with source file statuses")
    p_bulk.add_argument("--lock-timeout", type=lock_timeout, default=DEFAULT_LOCK_TIMEOUT, help="Seconds to wait for each export lock (default: 10)")

    # search
    p_search = sub.add_parser("search", help="Search exported sessions")
    p_search.add_argument("query", help="Words to find in conversation passages (no regex or query operators)")
    p_search.add_argument("-d", "--directory", help="Directory to search in")
    p_search.add_argument("--match", choices=("all", "any", "phrase"), default="all")
    p_search.add_argument("--limit", type=positive_int, default=10, help="Maximum passages (1–100)")
    p_search.add_argument("--agent", choices=list(PARSERS))
    p_search.add_argument("--project", dest="projects", action="append", help="Exact project slug or working directory. Repeat for explicit aliases.")
    p_search.add_argument("--since", type=iso_date)
    p_search.add_argument("--until", type=iso_date, help="Exclusive end date")
    p_search.add_argument("--role", choices=("user", "assistant", "tool", "system"))
    p_search.add_argument("--view", choices=("dialogue", "evidence"), default="dialogue",
                          help="Evidence includes code, tool output, and phase-tagged messages with raw-source locators")
    p_search.add_argument("--json", action="store_true", help="Structured hits with source hashes and quote offsets")

    p_index = sub.add_parser("index", help="Refresh the local passage search cache")
    p_index.add_argument("-d", "--directory", help="Export archive directory")
    p_index.add_argument("--rebuild", action="store_true", help="Replace only the derived search cache")
    p_index.add_argument("--view", choices=("dialogue", "evidence"), default="dialogue")
    p_index.add_argument("--json", action="store_true")
    p_index.add_argument("--project", dest="projects", action="append", help="Exact project metadata selector. Repeat for aliases.")

    # stats
    p_stats = sub.add_parser("stats", help="Show aggregate session stats")
    p_stats.add_argument("-d", "--directory", help="Directory with sessions.json")

    # distill
    p_distill = sub.add_parser("distill", help="Extract structured knowledge from sessions")
    p_distill.add_argument("session_id", nargs="?", help="Single session ID (omit for --all)")
    p_distill.add_argument("-d", "--directory", help="Exported sessions directory")
    p_distill.add_argument("--significant-only", action="store_true", help="Skip low-value sessions")
    p_distill.add_argument("--min-duration", type=int, default=30, help="Min minutes for significant filter")
    p_distill.add_argument("--dry-run", action="store_true")

    # link
    p_link = sub.add_parser("link", help="Find related sessions / build graph")
    p_link.add_argument("-d", "--directory", help="Exported sessions directory")
    p_link.add_argument("--build", action="store_true", help="Build/rebuild sessions_graph.json")
    p_link.add_argument("--prd", help="Find sessions for a PRD (e.g. PRD-021)")
    p_link.add_argument("--branch", help="Find sessions on a branch")
    p_link.add_argument("--file", help="Find sessions that touched a file")
    p_link.add_argument("--session-id", help="Find sessions linked to this session")

    # to-obsidian
    p_obs = sub.add_parser("to-obsidian", help="Export distilled sessions as Obsidian notes")
    p_obs.add_argument("--vault", required=True, help="Obsidian vault path")
    p_obs.add_argument("-d", "--directory", help="Exported sessions directory")
    p_obs.add_argument("--folder", default="", help="Subfolder in vault (default: Agent Sessions)")
    p_obs.add_argument("--since", help="Only sessions on/after this date (YYYY-MM-DD)")
    p_obs.add_argument("--significant-only", action="store_true")
    p_obs.add_argument("--min-significance", type=int, default=3)
    p_obs.add_argument("--dry-run", action="store_true")

    # report
    p_report = sub.add_parser("report", help="Generate session report")
    p_report.add_argument("-d", "--directory", help="Exported sessions directory")
    p_report.add_argument("--week", action="store_true", help="Last 7 days only")
    p_report.add_argument("--since", help="Sessions on/after date (YYYY-MM-DD)")
    p_report.add_argument("-o", "--output", help="Write report to file")

    p_context = sub.add_parser("context", help="Build a local pack of cited transcript excerpts")
    p_context.add_argument("query", help="Literal topic text to find in conversations")
    p_context.add_argument("-d", "--directory", help="Exported sessions directory")
    p_context.add_argument("--last", type=positive_int, default=5, help="Maximum sources, ranked by relevance (default: 5)")
    p_context.add_argument("--max-chars", type=positive_int, default=DEFAULT_MAX_CHARS, help="Excerpt character budget per source (default: 24000)")
    p_context.add_argument("--format", choices=("excerpts", "handoff"), default="excerpts", help="Output format (default: excerpts)")
    p_context.add_argument("-o", "--output", help="Write the pack to a local file")
    p_context.add_argument("--project", dest="projects", action="append", help="Exact cwd or project slug. Repeat for explicit aliases.")
    p_family = sub.add_parser(
        "family",
        help="Build a cited lineage digest from exported parent_id links",
    )
    p_family.add_argument("session_id", help="Focus session ID already present in the archive index")
    p_family.add_argument("-d", "--directory", help="Exported sessions directory")
    p_family.add_argument(
        "--max-quote-chars",
        type=positive_int,
        default=DEFAULT_MAX_QUOTE_CHARS,
        help=f"Maximum characters per quoted turn (default: {DEFAULT_MAX_QUOTE_CHARS})",
    )
    p_family.add_argument(
        "--max-signals",
        type=non_negative_int,
        default=8,
        help="Maximum continuation signals per family member (default: 8; 0 disables)",
    )
    p_family.add_argument(
        "--max-pin-suggestions",
        type=non_negative_int,
        default=DEFAULT_MAX_PIN_SUGGESTIONS,
        help=f"Maximum suggested handoff pins in output (default: {DEFAULT_MAX_PIN_SUGGESTIONS}; 0 disables)",
    )
    p_family.add_argument(
        "--signal-kind",
        dest="signal_kinds",
        action="append",
        choices=ALLOWED_SIGNAL_KINDS,
        help="Restrict extracted continuation signals to this kind; repeatable",
    )
    p_family.add_argument(
        "--pin-signal-kind",
        dest="pin_signal_kinds",
        action="append",
        choices=ALLOWED_SIGNAL_KINDS,
        help="Restrict suggested pins to this signal kind; repeatable",
    )
    p_family.add_argument(
        "--focus-priority-bonus",
        type=non_negative_int,
        default=15,
        help="Additional priority score for focus-session suggestions (default: 15)",
    )
    p_family.add_argument(
        "--min-signal-priority",
        type=non_negative_int,
        default=0,
        help="Drop extracted signals below this priority score (default: 0)",
    )
    p_family.add_argument(
        "--profile",
        choices=("balanced", "questions", "blockers", "strict"),
        default="balanced",
        help="Preset signal and pin policy (default: balanced)",
    )
    p_family.add_argument(
        "--require-signal-kind",
        dest="require_signal_kinds",
        action="append",
        choices=ALLOWED_SIGNAL_KINDS,
        help="Fail when this signal kind is absent from the family; repeatable",
    )
    p_family.add_argument(
        "--requirements-out",
        help="Write a dialogue requirements contract from suggested pins",
    )
    p_family.add_argument(
        "--overwrite-requirements",
        action="store_true",
        help="Replace an existing requirements file when used with --requirements-out",
    )
    p_family.add_argument(
        "--bundle-out",
        help="Write a handoff bundle generated from family suggested pins",
    )
    p_family.add_argument(
        "--query",
        help="Query label used when compiling --bundle-out (default: family:<session_id>)",
    )
    p_family.add_argument(
        "--last",
        type=positive_int,
        default=5,
        help="Maximum sources when compiling --bundle-out (default: 5)",
    )
    p_family.add_argument(
        "--max-chars",
        type=positive_int,
        default=DEFAULT_MAX_CHARS,
        help=f"Source excerpt character budget for --bundle-out (default: {DEFAULT_MAX_CHARS})",
    )
    p_family.add_argument(
        "--max-total-chars",
        type=positive_int,
        default=120_000,
        help="Total handoff character budget for --bundle-out (default: 120000)",
    )
    p_family.add_argument(
        "--audit-family-bundle",
        action="store_true",
        help="Run handoff audit immediately after writing --bundle-out",
    )
    p_family.add_argument("--json", action="store_true", help="Emit machine-readable JSON instead of Markdown")
    p_family.add_argument("-o", "--output", help="Write the digest to a local file")
    sub.add_parser("skill", help="Print the packaged assistant continuation skill without installing or changing configuration")

    p_handoff = sub.add_parser("handoff", help="Build and audit handoffs against required source evidence")
    handoff_commands = p_handoff.add_subparsers(dest="handoff_command", required=True)
    p_suggest = handoff_commands.add_parser("suggest", help="Read-only evidence proposals for assistant review; never accepts requirements")
    p_suggest.add_argument("query")
    p_suggest.add_argument("-d", "--directory", help="Existing private export archive")
    p_suggest.add_argument("--project", dest="projects", action="append", help="Exact cwd or project slug. Enables same-scope candidate expansion.")
    p_suggest.add_argument("--limit", type=positive_int, default=10)
    p_suggest.add_argument("--max-paragraph-chars", type=positive_int, default=2000)
    p_prepare_review = handoff_commands.add_parser("prepare-review", help="Create a private, version-bound source packet for assistant selection")
    p_prepare_review.add_argument("query")
    p_prepare_review.add_argument("--view", choices=("dialogue", "evidence"), default="dialogue")
    p_prepare_review.add_argument("-d", "--directory")
    p_prepare_review.add_argument("-o", "--output", required=True)
    p_prepare_review.add_argument("--project", dest="projects", action="append")
    p_prepare_review.add_argument("--max-prompt-chars", type=positive_int, default=32000)
    p_prepare_review.add_argument("--compact-review", action="store_true", help="Use exact text references only when the complete plan is smaller without extra omissions")
    p_prepare_review.add_argument("--max-total-prompt-chars", type=positive_int, help="Do not publish a packet when routing plus all prompts exceed this explicit input budget")
    p_prepare_review.add_argument("--batch-review", action="store_true", help="Split evidence into at most 32 bounded review prompts")
    p_import_review = handoff_commands.add_parser("import-review", help="Validate assistant-selected quotes and create a new requirements contract")
    p_import_review.add_argument("packet")
    p_import_review.add_argument("--answer", required=True)
    p_import_review.add_argument("-o", "--output", required=True)
    p_pin = handoff_commands.add_parser("pin", help="Require an exact source quote in future handoffs")
    p_pin.add_argument("--id", required=True, help="Meaningful requirement name, such as discovery-only")
    p_pin.add_argument("--session", required=True)
    p_pin.add_argument("--section", required=True, type=positive_int)
    p_pin.add_argument("--view", choices=("dialogue", "evidence"), default="dialogue",
                       help="Coordinate system; evidence uses raw message numbers from evidence search")
    p_pin.add_argument("--quote", help="Exact quote (default: entire selected section/message)")
    p_pin.add_argument("--unit", choices=("section", "paragraph"), default="section", help="Required evidence unit (default: section)")
    p_pin.add_argument("-d", "--directory", help="Export archive directory")
    p_pin.add_argument("-o", "--output", required=True, help="Private requirements JSON to create or append")
    p_pin.add_argument("--json", action="store_true")
    p_pin.add_argument("--project", dest="projects", action="append", help="Exact cwd or project slug. Repeat for explicit aliases.")
    p_link = handoff_commands.add_parser("link", help="Pin an operator-selected challenge to an existing requirement")
    p_link.add_argument("--requirements", required=True)
    p_link.add_argument("--id", required=True, help="New challenge evidence requirement id")
    p_link.add_argument("--target", required=True, help="Existing requirement challenged by this passage")
    p_link.add_argument("--session", required=True)
    p_link.add_argument("--section", required=True, type=positive_int)
    p_link.add_argument("--quote", required=True)
    p_link.add_argument("--note", required=True, help="Why this passage challenges the target. Not acceptance.")
    p_link.add_argument("--unit", choices=("section", "paragraph"), default="section")
    p_link.add_argument("-d", "--directory", help="Export archive directory")
    p_link.add_argument("--json", action="store_true")
    p_link.add_argument("--project", dest="projects", action="append", help="Exact cwd or project slug. Repeat for explicit aliases.")
    p_review = handoff_commands.add_parser("review", help="Record a review note for a recognized or operator-linked challenge")
    p_review.add_argument("--requirements", required=True)
    p_review.add_argument("--id", required=True, help="Requirement id")
    p_review.add_argument("--candidate", required=True, help="Review id from a draft manifest")
    p_review.add_argument("--note", required=True, help="Operator explanation. Does not grant authorization.")
    p_review.add_argument("-d", "--directory", help="Export archive directory")
    p_review.add_argument("--json", action="store_true")
    p_review.add_argument("--project", dest="projects", action="append", help="Exact cwd or project slug. Repeat for explicit aliases.")
    p_build = handoff_commands.add_parser("build", help="Keep required evidence or fail the coverage gate")
    p_build.add_argument("query")
    p_build.add_argument("--requirements", required=True, help="Local evidence requirements JSON")
    p_build.add_argument("-o", "--output", required=True, help="Private output bundle directory")
    p_build.add_argument("-d", "--directory", help="Export archive directory")
    p_build.add_argument("--last", type=positive_int, default=5)
    p_build.add_argument("--max-chars", type=positive_int, default=DEFAULT_MAX_CHARS)
    p_build.add_argument("--max-total-chars", type=positive_int, default=64_000, help="Maximum complete handoff characters (default: 64000)")
    p_build.add_argument("--json", action="store_true")
    p_build.add_argument("--project", dest="projects", action="append", help="Exact cwd or project slug. Repeat for explicit aliases.")
    p_audit = handoff_commands.add_parser("audit", help="Read-only check of retained anchors and source freshness")
    p_audit.add_argument("bundle")
    p_audit.add_argument("-d", "--directory", help="Current export archive directory")
    p_audit.add_argument("--json", action="store_true")

    p_reconcile = sub.add_parser("reconcile", help="Export only missing or changed local sessions")
    p_reconcile.add_argument("--agent", choices=list(PARSERS), help="Only this agent (default: all installed)")
    p_reconcile.add_argument("-o", "--output", help="Private export directory (default: ~/.agent-sessions/exports)")
    p_reconcile.add_argument("--dry-run", action="store_true", help="Compare without creating or changing any files")
    p_reconcile.add_argument("--json", action="store_true", help="Print the local reconciliation report as JSON")
    p_reconcile.add_argument("--lock-timeout", type=lock_timeout, default=DEFAULT_LOCK_TIMEOUT)

    p_doctor = sub.add_parser("doctor", help="Inspect sources, exports, indexes, and hooks without changes")
    p_doctor.add_argument("-d", "--directory", help="Export directory (default: ~/.agent-sessions/exports)")
    p_doctor.add_argument("--agent", choices=list(PARSERS), help="Inspect source and hook configuration for this agent")
    p_doctor.add_argument("--project-dir", help="Also inspect this project's .cursor/hooks.json")
    p_doctor.add_argument("--json", action="store_true", help="Print a JSON diagnostic report")
    p_doctor.add_argument(
        "--skip-sources",
        action="store_true",
        help="Skip slow native transcript scan; check export indexes and hook configuration only",
    )

    # install
    p_install = sub.add_parser("install", help="Install the Stop hook for an agent")
    p_install.add_argument("agent", choices=["claude", "codex", "cursor"])
    p_install.add_argument("-o", "--output", help="Private export directory (default: ~/.agent-sessions/exports)")
    p_install.add_argument("--dry-run", action="store_true", help="Inspect Codex/Cursor setup without writes")

    p_restore = sub.add_parser("restore", help="Recover captured additions and exact-base updates into a new private directory")
    p_restore.add_argument("source", nargs="+", help="Ordered Codex JSONL files, or one directory for automatic discovery")
    p_restore.add_argument("--source-root", required=True, help="Existing or absent historical path root to retain")
    p_restore.add_argument("-o", "--output", required=True, help="New private output directory outside Git")
    p_restore.add_argument("--json", action="store_true")

    return parser
