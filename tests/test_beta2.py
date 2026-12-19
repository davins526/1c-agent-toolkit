"""Stage 1 beta.2 regression tests: CLI policy, tooling, dependencies, deps install, minor fixes."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".toolkit/sources"
SPEC = importlib.util.spec_from_file_location("toolkit", ROOT / "scripts/toolkit.py")
t = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(t)


def toolkit_run(home, *args, project=None, offline=True):
    cmd = [sys.executable, str(ROOT / "scripts/toolkit.py"), *args]
    if project is None:
        cmd += ["--home", str(home)]
    if offline:
        cmd += ["--offline", "--cache", str(CACHE)]
    env = dict(os.environ)
    env.pop("HERMES_HOME", None)
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


class CliPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.work = Path(cls.tmp.name)
        cls.home = cls.work / "home"
        result = toolkit_run(cls.home, "install", "--agent", "hermes", "--skill", "db-dump-xml",
                             "--skill", "db-load-xml", "--skill", "db-run", "--skill", "web-publish",
                             "--allow", "database,admin")
        assert result.returncode == 0, result.stderr
        cls.skills = cls.home / ".hermes/skills"
        spec = importlib.util.spec_from_file_location(
            "cli_policy", cls.skills / "db-dump-xml/scripts/_toolkit_policy.py")
        cls.policy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.policy)
        cls.project = cls.work / "project"
        cls.project.mkdir()
        cls.base = cls.work / "ib_test"
        cls.prod = cls.work / "ib_prod"
        (cls.prod).mkdir()
        (cls.prod / "1Cv8.1CD").write_bytes(b"fake")
        cls.write_registry({
            "test": {"id": "test", "environment": "test", "confirmed_test_copy": True,
                     "read_only": False, "allow_code": False, "path": str(cls.base)},
            "prod": {"id": "prod", "environment": "production", "confirmed_test_copy": False,
                     "read_only": True, "path": str(cls.prod)},
        })

    def setUp(self):
        self.write_registry({
            "test": {"id": "test", "environment": "test", "confirmed_test_copy": True,
                     "read_only": False, "allow_code": False, "path": str(self.base)},
            "prod": {"id": "prod", "environment": "production", "confirmed_test_copy": False,
                     "read_only": True, "path": str(self.prod)},
        })

    @classmethod
    def write_registry(cls, entries):
        data = {"v8path": "", "databases": list(entries.values())}
        (cls.project / ".v8-project.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def check(self, script, args, cwd=None):
        return self.policy.check_policy(script, args, cwd=str(cwd or self.project))

    @unittest.skipUnless(os.name == "nt", "Windows path aliases")
    def test_short_path_and_missing_leaf_are_not_links(self):
        import ctypes
        base = self.work / "long toolkit directory"
        base.mkdir()
        buf = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetShortPathNameW(str(base), buf, len(buf))
        self.assertTrue(0 < size < len(buf))
        canonical = self.policy._canonical
        for suffix in ("", "not-created"):
            wanted = canonical(str(base / suffix), str(self.work))
            actual = canonical(str(Path(buf.value) / suffix), str(self.work))
            self.assertFalse(actual[2])
            self.assertEqual(wanted[1], actual[1])

    @unittest.skipUnless(os.name == "nt", "Windows reparse attributes")
    def test_reparse_attribute_on_existing_parent_is_denied(self):
        from types import SimpleNamespace
        import stat
        original = Path.lstat
        def inspect(path):
            if path == self.prod:
                return SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return original(path)
        with patch.object(Path, "lstat", inspect), self.assertRaisesRegex(self.policy.PolicyDenied, "linked"):
            self.policy._canonical(str(self.prod / "missing"), str(self.work))

    @unittest.skipUnless(os.name == "nt", "Windows junction")
    def test_junction_parent_is_denied(self):
        import _winapi
        link = self.work / "linked-parent"
        try:
            _winapi.CreateJunction(str(self.prod), str(link))
        except PermissionError:
            # Sandboxed Windows may forbid creating reparse points.
            self.skipTest("Windows denied junction creation")
        try:
            with self.assertRaisesRegex(self.policy.PolicyDenied, "linked"):
                self.policy._canonical(str(link / "missing"), str(self.work))
        finally:
            link.rmdir()

    def test_production_and_unconfirmed_are_denied_by_default(self):
        with self.assertRaisesRegex(self.policy.PolicyDenied, "production"):
            self.check("db-dump-xml.py", ["-InfoBasePath", str(self.prod)])
        self.write_registry({
            "test": {"id": "test", "environment": "test", "confirmed_test_copy": False,
                     "read_only": False, "path": str(self.base)}})
        with self.assertRaisesRegex(self.policy.PolicyDenied, "confirmed_test_copy"):
            self.check("db-dump-xml.py", ["-InfoBasePath", str(self.base)])
        self.write_registry({
            "test": {"id": "test", "environment": "test", "confirmed_test_copy": True,
                     "read_only": False, "allow_code": False, "path": str(self.base)},
            "prod": {"id": "prod", "environment": "production", "confirmed_test_copy": False,
                     "read_only": True, "path": str(self.prod)}})

    def test_unknown_and_alternative_paths_denied(self):
        with self.assertRaisesRegex(self.policy.PolicyDenied, "not registered"):
            self.check("db-dump-xml.py", ["-InfoBasePath", str(self.work / "other")])
        with self.assertRaisesRegex(self.policy.PolicyDenied, "production"):
            self.check("db-dump-xml.py", ["-InfoBasePath", str(self.prod)])
        with self.assertRaisesRegex(self.policy.PolicyDenied, "not registered"):
            self.check("db-dump-xml.py", ["-InfoBasePath", str(self.prod) + "-alias"])

    def test_launch_overrides_and_credentials_args_denied(self):
        with self.assertRaisesRegex(self.policy.PolicyDenied, "AdditionalV8Arguments"):
            self.check("db-dump-xml.py", ["-InfoBasePath", str(self.base), "-AdditionalV8Arguments", "/F x"])
        with self.assertRaisesRegex(self.policy.PolicyDenied, "AdditionalIbcmdArguments"):
            self.check("db-dump-xml.py", ["-InfoBasePath", str(self.base), "-AdditionalIbcmdArguments", "--password=x"])
        with self.assertRaisesRegex(self.policy.PolicyDenied, "credentials"):
            self.check("db-dump-xml.py", ["-InfoBasePath", str(self.base), "-Password", "plain"])

    def test_read_only_and_operations(self):
        self.write_registry({
            "test": {"id": "test", "environment": "test", "confirmed_test_copy": True,
                     "read_only": True, "allow_code": False, "path": str(self.base)}})
        self.assertTrue(self.check("db-dump-xml.py", ["-InfoBasePath", str(self.base)])["allowed"])
        with self.assertRaisesRegex(self.policy.PolicyDenied, "read_only|explicitly"):
            self.check("db-load-xml.py", ["-InfoBasePath", str(self.base)])
        self.write_registry({
            "test": {"id": "test", "environment": "test", "confirmed_test_copy": True,
                     "read_only": False, "allow_code": False, "path": str(self.base)}})
        self.assertTrue(self.check("db-load-xml.py", ["-InfoBasePath", str(self.base)])["allowed"])
        with self.assertRaisesRegex(self.policy.PolicyDenied, "allow_code"):
            self.check("db-run.py", ["-InfoBasePath", str(self.base)])
        self.write_registry({
            "test": {"id": "test", "environment": "test", "confirmed_test_copy": True,
                     "read_only": False, "allow_code": True, "path": str(self.base),
                     "allowed_capabilities": ["database"]}})
        self.assertTrue(self.check("db-run.py", ["-InfoBasePath", str(self.base)])["allowed"])
        with self.assertRaisesRegex(self.policy.PolicyDenied, "capability"):
            self.check("db-cfe-admin.py", ["-InfoBasePath", str(self.base), "-Command", "list"])
        self.write_registry({
            "test": {"id": "test", "environment": "test", "confirmed_test_copy": True,
                     "read_only": False, "allow_code": False, "path": str(self.base)}})

    def test_password_requires_secure_command_line(self):
        self.write_registry({
            "test": {"id": "test", "environment": "test", "confirmed_test_copy": True,
                     "read_only": False, "password": "secret://vault/db", "path": str(self.base)}})
        with self.assertRaisesRegex(self.policy.PolicyDenied, "secureCommandLine"):
            self.check("db-dump-xml.py", ["-InfoBasePath", str(self.base)])
        self.write_registry({
            "test": {"id": "test", "environment": "test", "confirmed_test_copy": True,
                     "read_only": False, "password": "secret://vault/db", "secureCommandLine": True,
                     "path": str(self.base)}})
        self.assertTrue(self.check("db-dump-xml.py", ["-InfoBasePath", str(self.base)])["allowed"])
        self.write_registry({
            "test": {"id": "test", "environment": "test", "confirmed_test_copy": True,
                     "read_only": False, "allow_code": False, "path": str(self.base)}})

    def test_installed_script_denies_before_1c_and_diagnose_reports_isolation(self):
        script = self.skills / "db-dump-xml/scripts/db-dump-xml.py"
        result = subprocess.run([sys.executable, str(script), "-InfoBasePath", str(self.prod),
                                 "-ConfigDir", str(self.work / "out")], cwd=self.project,
                                capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CLI policy denied", result.stderr)
        self.assertNotIn("Running: 1cv8", result.stdout + result.stderr)
        with patch.object(t, "system_report", return_value={"platform_1c": {"available": True}}), \
             patch.object(t, "select_skills", return_value=[]):
            # diagnose resolves cwd registry for the isolation section
            cwd = os.getcwd()
            os.chdir(self.project)
            try:
                import io
                from contextlib import redirect_stdout
                buf = io.StringIO()
                args = type("Args", (), {"strict": True, "agent": "auto", "profile": "developer",
                                         "skill": None})()
                with redirect_stdout(buf):
                    code = t.diagnose(args)
            finally:
                os.chdir(cwd)
        report = json.loads(buf.getvalue())
        self.assertEqual(report["security"]["isolation"], "NOT_ISOLATED")
        self.assertEqual(code, 1)

    def test_powershell_guard_denies_production(self):
        shell = shutil.which("powershell") or shutil.which("pwsh")
        if not shell:
            self.skipTest("PowerShell unavailable")
        home = self.work / "home_ps"
        result = toolkit_run(home, "install", "--agent", "hermes", "--skill", "db-dump-xml",
                             "--allow", "database", "--runtime", "powershell")
        self.assertEqual(result.returncode, 0, result.stderr)
        ps1 = home / ".hermes/skills/db-dump-xml/scripts/db-dump-xml.ps1"
        result = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1),
                                 "-InfoBasePath", str(self.prod), "-ConfigDir", str(self.work / "psout")],
                                cwd=self.project, capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CLI policy denied", result.stdout + result.stderr)

    def test_web_test_guard_denies_unregistered_target(self):
        guard = self.skills / "web-test/scripts/_toolkit_policy.mjs"
        if not guard.is_file():
            home = self.work / "home_web"
            result = toolkit_run(home, "install", "--agent", "hermes", "--skill", "web-test",
                                 "--allow", "web-testing")
            self.assertEqual(result.returncode, 0, result.stderr)
            guard = home / ".hermes/skills/web-test/scripts/_toolkit_policy.mjs"
            runjs = home / ".hermes/skills/web-test/scripts/run.mjs"
            self.assertIn("enforceCliPolicy", runjs.read_text(encoding="utf-8"))
        node = shutil.which("node")
        if not node:
            self.skipTest("node unavailable")
        code = ("import { checkWebPolicy } from " + json.dumps(guard.as_uri()) + ";\n"
                "try { checkWebPolicy(['node','run','http://127.0.0.1:1/unknown'], " + json.dumps(str(self.project)) + "); console.log('allowed'); }\n"
                "catch (e) { console.log(e.message); }\n")
        code = code.replace("['node','run','http://127.0.0.1:1/unknown']",
                            "['node','run.mjs','run','http://127.0.0.1:1/unknown']")
        result = subprocess.run([node, "--input-type=module", "-e", code], capture_output=True,
                                text=True, encoding="utf-8", errors="replace")
        self.assertIn("not registered", result.stdout + result.stderr)


class ToolingAndDependencyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)

    def test_erf_dependencies_resolve_in_individual_install(self):
        for child, parent in (("erf-build", "epf-build"), ("erf-dump", "epf-dump")):
            home = self.work / ("home_" + child)
            result = toolkit_run(home, "install", "--agent", "hermes", "--skill", child, "--allow", "build")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((home / f".hermes/skills/{parent}/scripts/{parent}.py").is_file(), parent)
            self.assertTrue((home / f".hermes/skills/{child}/SKILL.md").is_file())

    def test_all_skill_references_have_declared_dependencies(self):
        source = CACHE / "cc-1c-skills/052f5bb18f7120f033f2f302fd4ddb5945db3edb/.agents/skills"
        if not source.is_dir():
            self.skipTest("pinned cache unavailable")
        catalog = {x["id"]: x for x in json.loads((ROOT / "catalog/skills.json").read_text(encoding="utf-8"))["skills"]}
        import re
        for sid, entry in catalog.items():
            skill_dir = source / sid
            if not skill_dir.is_dir():
                continue
            refs = set()
            for path in skill_dir.rglob("*"):
                if path.suffix.lower() not in (".md", ".py", ".ps1", ".mjs") or not path.is_file():
                    continue
                text = path.read_text(encoding="utf-8", errors="ignore")
                for match in re.finditer(r"(?:\.agents/skills/|/skills/|scripts/)([a-z0-9]+(?:-[a-z0-9]+)*)/scripts/", text):
                    if match.group(1) in catalog and match.group(1) != sid:
                        refs.add(match.group(1))
            self.assertEqual(refs - set(entry.get("dependencies", [])), set(),
                             f"{sid} references undeclared skills {sorted(refs - set(entry.get('dependencies', [])))}")

    def test_hook_test_dependency_pinned_and_runner_passes(self):
        lock = json.loads((ROOT / "catalog/dependency-lock.json").read_text(encoding="utf-8"))
        tooling = next(c for c in lock["components"] if c["id"] == "cc-1c-skills-tooling")
        paths = {x["path"] for x in tooling["files"]}
        self.assertIn("tests/common/fsutil.mjs", paths)
        node = shutil.which("node")
        tool_dir = CACHE / "cc-1c-skills-tooling/84ea5e14e9dcd17ef433973321d1521d8ce525a9"
        if node and (tool_dir / "tests/common/fsutil.mjs").is_file():
            result = subprocess.run([node, str(tool_dir / "hooks/test/run.mjs")], cwd=tool_dir,
                                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout[-800:] + result.stderr[-800:])

    def test_tooling_extras_do_not_ship_broken_switch_duplicate(self):
        project = self.work / "project"
        project.mkdir()
        result = toolkit_run(project, "install", "--agent", "claude-code", "--scope", "project",
                             "--project-dir", str(project), "--profile", "minimal",
                             "--with-upstream-tools", project=project)
        self.assertEqual(result.returncode, 0, result.stderr)
        upstream = project / ".1c-agent-toolkit/upstream"
        self.assertFalse((upstream / "switch.py").exists())
        self.assertTrue((upstream / "v8-project.example.json").is_file())
        self.assertTrue((upstream / "docs/v8-project-guide.md").is_file())

    def test_update_runtime_switches_python_to_powershell(self):
        home = self.work / "home"
        result = toolkit_run(home, "install", "--agent", "hermes", "--profile", "minimal")
        self.assertEqual(result.returncode, 0, result.stderr)
        skill = home / ".hermes/skills/cf-info"
        self.assertTrue((skill / "scripts/cf-info.py").is_file())
        env = dict(os.environ)
        env.pop("HERMES_HOME", None)
        result = subprocess.run([sys.executable, str(ROOT / "scripts/toolkit.py"), "update",
                                 "--agent", "hermes", "--runtime", "powershell",
                                 "--home", str(home), "--offline", "--cache", str(CACHE)],
                                capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((skill / "scripts/cf-info.ps1").is_file())
        self.assertFalse((skill / "scripts/cf-info.py").exists())


class InstallDepsAndMinorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)

    def test_windows_output_decoding_and_timeout_diagnostics(self):
        cp866 = "Отказано в доступе.".encode("cp866")
        self.assertIn("Отказано", t.decode_process_output(cp866))
        payload = repr("Отказано".encode("cp866"))
        rc, out, err, timed_out = t.run_capture(
            [sys.executable, "-c", f"import os,time; os.write(1, {payload}); time.sleep(5)"],
            timeout=1)
        self.assertTrue(timed_out)
        self.assertIn("Отказ", out)

    def test_node_tooling_resolves_npm_cli_not_cmd(self):
        fake = self.work / "npm"
        (fake / "node_modules/npm/bin").mkdir(parents=True)
        (fake / "node_modules/npm/bin/npm-cli.js").write_text("")
        (fake / "npm.cmd").write_text("")
        with patch.object(t.shutil, "which", side_effect=lambda n: str(fake / "npm.cmd") if n in ("npm", "npm.cmd") else ("node.exe" if n == "node" else None)):
            tooling = t.find_node_tooling()
        self.assertEqual(Path(tooling["npm_cli"]).name, "npm-cli.js")
        self.assertEqual(tooling["node"], "node.exe")

    def test_playwright_dry_run_parser_and_partial_cleanup(self):
        text = ("Chrome for Testing 145.0.7632.6 (playwright chromium v1208)\n"
                "  Install location:    C:/cache/chromium-1208\n"
                "  Download url:        https://cdn.playwright.dev/chrome.zip\n\n"
                "FFmpeg (playwright ffmpeg v1011)\n"
                "  Install location:    C:/cache/ffmpeg-1011\n"
                "  Download url:        https://cdn.playwright.dev/ffmpeg.zip\n")
        location, url = t._parse_playwright_dry_run(text)
        self.assertEqual(location, "C:/cache/chromium-1208")
        self.assertEqual(url, "https://cdn.playwright.dev/chrome.zip")
        cache = self.work / "ms-playwright"
        partial = cache / "chromium-1208"
        partial.mkdir(parents=True)
        (partial / "junk").write_text("partial")
        lock = cache / "__dirlock"
        lock.mkdir()
        with patch.object(t, "playwright_browser_cache", return_value=[cache]):
            removed = t._clean_playwright_partial()
        self.assertFalse(partial.exists())
        self.assertFalse(lock.exists())
        self.assertEqual(len(removed), 2)

    def test_web_publish_patch_contains_srroot_fix(self):
        manifest = json.loads((ROOT / "patches/manifest.json").read_text(encoding="utf-8"))
        entries = {p["id"]: p for p in manifest["patches"]}
        for pid in ("qa-web-publish-srroot-py", "qa-web-publish-srroot-ps1"):
            self.assertIn(pid, entries)
            source = CACHE / "cc-1c-skills/052f5bb18f7120f033f2f302fd4ddb5945db3edb" / entries[pid]["path"]
            if source.is_file():
                spec = importlib.util.spec_from_file_location("patches", ROOT / "scripts/patches.py")
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                output = mod.apply_patch(entries[pid]["path"], source.read_bytes()).decode("utf-8")
                self.assertIn("Define SRVROOT", output)
                self.assertIn("Patch ServerRoot for both downloaded and pre-installed", output)

    def test_uninstall_removes_empty_dirs_but_keeps_foreign(self):
        home = self.work / "home"
        result = toolkit_run(home, "install", "--agent", "hermes", "--profile", "minimal")
        self.assertEqual(result.returncode, 0, result.stderr)
        skills = home / ".hermes/skills"
        foreign = skills / "cf-info/notes.md"
        foreign.write_text("mine", encoding="utf-8")
        result = toolkit_run(home, "uninstall", "--agent", "hermes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(foreign.is_file())
        self.assertTrue((skills / "cf-info").is_dir())
        self.assertFalse((skills / "meta-info").exists())
        self.assertEqual([p.name for p in skills.iterdir() if p.name != "cf-info"], [])

    def test_offline_error_mentions_fetch_and_notice_updated(self):
        home = self.work / "home"
        env = dict(os.environ); env.pop("HERMES_HOME", None)
        empty_cache = self.work / "cache"
        result = subprocess.run([sys.executable, str(ROOT / "scripts/toolkit.py"), "install",
                                 "--agent", "hermes", "--profile", "minimal", "--home", str(home),
                                 "--offline", "--cache", str(empty_cache)],
                                capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("toolkit.py fetch", result.stderr)
        notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
        self.assertNotIn("No third-party source distribution or proprietary 1C documentation is included", notice)
        self.assertIn("catalog/dependency-lock.json", notice)


if __name__ == "__main__":
    unittest.main()
