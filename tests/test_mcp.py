"""Isolated MCP configuration and transport tests; no Java or 1C required."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import toolkit as t
import mcp


class MCPTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="1c-toolkit-mcp-")
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name).absolute()
        self.jar = self.home / "synthetic.jar"
        self.jar.write_bytes(b"Synthetic test fixture, not an executable JAR")
        self.args = argparse.Namespace(home=self.home, jar=self.jar,
                                       sha256=t.sha(self.jar.read_bytes()), apply=True,
                                       agent="claude-code")
        self.agents = t.load_agents()
        self.java = mock.patch.object(mcp.shutil, "which", return_value="synthetic-java")
        self.java.start()
        self.addCleanup(self.java.stop)
        self.output = contextlib.redirect_stdout(io.StringIO())
        self.output.__enter__()
        self.addCleanup(self.output.__exit__, None, None, None)

    def config(self, identifier="claude-code", data=None):
        agent = self.agents[identifier]
        config, state = mcp.paths(self.args, agent)
        if data is not None:
            config.parent.mkdir(parents=True, exist_ok=True)
            config.write_bytes(data)
        return agent, config, state

    def test_configure_never_executes_java_and_preserves_unrelated_entries(self):
        original = {"theme": "dark", "mcpServers": {"user-server": {"command": "keep-me"}}}
        agent, config, state = self.config(data=t.json_bytes(original))
        with mock.patch.object(mcp.subprocess, "Popen") as launch:
            mcp.configure(self.args, agent)
        launch.assert_not_called()
        actual = json.loads(config.read_bytes())
        self.assertEqual(actual["theme"], "dark")
        self.assertEqual(actual["mcpServers"]["user-server"], original["mcpServers"]["user-server"])
        self.assertEqual(actual["mcpServers"][mcp.SERVER]["args"], ["-jar", str(self.jar), "mcp"])
        self.assertEqual(json.loads(state.read_bytes())["jar_sha256"], self.args.sha256)

    def test_user_entry_collision_refused_without_mutation(self):
        original = t.json_bytes({"mcpServers": {mcp.SERVER: {"command": "user-owned"}}})
        agent, config, state = self.config(data=original)
        with self.assertRaises(t.ToolkitError):
            mcp.configure(self.args, agent)
        self.assertEqual(config.read_bytes(), original)
        self.assertFalse(state.exists())

    def test_modified_owned_entry_refused(self):
        agent, config, state = self.config()
        mcp.configure(self.args, agent)
        changed = json.loads(config.read_bytes())
        changed["mcpServers"][mcp.SERVER]["args"].append("user-change")
        config.write_bytes(t.json_bytes(changed))
        before = config.read_bytes()
        with self.assertRaises(t.ToolkitError):
            mcp.configure(self.args, agent, remove=True)
        self.assertEqual(config.read_bytes(), before)
        self.assertTrue(state.exists())

    def test_backup_preserves_exact_original_bytes(self):
        original = b'{\n  "unrelated": true\n}\n'
        agent, config, state = self.config(data=original)
        mcp.configure(self.args, agent)
        backups = list((state.parent / "mcp-backups").glob("transaction-*/config.original"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), original)

    def test_json_subset_of_yaml_can_merge_without_pyyaml(self):
        agent, config, state = self.config("hermes", t.json_bytes({"model": "synthetic", "mcp_servers": {"user": {"command": "preserve"}}}))
        mcp.configure(self.args, agent)
        actual = mcp.parse_config(config.read_bytes(), "yaml")
        self.assertEqual(actual["model"], "synthetic")
        self.assertEqual(actual["mcp_servers"]["user"]["command"], "preserve")
        self.assertIn(mcp.SERVER, actual["mcp_servers"])

    def test_opencode_nested_schema_preserves_other_config(self):
        agent, config, state = self.config("opencode", t.json_bytes({"mcp": {"servers": {"user": {"type": "local", "command": ["keep"]}}}, "theme": "x"}))
        mcp.configure(self.args, agent)
        actual = json.loads(config.read_bytes())
        self.assertEqual(actual["mcp"]["servers"]["user"]["command"], ["keep"])
        self.assertEqual(actual["mcp"]["servers"][mcp.SERVER]["command"][1:], ["-jar", str(self.jar), "mcp"])
        self.assertFalse(actual["mcp"]["servers"][mcp.SERVER]["disabled"])

    def test_toml_roundtrip_retains_unrelated_tables_and_comments(self):
        original = b'# retain my comment\nmodel = "synthetic"\n[mcp_servers.user]\ncommand = "keep"\n'
        agent, config, state = self.config("codex", original)
        mcp.configure(self.args, agent)
        parsed = tomllib.loads(config.read_text())
        self.assertEqual(parsed["model"], "synthetic")
        self.assertEqual(parsed["mcp_servers"]["user"]["command"], "keep")
        self.assertIn("# retain my comment", config.read_text())
        self.assertEqual(config.read_text().count(mcp.BEGIN), 1)
        mcp.configure(self.args, agent)
        self.assertEqual(config.read_text().count(mcp.BEGIN), 1)
        mcp.configure(self.args, agent, remove=True)
        self.assertEqual(tomllib.loads(config.read_text()), tomllib.loads(original.decode()))
        self.assertFalse(state.exists())

    def test_remove_clean_toml_configuration(self):
        agent, config, state = self.config("codex")
        mcp.configure(self.args, agent)
        mcp.configure(self.args, agent, remove=True)
        parsed = tomllib.loads(config.read_text()) if config.exists() else {}
        self.assertNotIn(mcp.SERVER, parsed.get("mcp_servers", {}))
        self.assertFalse(state.exists())

    def test_remove_json_retains_unrelated_server(self):
        agent, config, state = self.config(data=t.json_bytes({"mcpServers": {"user": {"command": "keep"}}}))
        mcp.configure(self.args, agent)
        mcp.configure(self.args, agent, remove=True)
        self.assertEqual(json.loads(config.read_bytes())["mcpServers"], {"user": {"command": "keep"}})
        self.assertFalse(state.exists())

    def test_remove_preserves_preexisting_empty_toml_server_table(self):
        agent, config, state = self.config("codex", b"[mcp_servers]\n")
        mcp.configure(self.args, agent)
        mcp.configure(self.args, agent, remove=True)
        self.assertEqual(tomllib.loads(config.read_text()), {"mcp_servers": {}})
        self.assertFalse(state.exists())

    def test_remove_cleans_ownership_when_entry_was_already_deleted(self):
        agent, config, state = self.config()
        mcp.configure(self.args, agent)
        content = json.loads(config.read_bytes())
        del content["mcpServers"][mcp.SERVER]
        config.write_bytes(t.json_bytes(content))
        mcp.configure(self.args, agent, remove=True)
        self.assertFalse(state.exists())
        self.assertEqual(json.loads(config.read_bytes()), content)

    def test_configure_preview_writes_nothing(self):
        agent, config, state = self.config()
        before = sorted(str(p.relative_to(self.home)) for p in self.home.rglob("*"))
        self.args.apply = False
        mcp.configure(self.args, agent)
        self.assertFalse(config.exists())
        self.assertFalse(state.exists())
        self.assertEqual(sorted(str(p.relative_to(self.home)) for p in self.home.rglob("*")), before)

    def test_hash_mismatch_refused_before_write(self):
        agent, config, state = self.config()
        self.args.sha256 = "0" * 64
        with self.assertRaises(t.ToolkitError):
            mcp.configure(self.args, agent)
        self.assertFalse(config.exists())
        self.assertFalse(state.exists())

    def test_changed_jar_refused_before_check_launch(self):
        agent, config, state = self.config()
        mcp.configure(self.args, agent)
        self.jar.write_bytes(b"changed fixture")
        with mock.patch.object(mcp, "handshake") as run, contextlib.redirect_stderr(io.StringIO()):
            result = mcp.main(["check", "--agent", "claude-code", "--home", str(self.home)])
        self.assertEqual(result, 1)
        run.assert_not_called()

    def test_explicit_reverification_updates_same_jar_path_digest(self):
        agent, config, state = self.config()
        mcp.configure(self.args, agent)
        original_config = config.read_bytes()
        self.jar.write_bytes(b"explicitly reviewed new synthetic fixture")
        self.args.sha256 = t.sha(self.jar.read_bytes())
        mcp.configure(self.args, agent)
        self.assertEqual(config.read_bytes(), original_config)
        self.assertEqual(json.loads(state.read_bytes())["jar_sha256"], self.args.sha256)

    def test_state_write_failure_restores_original_configuration(self):
        original = t.json_bytes({"user": "preserve"})
        agent, config, state = self.config(data=original)
        real_write = t.atomic_write
        calls = 0
        def failing_write(path, data):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("synthetic state write failure")
            return real_write(path, data)
        with mock.patch.object(t, "atomic_write", side_effect=failing_write):
            with self.assertRaises(OSError):
                mcp.configure(self.args, agent)
        self.assertEqual(config.read_bytes(), original)
        self.assertFalse(state.exists())

    def test_state_write_failure_preserves_existing_empty_config(self):
        agent, config, state = self.config(data=b"")
        real_write = t.atomic_write
        def failing_state(path, data):
            if path == state:
                raise OSError("synthetic state failure")
            return real_write(path, data)
        with mock.patch.object(t, "atomic_write", side_effect=failing_state):
            with self.assertRaises(OSError):
                mcp.configure(self.args, agent)
        self.assertTrue(config.exists())
        self.assertEqual(config.read_bytes(), b"")

    def test_update_failure_restores_existing_config_and_ownership(self):
        agent, config, state = self.config(data=t.json_bytes({"user": "preserve"}))
        mcp.configure(self.args, agent)
        original_config, original_state = config.read_bytes(), state.read_bytes()
        second_jar = self.home / "second-synthetic.jar"
        second_jar.write_bytes(b"a different explicitly reviewed fixture")
        self.args.jar = second_jar
        self.args.sha256 = t.sha(second_jar.read_bytes())
        real_write = t.atomic_write
        calls = 0
        def fail_second(path, data):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("synthetic update state failure")
            return real_write(path, data)
        with mock.patch.object(t, "atomic_write", side_effect=fail_second):
            with self.assertRaises(OSError):
                mcp.configure(self.args, agent)
        self.assertEqual(config.read_bytes(), original_config)
        self.assertEqual(state.read_bytes(), original_state)

    def test_non_mapping_config_roots_refused(self):
        for data in (b"[]", b'"text"', b"null", b"1"):
            with self.subTest(data=data):
                with self.assertRaises(t.ToolkitError):
                    mcp.parse_config(data, "json")

    def test_fake_stdio_handshake_lists_tools_without_tool_execution(self):
        server = '''import json,sys
for line in sys.stdin:
    message=json.loads(line)
    method=message.get("method")
    if method=="initialize":
        result={"protocolVersion":"2024-11-05","serverInfo":{"name":"synthetic","version":"1"},"capabilities":{"tools":{}}}
    elif method=="tools/list":
        result={"tools":[{"name":"synthetic_readonly","description":"fixture","inputSchema":{"type":"object"}}]}
    elif method=="notifications/initialized":
        continue
    else:
        raise SystemExit("Unexpected method: "+str(method))
    print(json.dumps({"jsonrpc":"2.0","id":message["id"],"result":result}),flush=True)
'''
        result = mcp.handshake([sys.executable, "-u", "-c", server], timeout=3)
        self.assertEqual(result["tools"], ["synthetic_readonly"])
        self.assertEqual(result["tool_execution"], "not-tested")

    def test_role_yaml_metadata_is_portable(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML optional locally; required in CI development checks")
        for agent_id in ("claude-code", "cursor", "opencode"):
            files, _ = t.role_files(self.agents[agent_id], self.home)
            self.assertEqual(len(files), 6)
            for data in files.values():
                front = data.decode().split("---", 2)[1]
                meta = yaml.safe_load(front)
                self.assertIsInstance(meta["description"], str)
                self.assertTrue(meta["name"].startswith("1c-toolkit-"))


if __name__ == "__main__":
    unittest.main()
