"""Exercise stdio via the official MCP client against the loopback REST service."""
import importlib.util
import sys
import tempfile
import threading
import unittest
from contextlib import asynccontextmanager
from pathlib import Path

from relay import Relay, make_server


@unittest.skipUnless(importlib.util.find_spec("mcp"), "optional MCP SDK is not installed")
class TestMcp(unittest.IsolatedAsyncioTestCase):
    async def test_round_trip(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        tokens = {"lead": "A" * 40, "worker": "B" * 40, "other": "C" * 40}
        with tempfile.TemporaryDirectory() as tmp:
            relay = Relay(str(Path(tmp) / "relay.sqlite3"), tokens, [["lead", "worker"]])
            with make_server(relay, 0) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    url = f"http://127.0.0.1:{server.server_port}"
                    script = str(Path(__file__).resolve().parents[1] / "mcp_adapter.py")

                    @asynccontextmanager
                    async def session(peer):
                        params = StdioServerParameters(
                            command=sys.executable,
                            args=[script],
                            env={"RELAY_URL": url, "RELAY_TOKEN": tokens[peer]},
                        )
                        async with stdio_client(params) as (read, write):
                            async with ClientSession(read, write) as client:
                                await client.initialize()
                                yield client

                    async def call(client, name, arguments):
                        response = await client.call_tool(name, arguments)
                        self.assertFalse(response.isError, response.content)
                        return response.structuredContent

                    async with session("lead") as lead, session("worker") as worker, session("other") as other:
                        tools = await lead.list_tools()
                        self.assertEqual(
                            {t.name for t in tools.tools},
                            {"relay_get", "relay_inbox", "relay_send", "relay_result", "relay_history"},
                        )
                        payload = {"recipient": "worker", "key": "test-1", "text": "Synthetic request"}
                        submitted = await call(lead, "relay_send", payload)
                        task_id = submitted["id"]
                        self.assertEqual((await call(lead, "relay_send", payload))["id"], task_id)
                        self.assertEqual((await call(worker, "relay_inbox", {}))["tasks"][0]["id"], task_id)
                        self.assertEqual((await call(other, "relay_inbox", {}))["tasks"], [])
                        history = await call(lead, "relay_history", {})
                        self.assertEqual([x["id"] for x in history["tasks"]], [task_id])
                        unauthorized = await other.call_tool("relay_get", {"task_id": task_id})
                        self.assertTrue(unauthorized.isError)
                        self.assertIn("404", unauthorized.content[0].text)
                        bad_result = await lead.call_tool(
                            "relay_result", {"task_id": task_id, "result": "Unauthorized"}
                        )
                        self.assertTrue(bad_result.isError)
                        self.assertIn("403", bad_result.content[0].text)
                        await call(worker, "relay_result", {"task_id": task_id, "result": "Synthetic result"})
                        result = await call(lead, "relay_get", {"task_id": task_id})
                        self.assertEqual((result["status"], result["result"]), ("completed", "Synthetic result"))
                finally:
                    server.shutdown()
                    thread.join(timeout=2)
