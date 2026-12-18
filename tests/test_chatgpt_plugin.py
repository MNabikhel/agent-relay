import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from client import Client
from mcp_adapter import make_adapter
from package_chatgpt_plugin import package


class PluginPackaging(unittest.TestCase):
    def test_package_contains_only_the_manifest_mapping_instructions_and_license(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "test.zip"
            app_id = "plugin_asdk_app_" + "1" * 32
            package(path, app_id)
            with ZipFile(path) as z:
                self.assertEqual(set(z.namelist()), {
                    "plugin.json", ".app.json", "skills/agent-relay-handoff/SKILL.md", "LICENSE",
                })
                self.assertEqual(json.loads(z.read(".app.json"))["apps"]["agent-relay"]["id"], app_id)
                self.assertEqual(json.loads(z.read("plugin.json"))["extensions"]["com.openai"]["apps"], "./.app.json")
                self.assertIsNone(z.testzip())
            with self.assertRaises(FileExistsError):
                package(path, app_id)

    def test_rejects_urls_keys_and_bad_ids(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "test.zip"
            for v in ["https://example.test", "sk-dummy", "plugin_asdk_app_short"]:
                with self.subTest(v=v), self.assertRaises(ValueError):
                    package(path, v)
            self.assertFalse(path.exists())


class PluginMcp(unittest.IsolatedAsyncioTestCase):
    async def test_read_only_discovery_hides_mutation_tools(self):
        client = Client("http://127.0.0.1:8765", "a" * 43)
        tools = await make_adapter(client, write_enabled=False).list_tools()
        self.assertEqual({t.name for t in tools}, {"relay_inbox", "relay_get", "relay_history"})
        self.assertTrue(all(t.annotations.readOnlyHint for t in tools))
