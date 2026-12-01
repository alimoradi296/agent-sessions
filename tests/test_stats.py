"""Stats command aggregation and Codex usage semantics."""

import contextlib
import io
import json
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from agent_sessions.cli import cmd_stats


class StatsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)

    def write_index(self, sessions):
        payload = dict(version=1, count=len(sessions), sessions=sessions)
        (self.out / 'sessions.json').write_text(json.dumps(payload))

    def test_codex_footer_documents_cumulative_snapshots(self):
        self.write_index([
            dict(
                id='11111111-1111-4111-8111-111111111111',
                agent='codex',
                message_count=2,
                duration_seconds=3600,
                tokens=dict(input=100, output=50, cache_read=80, total=150),
            ),
        ])
        with contextlib.redirect_stdout(io.StringIO()) as output:
            cmd_stats(Namespace(directory=str(self.out)))
        text = output.getvalue()
        self.assertIn('Total tokens:   150', text)
        self.assertIn('cache_read', text)
        self.assertIn('total_token_usage', text)

    def test_totals_sum_sessions_without_double_counting_turns(self):
        self.write_index([
            dict(id='a', agent='codex', message_count=1, tokens=dict(total=100)),
            dict(id='b', agent='cursor', message_count=1, tokens=dict(total=0)),
        ])
        with contextlib.redirect_stdout(io.StringIO()) as output:
            cmd_stats(Namespace(directory=str(self.out)))
        self.assertIn('Total sessions: 2', output.getvalue())
        self.assertIn('Total tokens:   100', output.getvalue())


if __name__ == '__main__':
    unittest.main()