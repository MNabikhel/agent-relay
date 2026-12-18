"""Synthetic fixtures only; no live transcripts, model calls, or credentials."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from claude_local import ClaudeLocal, MAX_TEXT, PROJECT_ENV, SESSIONS_ENV


SESSION = "21af458c-5b97-4a46-81e0-65b774a185ef"
OTHER = "f0e0db7e-9f49-4a58-b832-311aa406c53e"


def entry(role, content, sid=SESSION, payload_role=None):
    return SimpleNamespace(type=role, session_id=sid,
                           message={"role": payload_role or role, "content": content})


class TestClaudeLocal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name).resolve()
        self.reader = Mock(return_value=[])
        self.adapter = ClaudeLocal(str(self.project), [SESSION], reader=self.reader)

    def test_scoped_call_and_filtered_page(self):
        self.reader.return_value = [
            entry("user", "Synthetic question"),
            entry("assistant", [
                {"type": "tool_use", "input": {"private": "not returned"}},
                {"type": "thinking", "thinking": "not returned"},
                {"type": "text", "text": "Synthetic"},
                {"type": "text", "text": "reply"},
                {"type": "image", "source": "not returned"},
            ]),
            entry("user", [{"type": "tool_result", "content": "not returned"}]),
            entry("assistant", "Next page"),
        ]
        page = self.adapter.read(SESSION.upper(), limit=3, offset=5)
        self.reader.assert_called_once_with(SESSION, directory=str(self.project), limit=4, offset=5)
        self.assertEqual(page["messages"], [
            {"role": "user", "text": "Synthetic question", "truncated": False},
            {"role": "assistant", "text": "Synthetic\nreply", "truncated": False},
        ])
        self.assertEqual(page["next_offset"], 8)
        self.assertTrue(page["untrusted_transcript"])

    def test_wrong_session_or_role_never_returned(self):
        self.reader.return_value = [
            entry("assistant", "wrong session", sid=OTHER),
            entry("assistant", "wrong role", payload_role="user"),
            entry("system", "not a turn"),
            entry("assistant", "x" * (MAX_TEXT + 10)),
        ]
        page = self.adapter.read(SESSION)
        self.assertEqual(page["messages"], [
            {"role": "assistant", "text": "x" * MAX_TEXT, "truncated": True},
        ])
        self.assertIsNone(page["next_offset"])

    def test_unapproved_input_fails_before_call(self):
        for sid, error in ((OTHER, PermissionError), ("../bad", ValueError)):
            with self.subTest(sid=sid), self.assertRaises(error):
                self.adapter.read(sid)
        for kwargs in ({"limit": 0}, {"limit": 41}, {"offset": -1}, {"limit": True}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.adapter.read(SESSION, **kwargs)
        self.reader.assert_not_called()

    def test_config_must_be_explicit(self):
        with self.assertRaises(ValueError):
            ClaudeLocal.from_env({}, reader=self.reader)
        with self.assertRaises(ValueError):
            ClaudeLocal("relative", [SESSION], reader=self.reader)
        with self.assertRaises(ValueError):
            ClaudeLocal(str(self.project), [], reader=self.reader)
        with self.assertRaises(ValueError):
            ClaudeLocal(str(self.project), ["not a uuid"], reader=self.reader)
        configured = ClaudeLocal.from_env(
            {PROJECT_ENV: str(self.project), SESSIONS_ENV: f"{SESSION} {OTHER}"}, reader=self.reader
        )
        configured.read(OTHER)
        self.reader.assert_called_once_with(OTHER, directory=str(self.project), limit=16, offset=0)
