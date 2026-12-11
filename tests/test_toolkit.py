import argparse
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("toolkit", Path(__file__).resolve().parents[1] / "scripts/toolkit.py")
t = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(t)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.home = self.root / "home with spaces"
        self.cache = self.root / "cache"
        self.home.mkdir()
        self.agent = {"id": "hermes", "skills_dir": ".hermes/skills", "version_command": None, "subagents_dir": None}
        self.write("adapters/registry.json", {"agents": [self.agent]})
        (self.repo / "AGENTS.md").write_text("Shared safety rules", encoding="utf-8")
        self.files = {
            "LICENSE": b"MIT Copyright synthetic author\n",
            ".agents/skills/demo/SKILL.md": b"---\nname: demo\ndescription: Synthetic task\nallowed-tools:\n  - Bash\n---\n\npython \".agents/skills/demo/scripts/check.py\"\n",
            ".agents/skills/demo/scripts/check.py": b"print('synthetic')\n",
            ".agents/skills/second/SKILL.md": b"---\nname: second\ndescription: Second synthetic task\n---\n\nRead only.\n",
        }
        self.component = {"id": "cc-1c-skills", "repository": "example/upstream", "commit": "a" * 40,
                          "license": "MIT", "license_path": "LICENSE", "skills_root": ".agents/skills",
                          "files": [{"path": name, "git_blob_sha": t.git_sha(data), "size": len(data)}
                                    for name, data in self.files.items()]}
        self.write("catalog/dependency-lock.json", {"version": 1, "components": [self.component]})
        skills = [{"id": name, "path": f".agents/skills/{name}", "category": "testing", "tags": ["testing"],
                   "status": "beta", "dependencies": [], "supported_agents": ["hermes"]}
                  for name in ("demo", "second")]
        self.write("catalog/skills.json", {"skills": skills})
        self.write("catalog/profiles.json", {"profiles": {"developer": {"skills": ["demo"]},
                                                          "tester": {"skills": ["second"]}}})
        for name, data in self.files.items():
            p = self.cache / "cc-1c-skills" / ("a" * 40) / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        self.root_patch = patch.object(t, "ROOT", self.repo)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def write(self, relative, data):
        p = self.repo / relative
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data), encoding="utf-8")

    def run_command(self, command="install", *args):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return t.main([command, "--agent", "hermes", "--home", str(self.home),
                           "--cache", str(self.cache), "--offline", *args])

    def installed(self, name="demo"):
        return self.home / f".hermes/skills/{name}/SKILL.md"

    def test_clean_install_and_verify(self):
        self.assertEqual(self.run_command(), 0)
        self.assertIn(self.home.as_posix(), self.installed().read_text())
        self.assertNotIn("allowed-tools", self.installed().read_text())
        self.assertTrue((self.installed().parent / "UPSTREAM-LICENSE").is_file())
        self.assertEqual(self.run_command("verify"), 0)

    def test_repeated_install_is_idempotent(self):
        self.assertEqual(self.run_command(), 0)
        before = self.installed().stat().st_mtime_ns
        self.assertEqual(self.run_command(), 0)
        self.assertEqual(before, self.installed().stat().st_mtime_ns)

    def test_profile_and_individual_selection(self):
        self.assertEqual(self.run_command("install", "--profile", "tester"), 0)
        self.assertTrue(self.installed("second").exists())
        self.assertFalse(self.installed().exists())
        self.assertEqual(self.run_command("install", "--skill", "demo"), 0)

    def test_update_preserves_selection_and_prunes_obsolete_owned_files(self):
        self.assertEqual(self.run_command("install", "--profile", "tester"), 0)
        p = self.home / ".hermes/skills/second/old.txt"
        p.write_bytes(b"old")
        manifest = t.state_path(self.home, self.agent)
        state = t.read_json(manifest)
        state["files"][".hermes/skills/second/old.txt"] = {"sha256": t.sha(b"old")}
        manifest.write_bytes(t.json_bytes(state))
        self.assertEqual(self.run_command("update"), 0)
        self.assertFalse(p.exists())
        self.assertFalse(self.installed().exists())

    def test_foreign_file_collision_refuses_before_any_writes(self):
        self.installed().parent.mkdir(parents=True)
        self.installed().write_text("user")
        self.assertEqual(self.run_command(), 1)
        self.assertEqual(self.installed().read_text(), "user")
        self.assertFalse(t.state_path(self.home, self.agent).exists())

    def test_explicit_replace_saves_original_backup(self):
        self.installed().parent.mkdir(parents=True)
        self.installed().write_text("user")
        self.assertEqual(self.run_command("install", "--replace-local"), 0)
        backups = list((t.state_path(self.home, self.agent).parent / "backups").rglob("SKILL.md"))
        self.assertTrue(any(p.read_text() == "user" for p in backups))

    def test_modified_owned_file_preserved_on_uninstall(self):
        self.assertEqual(self.run_command(), 0)
        self.installed().write_text("local edits")
        self.assertEqual(self.run_command("uninstall"), 1)
        self.assertEqual(self.installed().read_text(), "local edits")

    def test_uninstall_preserves_foreign_files(self):
        self.assertEqual(self.run_command(), 0)
        foreign = self.home / ".hermes/skills/foreign/SKILL.md"
        foreign.parent.mkdir()
        foreign.write_text("mine")
        self.assertEqual(self.run_command("uninstall"), 0)
        self.assertFalse(self.installed().exists())
        self.assertEqual(foreign.read_text(), "mine")

    def test_offline_missing_dependency_and_corrupt_cache(self):
        source = self.cache / "cc-1c-skills" / ("a" * 40) / "LICENSE"
        source.unlink()
        self.assertEqual(self.run_command(), 1)
        self.assertFalse(self.installed().exists())
        source.write_bytes(b"wrong")
        self.assertEqual(self.run_command(), 1)

    def test_corrupt_state_refuses_changes(self):
        manifest = t.state_path(self.home, self.agent)
        manifest.parent.mkdir(parents=True)
        manifest.write_text("not JSON")
        self.assertEqual(self.run_command(), 1)
        self.assertFalse(self.installed().exists())

    def test_stale_install_lock_refuses_without_touching_skill_files(self):
        lock = t.state_path(self.home, self.agent).parent / "install.lock"
        lock.parent.mkdir(parents=True)
        lock.write_text("99999999", encoding="ascii")
        self.assertEqual(self.run_command(), 1)
        self.assertEqual(lock.read_text(), "99999999")
        self.assertFalse(self.installed().exists())

    def test_unsupported_agent_skill_selection_refused(self):
        skills = t.read_json(self.repo / "catalog/skills.json")
        skills["skills"][0]["supported_agents"] = ["different-agent"]
        self.write("catalog/skills.json", skills)
        self.assertEqual(self.run_command(), 1)
        self.assertFalse(self.installed().exists())

    def test_missing_skill_file_refused_even_if_source_directory_exists(self):
        missing = ".agents/skills/demo/SKILL.md"
        self.component["files"] = [f for f in self.component["files"] if f["path"] != missing]
        self.write("catalog/dependency-lock.json", {"components": [self.component]})
        (self.cache / "cc-1c-skills" / ("a" * 40) / missing).unlink()
        self.assertEqual(self.run_command(), 1)
        self.assertFalse(self.installed().exists())

    def test_unlocked_cached_skill_file_cannot_satisfy_source_requirement(self):
        missing = ".agents/skills/demo/SKILL.md"
        self.component["files"] = [f for f in self.component["files"] if f["path"] != missing]
        self.write("catalog/dependency-lock.json", {"components": [self.component]})
        # The old cache still has this file, but it has no hash in the new lock.
        self.assertEqual(self.run_command(), 1)
        self.assertFalse(self.installed().exists())

    def test_manifest_traversal_refuses_changes(self):
        manifest = t.state_path(self.home, self.agent)
        manifest.parent.mkdir(parents=True)
        manifest.write_bytes(t.json_bytes({"schema_version": 1, "agent": "hermes",
            "files": {".hermes/skills/../../outside": {"sha256": "a" * 64}}}))
        self.assertEqual(self.run_command("uninstall"), 1)

    def test_dry_run_does_not_write_or_download(self):
        with patch.object(t.urllib.request, "urlopen", side_effect=AssertionError("network")):
            self.assertEqual(self.run_command("install", "--dry-run"), 0)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_transaction_rolls_back_on_write_failure(self):
        real = t.atomic_write
        count = 0
        def failure(path, data):
            nonlocal count
            count += 1
            if count == 2:
                raise PermissionError("synthetic write denied")
            return real(path, data)
        with patch.object(t, "atomic_write", side_effect=failure):
            self.assertEqual(self.run_command(), 1)
        self.assertFalse(self.installed().exists())
        self.assertFalse(t.state_path(self.home, self.agent).exists())

    def test_invalid_name_and_case_duplicate_lock(self):
        for name in ("../escape", "/root", "C:/escape", "nul", "trailing.", "a\\b"):
            with self.assertRaises(t.ToolkitError):
                t.safe_relative(name)
        self.component["files"].append({"path": "license", "git_blob_sha": "a" * 40})
        self.write("catalog/dependency-lock.json", {"components": [self.component]})
        self.assertEqual(self.run_command(), 1)

    def test_unknown_skill_and_ambiguous_auto(self):
        self.assertEqual(self.run_command("install", "--skill", "missing"), 1)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(t.main(["install", "--home", str(self.home), "--offline"]), 1)

    def test_role_toml_syntax(self):
        import tomllib
        for role in ("developer", "architect", "reviewer", "tester", "devops", "analyst"):
            p = self.repo / f"agents/{role}/AGENT.md"
            p.parent.mkdir(parents=True)
            p.write_text("Task\n\"quoted\"\\path", encoding="utf-8")
        files, _ = t.role_files({"id": "codex", "subagents_dir": ".codex/agents"}, self.home)
        self.assertEqual(len(files), 6)
        for data in files.values():
            self.assertIn("developer_instructions", tomllib.loads(data.decode()))


if __name__ == "__main__":
    unittest.main()
