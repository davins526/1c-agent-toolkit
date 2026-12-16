"""Stage 1 engineering checks: full 81-skill catalog, opt-in gates, scopes, runtime, profiles."""
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("toolkit_stage1", ROOT / "scripts/toolkit.py")
t = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(t)

NEW_31 = {
    "cf-init", "cf-edit", "cfe-transfer", "support-edit",
    "db-cfe-admin", "db-create", "db-dump-cf", "db-dump-dt", "db-dump-xml", "db-list",
    "db-load-cf", "db-load-dt", "db-load-git", "db-load-xml", "db-repo", "db-run", "db-update",
    "epf-build", "epf-dump", "erf-build", "erf-dump",
    "form-remove", "meta-remove", "template-remove",
    "web-info", "web-publish", "web-stop", "web-test", "web-unpublish",
    "img-grid", "v8-xsd-fetch",
}


class SyntheticInstallerBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.home = self.root / "home"
        self.home.mkdir()
        self.cache = self.root / "cache"
        self.agents = [
            {"id": "hermes", "skills_dir": ".hermes/skills", "project_skills_dir": ".hermes/skills",
             "scopes": ["user", "project"], "status": "DOCUMENTED", "source_url": "https://example.test",
             "version_command": None, "subagents_dir": None},
            {"id": "claude-code", "skills_dir": ".claude/skills", "project_skills_dir": ".claude/skills",
             "scopes": ["user", "project"], "status": "DOCUMENTED", "source_url": "https://example.test",
             "version_command": None, "subagents_dir": None},
            {"id": "opencode", "skills_dir": ".config/opencode/skills", "project_skills_dir": ".opencode/skills",
             "scopes": ["user", "project"], "status": "DOCUMENTED", "source_url": "https://example.test",
             "version_command": None, "subagents_dir": None},
        ]
        self.write_json("adapters/registry.json", {"agents": self.agents})
        self.files = {
            "LICENSE": b"MIT Copyright synthetic author\n",
            ".agents/skills/demo/SKILL.md": (
                b"---\nname: demo\ndescription: Synthetic task\nallowed-tools:\n  - Bash\n---\n\n"
                b"python \".agents/skills/demo/scripts/check.py\"\n"),
            ".agents/skills/demo/scripts/check.py": b"print('synthetic')\n",
            ".agents/skills/demo/scripts/check.ps1": b"Write-Output 'synthetic'\n",
            ".agents/skills/dbdemo/SKILL.md": b"---\nname: dbdemo\ndescription: Database demo\n---\n\nRead only.\n",
        }
        self.component = {
            "id": "cc-1c-skills", "repository": "example/upstream", "commit": "a" * 40,
            "license": "MIT", "license_path": "LICENSE", "skills_root": ".agents/skills",
            "files": [{"path": name, "git_blob_sha": t.git_sha(data), "size": len(data)}
                      for name, data in self.files.items()],
        }
        self.tool_files = {
            "LICENSE": b"MIT tooling license\n",
            "hooks/hooks.json": b'{"hooks":{}}\n',
            "hooks/support-guard.mjs": b"export const ok = true;\n",
            "hooks/opencode/index.js": b"export default {};\n",
            "hooks/opencode/adapter.mjs": b"export default {};\n",
            "scripts/switch.py": b"print('switch')\n",
            "scripts/switch-to-python.py": b"print('py')\n",
            "scripts/switch-to-powershell.py": b"print('ps')\n",
            ".v8-project.example.json": b'{"databases":[]}\n',
            "requirements.txt": b"lxml>=4.9.0\n",
            "docs/web-guide.md": b"# Web guide\n",
        }
        self.tool_component = {
            "id": "cc-1c-skills-tooling", "repository": "example/upstream", "commit": "b" * 40,
            "license": "MIT", "license_path": "LICENSE", "skills_root": "hooks",
            "files": [{"path": name, "git_blob_sha": t.git_sha(data), "size": len(data)}
                      for name, data in self.tool_files.items()],
        }
        self.write_json("catalog/dependency-lock.json", {"version": 1, "components": [self.component, self.tool_component]})
        skills = [
            {"id": "demo", "path": ".agents/skills/demo", "category": "testing", "tags": ["testing"],
             "status": "beta", "dependencies": [], "supported_agents": ["hermes", "claude-code", "opencode"],
             "capabilities": []},
            {"id": "dbdemo", "path": ".agents/skills/dbdemo", "category": "database", "tags": ["database"],
             "status": "beta", "dependencies": [], "supported_agents": ["hermes", "claude-code", "opencode"],
             "capabilities": ["database"]},
        ]
        self.write_json("catalog/skills.json", {"schema_version": "1.0.0", "skills": skills})
        self.write_json("catalog/profiles.json", {"profiles": {
            "developer": {"skills": ["demo"]},
            "database": {"skills": ["dbdemo"]},
        }})
        for component, files in ((self.component, self.files), (self.tool_component, self.tool_files)):
            for name, data in files.items():
                target = self.cache / component["id"] / component["commit"] / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        self.root_patch = patch.object(t, "ROOT", self.repo)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def write_json(self, relative, data):
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def run_command(self, *arguments, home=None):
        out, err = io.StringIO(), io.StringIO()
        command = list(arguments) or ["install"]
        if "--agent" not in command:
            command[1:1] = ["--agent", "hermes"]
        home = home or self.home
        if "--home" not in command and "--project-dir" not in command:
            command += ["--home", str(home)]
        command += ["--cache", str(self.cache), "--offline"]
        with redirect_stdout(out), redirect_stderr(err):
            code = t.main(command)
        return code, out.getvalue(), err.getvalue()


class CapabilityAndScopeTests(SyntheticInstallerBase):
    def test_gated_skill_requires_explicit_allow(self):
        code, out, err = self.run_command("install", "--profile", "database")
        self.assertEqual(code, 1)
        self.assertIn("explicit opt-in", err)
        self.assertFalse((self.home / ".hermes/skills/dbdemo").exists())
        code, out, err = self.run_command("install", "--profile", "database", "--dry-run")
        self.assertEqual(code, 1)
        code, out, err = self.run_command("install", "--profile", "database", "--allow", "database")
        self.assertEqual(code, 0, err)
        self.assertTrue((self.home / ".hermes/skills/dbdemo/SKILL.md").is_file())

    def test_project_scope_and_hooks_extra_lifecycle(self):
        project = self.root / "project"
        project.mkdir()
        code, out, err = self.run_command("install", "--agent", "claude-code", "--scope", "project",
                                          "--project-dir", str(project), "--with-hooks", "--with-upstream-tools")
        self.assertEqual(code, 0, err)
        skills = project / ".claude/skills/demo"
        self.assertTrue((skills / "SKILL.md").is_file())
        self.assertTrue((project / ".claude/hooks/support-guard.mjs").is_file())
        self.assertTrue((project / ".claude/hooks/UPSTREAM-LICENSE").is_file())
        self.assertFalse((project / ".1c-agent-toolkit/upstream/switch.py").exists())
        self.assertTrue((project / ".1c-agent-toolkit/upstream/v8-project.example.json").is_file())
        manifest = project / ".1c-agent-toolkit/claude-code/manifest.json"
        self.assertTrue(manifest.is_file())
        state = json.loads(manifest.read_text(encoding="utf-8"))
        self.assertEqual(state["scope"], "project")
        self.assertEqual(sorted(state["extras"]), [".1c-agent-toolkit/upstream", ".claude/hooks"])
        code, out, err = self.run_command("verify", "--agent", "claude-code", "--scope", "project",
                                          "--project-dir", str(project))
        self.assertEqual(code, 0, err)
        code, out, err = self.run_command("uninstall", "--agent", "claude-code", "--scope", "project",
                                          "--project-dir", str(project))
        self.assertEqual(code, 0, err)
        self.assertFalse((skills / "SKILL.md").exists())
        self.assertFalse((project / ".claude/hooks/support-guard.mjs").exists())
        self.assertFalse((project / ".1c-agent-toolkit/upstream/switch.py").exists())

    def test_opencode_hooks_layout(self):
        project = self.root / "project2"
        project.mkdir()
        code, out, err = self.run_command("install", "--agent", "opencode", "--scope", "project",
                                          "--project-dir", str(project), "--with-hooks")
        self.assertEqual(code, 0, err)
        self.assertTrue((project / ".opencode/skills/demo/SKILL.md").is_file())
        plugin = project / ".opencode/plugins/cc-1c-skills-hooks"
        self.assertTrue((plugin / "index.js").is_file())
        self.assertTrue((plugin / "hooks/support-guard.mjs").is_file())

    def test_powershell_runtime_rewrites_only_twin_scripts(self):
        with patch.object(t.shutil, "which", side_effect=lambda name: r"C:\pwsh.exe" if name == "powershell" else None):
            code, out, err = self.run_command("install", "--runtime", "powershell")
        self.assertEqual(code, 0, err)
        skill = self.home / ".hermes/skills/demo"
        self.assertTrue((skill / "scripts/check.ps1").is_file())
        self.assertFalse((skill / "scripts/check.py").exists())
        text = (skill / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("powershell.exe -NoProfile -File", text)
        self.assertIn("check.ps1", text)
        self.assertNotIn("check.py\"", text)

    def test_hermes_profiles_have_isolated_manifests(self):
        profiles = self.home / "profiles"
        for name in ("alpha", "beta"):
            (profiles / name / "skills").mkdir(parents=True)
        env = dict(os.environ)
        env["HERMES_HOME"] = str(profiles / "alpha")
        with patch.dict(os.environ, env, clear=False):
            code, out, err = self.run_command("install", "--agent", "hermes", "--hermes-profile", "alpha")
            self.assertEqual(code, 0, err)
            code, out, err = self.run_command("install", "--agent", "hermes", "--hermes-profile", "beta")
            self.assertEqual(code, 0, err)
        self.assertTrue((profiles / "alpha/skills/demo/SKILL.md").is_file())
        self.assertTrue((profiles / "beta/skills/demo/SKILL.md").is_file())
        manifests = sorted((self.home / ".local/share/1c-agent-toolkit/hermes/instances").glob("*/manifest.json"))
        self.assertEqual(len(manifests), 2)
        with patch.dict(os.environ, env, clear=False):
            code, out, err = self.run_command("verify", "--agent", "hermes", "--hermes-profile", "alpha")
            self.assertEqual(code, 0, err)
        self.assertEqual(code, 0)

    def test_diagnose_and_install_deps_plan_are_read_only(self):
        with patch.object(t, "find_1c", return_value={"available": False, "executables": [], "versions": [], "v8path_env": False}), \
             patch.object(t, "_tool_status", return_value={"available": False, "path": None, "version": None}):
            code, out, err = self.run_command("diagnose", "--agent", "hermes")
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        for key in ("python", "powershell", "node", "npm", "platform_1c", "playwright", "python_packages"):
            self.assertIn(key, report)
        code, out, err = self.run_command("install-deps", "--agent", "hermes")
        self.assertEqual(code, 0, err)
        plan = json.loads(out)["plan"]
        self.assertFalse(plan["apply"])
        self.assertFalse(plan["network_required"])

    def test_interactive_answers_set_agent_profile_runtime_scope(self):
        with patch.object(t.sys, "stdin", io.StringIO("hermes\ndeveloper\npython\nuser\n\n\n")):
            code, out, err = self.run_command("install", "--interactive")
        self.assertEqual(code, 0, err)
        self.assertTrue((self.home / ".hermes/skills/demo/SKILL.md").is_file())


class RealCatalogContractTests(unittest.TestCase):
    def test_full_81_id_set_matches_lock_and_spec(self):
        lock = json.loads((ROOT / "catalog/dependency-lock.json").read_text(encoding="utf-8"))
        primary = next(c for c in lock["components"] if c["id"] == "cc-1c-skills")
        prefix = primary["skills_root"] + "/"
        lock_ids = {f["path"][len(prefix):].split("/", 1)[0] for f in primary["files"]
                    if f["path"].startswith(prefix) and "/" in f["path"][len(prefix):]}
        skills = json.loads((ROOT / "catalog/skills.json").read_text(encoding="utf-8"))["skills"]
        catalog_ids = {s["id"] for s in skills}
        self.assertEqual(len(catalog_ids), 81)
        self.assertEqual(lock_ids, catalog_ids)
        self.assertTrue(NEW_31 <= catalog_ids)
        self.assertEqual(primary["commit"], "052f5bb18f7120f033f2f302fd4ddb5945db3edb")
        self.assertEqual(len({s["id"] for s in skills}), 81)
        for identifier in NEW_31:
            record = next(s for s in skills if s["id"] == identifier)
            self.assertIn("capabilities", record)
            self.assertEqual(record["source_url"].split("/")[-1], identifier)

    def test_capabilities_cover_requested_opt_in_groups(self):
        skills = {s["id"]: s for s in json.loads((ROOT / "catalog/skills.json").read_text(encoding="utf-8"))["skills"]}
        self.assertEqual({s["id"] for s in skills.values() if "build" in s.get("capabilities", [])},
                         {"epf-build", "epf-dump", "erf-build", "erf-dump"})
        for name in ("db-create", "db-load-xml", "db-update"):
            self.assertIn("database", skills[name]["capabilities"])
        self.assertIn("web-testing", skills["web-test"]["capabilities"])
        for name in ("support-edit", "db-cfe-admin", "db-repo", "web-publish", "web-stop", "web-unpublish"):
            self.assertIn("admin", skills[name]["capabilities"])
        profiles = json.loads((ROOT / "catalog/profiles.json").read_text(encoding="utf-8"))["profiles"]
        self.assertEqual(set(profiles["full"]["skills"]), set(skills))
        old = set(skills) - NEW_31
        self.assertEqual(total_old := set().union(*(set(profiles[name]["skills"]) for name in
                         ("minimal", "developer", "analyst", "architect", "tester", "integration", "devops", "housing"))),
                         old)
        self.assertEqual(len(profiles["developer"]["skills"]), 45)

    def test_adapter_matrix_and_universal_format(self):
        registry = json.loads((ROOT / "adapters/registry.json").read_text(encoding="utf-8"))
        agents = {a["id"]: a for a in registry["agents"]}
        self.assertEqual(len(agents), 15)
        for required in ("hermes", "codex", "claude-code", "cursor", "github-copilot", "opencode",
                         "gemini-cli", "deepseek-harness", "augment", "cline", "kilo-code", "kiro",
                         "roo-code", "windsurf", "yandex-code-assistant"):
            self.assertIn(required, agents)
        for agent in agents.values():
            self.assertIn(agent["status"], {"VERIFIED", "DOCUMENTED", "FALLBACK", "UNSUPPORTED"})
            self.assertTrue(agent["project_skills_dir"])
            self.assertTrue(agent["source_url"].startswith("https://"))
        formats = {f["id"]: f for f in registry["formats"]}
        self.assertIn("agent-skills", formats)
        self.assertNotIn("agent-skills", agents)

    def test_existing_50_profiles_unchanged_membership(self):
        skills = {s["id"] for s in json.loads((ROOT / "catalog/skills.json").read_text(encoding="utf-8"))["skills"]}
        profiles = json.loads((ROOT / "catalog/profiles.json").read_text(encoding="utf-8"))["profiles"]
        old = skills - NEW_31
        self.assertEqual(len(old), 50)
        for name in ("minimal", "developer", "analyst", "architect", "tester", "integration", "devops", "housing"):
            self.assertFalse(set(profiles[name]["skills"]) & NEW_31, name)
        self.assertEqual(len(profiles["developer"]["skills"]), 45)

    def test_lock_includes_runtime_assets_for_new_skills(self):
        lock = json.loads((ROOT / "catalog/dependency-lock.json").read_text(encoding="utf-8"))
        primary = next(c for c in lock["components"] if c["id"] == "cc-1c-skills")
        paths = {f["path"] for f in primary["files"]}
        self.assertIn(".agents/skills/web-test/scripts/package.json", paths)
        self.assertIn(".agents/skills/web-test/scripts/run.mjs", paths)
        self.assertIn(".agents/skills/db-list/SKILL.md", paths)
        self.assertIn(".agents/skills/erf-build/SKILL.md", paths)
        self.assertIn(".agents/skills/cf-edit/scripts/cf-edit.ps1", paths)
        self.assertIn(".agents/skills/cf-edit/scripts/cf-edit.py", paths)
        tooling = next(c for c in lock["components"] if c["id"] == "cc-1c-skills-tooling")
        self.assertTrue(any(f["path"] == "scripts/switch.py" for f in tooling["files"]))
        self.assertTrue(any(f["path"].startswith("hooks/") for f in tooling["files"]))


if __name__ == "__main__":
    unittest.main()
