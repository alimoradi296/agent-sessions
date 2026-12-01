"""Brief and resume --here recall over synthetic exports."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from agent_sessions.analysis.recall import (
    build_brief,
    build_here_resume,
    session_matches_here,
)
from agent_sessions.renderers.json_index import JsonIndexRenderer
from agent_sessions.renderers.markdown import MarkdownRenderer
from agent_sessions.models import Agent, Message, Session


class RecallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)
        now = datetime.now(timezone.utc)
        self.session = Session(
            id='bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
            agent=Agent.CURSOR,
            title='Fix authentication cache',
            cwd=str(self.out / 'repo'),
            project_slug='home-user-repo',
            observed_at=now,
            messages=[Message(role='user', text='Why does the cache fail on retry?')],
        )
        older = Session(
            id='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
            agent=Agent.CODEX,
            title='Unrelated backend work',
            cwd='/tmp/other',
            started_at=now - timedelta(days=3),
            messages=[Message(role='user', text='Different project entirely.')],
        )
        MarkdownRenderer.write(self.session, self.out)
        MarkdownRenderer.write(older, self.out)
        for s in (self.session, older):
            JsonIndexRenderer.update(s, self.out / 'sessions.json')

    def test_brief_filters_by_hours_and_agent(self):
        report = build_brief(self.out, since_hours=48, agents=['cursor'])
        self.assertEqual(report['session_count'], 1)
        self.assertEqual(report['sessions'][0]['id'], self.session.id)
        self.assertTrue(report['sessions'][0]['excerpt'].startswith('Why does'))

    def test_here_matches_cwd_and_slug(self):
        row = json.loads((self.out / 'sessions.json').read_text())['sessions']
        cursor_row = next(r for r in row if r['id'] == self.session.id)
        self.assertTrue(session_matches_here(cursor_row, self.out / 'repo'))
        report = build_here_resume(self.out, self.out / 'repo', agents=['cursor', 'codex'], last=5)
        self.assertEqual(report['match_count'], 1)
        self.assertIn('cache fail', report['paste_block'])


if __name__ == '__main__':
    unittest.main()