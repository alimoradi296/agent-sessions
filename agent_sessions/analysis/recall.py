"""Project-aware recall: brief and resume-here over the export index."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

DEFAULT_AGENTS = ('cursor', 'codex')
_STOPWORDS = frozenset(
    'a an and are as at be but by for from has have i in is it its my of on or that the '
    'this to was we with you your'.split()
)


def _parse_dt(value) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def session_activity(row: dict) -> Optional[datetime]:
    for key in ('ended_at', 'started_at', 'observed_at'):
        dt = _parse_dt(row.get(key))
        if dt:
            return dt
    date = row.get('date')
    if isinstance(date, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
        return datetime.strptime(date, '%Y-%m-%d').replace(tzinfo=timezone.utc)
    return None


def cursor_slug_guess(cwd: Path) -> str:
    resolved = cwd.resolve()
    parts = resolved.parts
    if not parts:
        return ''
    if parts[0] == '/':
        return '-' + '-'.join(parts[1:])
    return '-'.join(parts)


def project_selectors(cwd: Path) -> list[str]:
    resolved = cwd.resolve()
    values = [str(resolved)]
    guess = cursor_slug_guess(resolved)
    if guess:
        values.append(guess)
    leaf = resolved.name
    if leaf:
        values.append(leaf)
    base = Path.home() / '.cursor' / 'projects'
    if base.is_dir():
        for project in base.iterdir():
            if project.is_dir() and (leaf and leaf in project.name):
                values.append(project.name)
    seen = []
    for value in values:
        if value not in seen:
            seen.append(value)
    return seen


def session_matches_here(row: dict, cwd: Path) -> bool:
    resolved = str(cwd.resolve())
    row_cwd = row.get('cwd') or ''
    if row_cwd and (row_cwd == resolved or row_cwd.startswith(resolved + '/')
                    or resolved.startswith(row_cwd.rstrip('/') + '/')
                    or resolved == row_cwd.rstrip('/')):
        return True
    slug = row.get('project_slug') or ''
    if not slug:
        return False
    for value in project_selectors(cwd):
        if slug == value or slug.endswith(value) or value.endswith(slug):
            return True
        if leaf := cwd.resolve().name:
            if slug == leaf or leaf in slug:
                return True
    return False


def load_session_rows(directory: Path) -> list[dict]:
    path = directory / 'sessions.json'
    if not path.is_file():
        return []
    import json

    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError):
        return []
    rows = data.get('sessions', []) if isinstance(data, dict) else data
    return [row for row in rows if isinstance(row, dict) and row.get('id')]


def filter_agents(rows: list[dict], agents: Optional[list[str]]) -> list[dict]:
    if not agents:
        agents = list(DEFAULT_AGENTS)
    allowed = set(agents)
    return [row for row in rows if row.get('agent') in allowed]


def first_user_excerpt(directory: Path, session_id: str, *, limit: int = 240) -> str:
    path = directory / f'{session_id}.md'
    try:
        text = path.read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        return ''
    if '---' not in text:
        return ''
    body = text.split('---', 1)[1]
    match = re.search(r'^## User\b[^\n]*\n+((?:.(?!\n## ))*)', body, re.MULTILINE | re.DOTALL)
    if not match:
        return ''
    excerpt = match.group(1).strip()
    excerpt = re.sub(r'<timestamp>[^<]*</timestamp>\s*', '', excerpt)
    excerpt = re.sub(r'</?user_query>\s*', '', excerpt)
    excerpt = re.sub(r'<manually_attached_skills>.*', '', excerpt, flags=re.DOTALL)
    excerpt = re.sub(r'\s+', ' ', excerpt).strip()
    if len(excerpt) > limit:
        excerpt = excerpt[: limit - 1].rstrip() + '…'
    return excerpt


def suggest_queries(sessions: list[dict], *, limit: int = 3) -> list[str]:
    words: list[str] = []
    for row in sessions:
        title = row.get('title') or ''
        for token in re.findall(r'[\w-]{4,}', title.lower()):
            if token not in _STOPWORDS and token not in words:
                words.append(token)
            if len(words) >= 9:
                break
    queries = []
    for i in range(0, len(words), 3):
        chunk = words[i: i + 3]
        if chunk:
            queries.append(' '.join(chunk))
        if len(queries) >= limit:
            break
    return queries


def search_cache_status(directory: Path) -> dict:
    cache = directory / '.agent-sessions-search.sqlite3'
    index = directory / 'sessions.json'
    if not index.is_file():
        return dict(status='missing_index')
    if not cache.is_file():
        return dict(status='missing_cache', hint='Run: agent-sessions index -d ' + str(directory))
    try:
        index_mtime = index.stat().st_mtime_ns
        cache_mtime = cache.stat().st_mtime_ns
    except OSError:
        return dict(status='unknown')
    if cache_mtime < index_mtime:
        return dict(status='stale', hint='Run: agent-sessions index -d ' + str(directory))
    return dict(status='ok')


def build_brief(
    directory: Path,
    *,
    since_hours: float = 24,
    agents: Optional[list[str]] = None,
    limit: int = 20,
) -> dict:
    rows = filter_agents(load_session_rows(directory), agents)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=since_hours)
    recent = []
    for row in rows:
        when = session_activity(row)
        if when and when >= cutoff:
            recent.append((when, row))
    recent.sort(key=lambda item: item[0], reverse=True)
    sessions = []
    for when, row in recent[:limit]:
        sid = row['id']
        sessions.append(dict(
            id=sid,
            agent=row.get('agent'),
            title=row.get('title') or sid,
            when=when.isoformat(),
            excerpt=first_user_excerpt(directory, sid),
            file=row.get('file') or f'{sid}.md',
        ))
    return dict(
        version=1,
        directory=str(directory),
        since_hours=since_hours,
        session_count=len(recent),
        sessions=sessions,
        suggested_search_queries=suggest_queries(sessions),
        search_cache=search_cache_status(directory),
    )


def build_here_resume(
    directory: Path,
    cwd: Path,
    *,
    agents: Optional[list[str]] = None,
    last: int = 3,
) -> dict:
    rows = filter_agents(load_session_rows(directory), agents)
    matched = []
    for row in rows:
        if session_matches_here(row, cwd):
            when = session_activity(row) or datetime.min.replace(tzinfo=timezone.utc)
            matched.append((when, row))
    matched.sort(key=lambda item: item[0], reverse=True)
    selectors = project_selectors(cwd)
    sessions = []
    paste_lines = [
        'Context from prior agent sessions on this project (paste into a new chat):',
        '',
    ]
    for when, row in matched[:last]:
        sid = row['id']
        excerpt = first_user_excerpt(directory, sid, limit=500)
        sessions.append(dict(
            id=sid,
            agent=row.get('agent'),
            title=row.get('title') or sid,
            when=when.isoformat() if when.year > 1971 else None,
            cwd=row.get('cwd') or '',
            project_slug=row.get('project_slug') or '',
            excerpt=excerpt,
        ))
        paste_lines.append(f"- **{row.get('title') or sid}** (`{sid}`)")
        if excerpt:
            paste_lines.append(f"  Last ask: {excerpt}")
        paste_lines.append('')
    return dict(
        version=1,
        directory=str(directory),
        cwd=str(cwd.resolve()),
        project_selectors=selectors,
        match_count=len(matched),
        sessions=sessions,
        paste_block='\n'.join(paste_lines).strip() + '\n',
    )