"""Exercise the real optional reader without credentials, a model, or a real history."""
import importlib.util
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from claude_local import ClaudeLocal

SDK_INSTALLED = importlib.util.find_spec("claude_agent_sdk") is not None


@unittest.skipUnless(SDK_INSTALLED, "optional Claude Agent SDK not installed")
class LocalSdkSmoke(unittest.TestCase):
    def test_reads_only_selected_project_session_text(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp).resolve()
            config = home / "claude-fixture"
            first, second = home / "first", home / "second"
            first.mkdir()
            second.mkdir()
            wanted, unrelated = str(uuid4()), str(uuid4())

            def write(project, session, marker):
                # The official SDK maps short absolute paths to sanitized project dirs.
                directory = config / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(project))
                directory.mkdir(parents=True)
                root, reply = str(uuid4()), str(uuid4())
                lines = [
                    {"type": "user", "uuid": root, "parentUuid": None, "cwd": str(project),
                     "sessionId": session, "message": {"role": "user", "content": marker}},
                    {"type": "assistant", "uuid": reply, "parentUuid": root, "cwd": str(project),
                     "sessionId": session, "message": {"id": "msg_fixture", "role": "assistant",
                         "content": [{"type": "text", "text": "Fixture ACK"},
                                     {"type": "tool_use", "name": "Fixture", "id": "toolu_fixture",
                                      "input": {"secret": "TOOL_PAYLOAD_NOT_RETURNED"}}]}}
                ]
                (directory / f"{session}.jsonl").write_text(
                    "\n".join(json.dumps(row) for row in lines) + "\n", encoding="utf-8")

            write(first, wanted, "SELECTED_PROJECT_MARKER")
            write(second, unrelated, "OTHER_PROJECT_MARKER")
            with patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(config)}):
                adapter = ClaudeLocal(str(first), [wanted])
                result = adapter.read(wanted)
                self.assertEqual([m["text"] for m in result["messages"]],
                                 ["SELECTED_PROJECT_MARKER", "Fixture ACK"])
                with self.assertRaises(PermissionError):
                    adapter.read(unrelated)
                self.assertEqual(ClaudeLocal(str(second), [wanted]).read(wanted)["messages"], [])
