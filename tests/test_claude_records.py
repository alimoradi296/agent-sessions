"""Claude Code JSONL record coverage (metadata and content blocks)."""

import json
import tempfile
import unittest
from pathlib import Path

from agent_sessions.parsers.records import read_records


class ClaudeRecordCoverageTests(unittest.TestCase):
    def status(self, records):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'synthetic.jsonl'
            path.write_text('\n'.join(json.dumps(r) for r in records) + '\n')
            diag = {}
            list(read_records(path, 'claude', diag))
            return diag[str(path)]

    def _assert_counts(self, records, **expected):
        counts = self.status(records)
        for key, value in expected.items():
            self.assertEqual(counts[key], value, counts)
    def test_metadata_events_are_ignored_not_unsupported(self):
        self._assert_counts([
            {'type': 'last-prompt', 'text': 'synthetic'},
            {'type': 'permission-mode', 'mode': 'default'},
        ], ignored=2, unsupported=0)

    def test_thinking_and_image_blocks_do_not_mark_message_unsupported(self):
        self._assert_counts([
            {'type': 'user', 'message': {'content': [
                {'type': 'text', 'text': 'Visible request.'},
                {'type': 'image', 'source': {'type': 'base64'}},
            ]}},
            {'type': 'assistant', 'message': {'content': [
                {'type': 'thinking', 'thinking': 'hidden'},
                {'type': 'text', 'text': 'Visible reply.'},
            ]}},
        ], handled=2, unsupported=0)


if __name__ == '__main__':
    unittest.main()