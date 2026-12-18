import concurrent.futures
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from client import Client
from relay import Relay, make_server


class RelayHTTPTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = Path(self.dir.name) / "test.sqlite3"
        self.peers = {name: c * 43 for name, c in [("lead","a"), ("worker","b"), ("other","c")]}
        self.routes = [["lead", "worker"]]
        self.start()

    def start(self, grants=None):
        self.server = make_server(Relay(self.db, self.peers, self.routes, grants), 0)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.clients = {name: Client(self.url, token) for name, token in self.peers.items()}
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .01})
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def tearDown(self):
        self.stop()
        self.dir.cleanup()

    def rejects(self, status, func, *args):
        with self.assertRaises(HTTPError) as ctx:
            func(*args)
        with ctx.exception as error:
            self.assertEqual(error.code, status)

    def submit(self, key="test-1", message="Review the synthetic fixture."):
        return self.clients["lead"].send("worker", message, key)

    def test_real_round_trip(self):
        lead, worker = self.clients["lead"], self.clients["worker"]
        task = self.submit()
        self.assertEqual(task["status"], "pending")
        self.assertEqual(task["sender"], "lead")
        self.assertEqual(worker.inbox()["tasks"], [task])
        self.assertEqual(lead.inbox()["tasks"], [])
        result = worker.result(task["id"], "Fixture checked.")
        self.assertEqual(lead.get(task["id"]), result)
        self.assertEqual(result["status"], "completed")

    def test_no_credentials_invalid_or_other_peer(self):
        task = self.submit()
        self.rejects(401, urlopen, self.url + "/v1/inbox")
        self.rejects(401, Client(self.url, "x" * 43).inbox)
        self.assertEqual(self.clients["other"].inbox()["tasks"], [])
        self.rejects(404, self.clients["other"].get, task["id"])
        self.rejects(404, self.clients["other"].result, task["id"], "no")
        self.rejects(403, self.clients["lead"].result, task["id"], "no")
        self.rejects(403, self.clients["worker"].send, "lead", "reverse", "blocked")
        self.rejects(403, self.clients["lead"].send, "other", "blocked", "blocked")

    def test_duplicate_key_and_terminal_result(self):
        task = self.submit()
        self.assertEqual(task, self.submit())
        self.rejects(409, self.submit, "test-1", "Changed payload")
        worker = self.clients["worker"]
        result = worker.result(task["id"], "Done")
        self.assertEqual(worker.result(task["id"], "Done"), result)
        self.rejects(409, worker.result, task["id"], "Different")
        self.assertEqual(len(worker.inbox()["tasks"]), 1)

    def test_concurrent_retry_creates_one_task(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            tasks = list(pool.map(lambda _: self.submit(), range(8)))
        self.assertEqual(len({t["id"] for t in tasks}), 1)

    def test_restart_keeps_handoff(self):
        task = self.submit()
        self.stop()
        self.start()
        self.assertEqual(self.clients["worker"].get(task["id"]), task)

    def test_cursor_has_no_gaps_between_pages(self):
        for n in range(53):
            self.submit(f"page-{n}")
        worker = self.clients["worker"]
        first = worker.inbox()
        second = worker.inbox(first["next_after"])
        self.assertTrue(first["has_more"])
        self.assertFalse(second["has_more"])
        self.assertEqual((len(first["tasks"]), len(second["tasks"])), (50, 3))
        self.assertEqual(worker.inbox(second["next_after"])["tasks"], [])

    def test_invalid_payloads(self):
        self.rejects(400, self.submit, "bad key")
        self.rejects(400, self.submit, "blank", "   ")
        self.rejects(400, self.submit, "long", "t" * 8193)
        self.rejects(400, self.submit, "surrogate", "\ud800")
        self.rejects(413, self.submit, "huge", "t" * 33000)
        lead = self.clients["lead"]
        self.rejects(400, lead.call, "POST", "/v1/tasks",
                     {"sender": "other", "recipient": "worker", "text": "x", "key": "forged"})
        self.rejects(400, lead.call, "GET", "/v1/inbox?after=1&after=2")
        self.rejects(415, urlopen, Request(self.url + "/v1/tasks", b"wrong type",
                                           headers={"Authorization": "Bearer " + self.peers["lead"]}))

    def test_no_remote_cleartext(self):
        with self.assertRaises(ValueError):
            Client("http://example.com", "x" * 43)

    def test_default_full_only_for_approved_route(self):
        task = self.submit()
        self.assertEqual(self.clients["lead"].history()["tasks"], [task])
        self.assertEqual(self.clients["worker"].history()["tasks"], [task])
        self.rejects(403, self.clients["other"].history)

    def test_tasks_only_can_work_but_cannot_list_history(self):
        self.stop()
        self.start({"lead:worker": "tasks"})
        task = self.submit()
        self.assertEqual(self.clients["worker"].inbox()["tasks"], [task])
        self.assertEqual(self.clients["worker"].result(task["id"], "Done")["status"], "completed")
        self.rejects(403, self.clients["lead"].history)
        self.rejects(403, self.clients["worker"].history)

    def test_read_only_cannot_create_or_complete(self):
        task = self.submit()
        self.stop()
        self.start({"lead:worker": "read"})
        self.assertEqual(self.clients["worker"].get(task["id"]), task)
        self.assertEqual(self.clients["lead"].history()["tasks"], [task])
        self.rejects(403, self.submit, "new", "No writes")
        self.rejects(403, self.clients["worker"].result, task["id"], "No writes")

    def test_off_revokes_old_reads_and_writes(self):
        task = self.submit()
        self.stop()
        self.start({"lead:worker": "off"})
        for who in ["lead", "worker"]:
            self.rejects(404, self.clients[who].get, task["id"])
            self.rejects(403, self.clients[who].history)
        self.assertEqual(self.clients["worker"].inbox()["tasks"], [])
        self.rejects(403, self.submit, "new", "No writes")

    def test_history_mixed_tiers_do_not_leak(self):
        self.stop()
        self.routes.append(["lead", "other"])
        self.start({"lead:other": "tasks"})
        visible = self.submit()
        self.clients["lead"].send("other", "Not in bulk history", "test-other")
        self.assertEqual(self.clients["lead"].history()["tasks"], [visible])
        self.rejects(403, self.clients["other"].history)

    def test_invalid_grant_cannot_create_new_route(self):
        for grants in [{"worker:lead": "full"}, {"lead:worker": "unknown"}, []]:
            with self.assertRaises(ValueError):
                Relay(self.db, self.peers, self.routes, grants)

    def test_failure_status(self):
        task = self.submit()
        result = self.clients["worker"].result(task["id"], "No workspace", "failed")
        self.assertEqual(self.clients["lead"].get(task["id"]), result)
        self.assertEqual(result["status"], "failed")


if __name__ == "__main__":
    unittest.main()
