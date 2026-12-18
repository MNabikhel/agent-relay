import json
import subprocess
import unittest

from claude_cloud import BridgeError, probe, queue_handoff

SESSION = "session_synthetic_a1"


def finished(payload, code=0):
    return subprocess.CompletedProcess([], code, json.dumps(payload), "do not leak")


class CloudTests(unittest.TestCase):
    def test_queue_same_session_only_never_implies_reply(self):
        def fake(args, **kwargs):
            self.assertEqual(args, ["claude", "-p", "--cloud", SESSION, "--output-format", "json"])
            self.assertNotIn("shell", kwargs)
            self.assertIn("TEST01", kwargs["input"])
            self.assertIn("--perm-test", kwargs["input"])
            self.assertNotIn("--perm-test", args)
            return finished({"ok": True, "session_id": SESSION, "url": "never copied"})
        self.assertEqual(queue_handoff(SESSION, "TEST01", "--perm-test; this is text", run=fake),
                         {"status":"queued","handoff_id":"TEST01","session_id":SESSION,"acknowledged":False})

    def test_invalid_targets_do_not_call_cli(self):
        def never(*args, **kwargs):
            self.fail("invalid target invoked Claude")
        for s in ("https://example.com", "--help", "https://claude.ai/code/session_test",
                  "session_abc;test", "session_a/bbbbb"):
            with self.subTest(s=s), self.assertRaises(BridgeError):
                queue_handoff(s, "TEST01", "synthetic", run=never)
        for s in ("", "x" * 8193, "\ud800"):
            with self.assertRaises(BridgeError):
                queue_handoff(SESSION, "TEST01", s, run=never)

    def test_errors_do_not_dump_cli_output(self):
        for payload, code in [({"ok": False, "error": "do not leak"}, 1),
                              ({"ok": True, "session_id": "session_wrong"}, 0),
                              ([], 0)]:
            with self.assertRaises(BridgeError) as err:
                queue_handoff(SESSION, "TEST01", "synthetic",
                              run=lambda *a, **k: finished(payload, code))
            self.assertNotIn("do not leak", str(err.exception))

    def test_timeout_has_unknown_outcome(self):
        def timeout(*args, **kwargs):
            raise subprocess.TimeoutExpired("claude", 60)
        with self.assertRaisesRegex(BridgeError, "outcome unknown"):
            queue_handoff(SESSION, "TEST01", "synthetic", run=timeout)

    def test_auth_probe_only_accepts_signed_in_account(self):
        for payload, expected in [({"loggedIn": True, "authMethod": "claude.ai", "email": "fixture"}, True),
                                  ({"loggedIn": True, "authMethod": "api_key"}, False),
                                  ({"loggedIn": False}, False), (None, False)]:
            self.assertEqual(probe(run=lambda *a, **k: finished(payload)), expected)
