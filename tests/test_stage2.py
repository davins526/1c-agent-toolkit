"""Stage 2 engineering checks: acceptance model, web-test safety patches, workflows, benchmark.

These are minimal engineering checks, not the independent benchmark or a live UI acceptance.
Live 1C/web-test scenarios remain BLOCKED without a permitted test infobase.
"""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "052f5bb18f7120f033f2f302fd4ddb5945db3edb"
SOURCE = ROOT / ".toolkit/sources/cc-1c-skills" / COMMIT
WEB_TEST_PATCHES = {"web-test-openfile-gate", "web-test-safety-doc",
                    "web-test-ambiguous-target", "web-test-ambiguous-click"}


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


acc = _load("acceptance_stage2", "scripts/acceptance.py")
patches = _load("patches_stage2", "scripts/patches.py")


def _example():
    criteria = json.loads((ROOT / "examples/acceptance/criteria.json").read_text(encoding="utf-8"))
    results = json.loads((ROOT / "examples/acceptance/results.json").read_text(encoding="utf-8"))
    return criteria, results


class AcceptanceModelTests(unittest.TestCase):
    def test_example_is_consistent(self):
        criteria, results = _example()
        errors, warnings, summary = acc.check(criteria, results)
        self.assertEqual(errors, [])
        self.assertEqual(summary["criteria"], 5)
        self.assertEqual(summary["statuses"]["PASS"], 4)
        self.assertEqual(summary["statuses"]["BLOCKED"], 1)

    def test_static_check_cannot_replace_ui_evidence(self):
        criteria, results = _example()
        results["results"][2]["evidence"]["kind"] = "static"  # AC-3 is L3
        errors, _, _ = acc.check(criteria, results)
        self.assertTrue(any("L3 PASS cannot be backed" in e for e in errors), errors)

    def test_pass_requires_actual_and_evidence(self):
        criteria, results = _example()
        results["results"][1]["actual"] = " "
        results["results"][2].pop("evidence")
        errors, _, _ = acc.check(criteria, results)
        self.assertTrue(any("PASS requires a nonempty actual" in e for e in errors), errors)
        self.assertTrue(any("PASS requires evidence" in e for e in errors), errors)

    def test_blocked_and_not_applicable_require_reason(self):
        criteria, results = _example()
        results["results"][4]["blocked_reason"] = ""
        errors, _, _ = acc.check(criteria, results)
        self.assertTrue(any("BLOCKED requires blocked_reason" in e for e in errors), errors)
        results["results"][4]["status"] = "NOT_APPLICABLE"
        errors, _, _ = acc.check(criteria, results)
        self.assertTrue(any("NOT_APPLICABLE requires not_applicable_reason" in e for e in errors), errors)

    def test_admin_cannot_substitute_target_role(self):
        criteria, results = _example()
        results["results"][3]["role"] = "Администратор"
        errors, _, _ = acc.check(criteria, results)
        self.assertTrue(any("administrator cannot substitute" in e for e in errors), errors)

    def test_revision_and_id_sets_must_match(self):
        criteria, results = _example()
        results["revision"] = "deadbee"
        results["results"] = results["results"][:-1]
        errors, _, _ = acc.check(criteria, results)
        self.assertTrue(any("revision differs" in e for e in errors), errors)
        self.assertTrue(any("no result recorded" in e for e in errors), errors)

    def test_ui_impact_requires_l3_or_l4(self):
        criteria, results = _example()
        criteria["criteria"] = [c for c in criteria["criteria"] if c["level"] in ("L1", "L2")]
        ids = {c["id"] for c in criteria["criteria"]}
        results["results"] = [r for r in results["results"] if r["id"] in ids]
        errors, _, _ = acc.check(criteria, results)
        self.assertTrue(any("no L3/L4 criterion is declared" in e for e in errors), errors)

    def test_ui_impact_without_passed_ui_is_warned(self):
        criteria, results = _example()
        for item in results["results"]:
            if item["id"] in ("AC-3", "AC-4"):
                item["status"] = "BLOCKED"
                item["blocked_reason"] = "no publication"
                item.pop("evidence", None)
        errors, warnings, _ = acc.check(criteria, results)
        self.assertEqual(errors, [])
        self.assertTrue(any("UI behaviour is unverified" in w for w in warnings), warnings)

    def test_table_render(self):
        criteria, results = _example()
        text = acc.table(criteria, results)
        self.assertIn("| AC-3 | L3 | PASS |", text)
        self.assertIn("| AC-5 | L4 | BLOCKED |", text)

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            criteria, results = _example()
            bad = Path(tmp) / "results.json"
            results["results"][2].pop("evidence")
            bad.write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
            ok = subprocess.run([sys.executable, str(ROOT / "scripts/acceptance.py"), "check",
                                 str(ROOT / "examples/acceptance/criteria.json"),
                                 str(ROOT / "examples/acceptance/results.json")], capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            fail = subprocess.run([sys.executable, str(ROOT / "scripts/acceptance.py"), "check",
                                   str(ROOT / "examples/acceptance/criteria.json"), str(bad)], capture_output=True, text=True)
            self.assertEqual(fail.returncode, 1)
            self.assertIn("ACCEPTANCE FAILED", fail.stdout + fail.stderr)

    def test_examples_match_json_schemas_when_jsonschema_available(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed (requirements-dev.txt)")
        for example_name, schema_name in (("examples/acceptance/criteria.json", "schemas/acceptance-criteria.schema.json"),
                                          ("examples/acceptance/results.json", "schemas/acceptance-results.schema.json")):
            schema = json.loads((ROOT / schema_name).read_text(encoding="utf-8"))
            example = json.loads((ROOT / example_name).read_text(encoding="utf-8"))
            jsonschema.Draft202012Validator.check_schema(schema)
            self.assertEqual(list(jsonschema.Draft202012Validator(schema).iter_errors(example)), [], example_name)


class WebTestPatchTests(unittest.TestCase):
    def test_manifest_entries_are_present(self):
        manifest = json.loads((ROOT / "patches/manifest.json").read_text(encoding="utf-8"))
        by_id = {p["id"]: p for p in manifest["patches"]}
        self.assertTrue(WEB_TEST_PATCHES <= set(by_id), sorted(set(by_id)))
        for pid in WEB_TEST_PATCHES:
            raw = (ROOT / "patches" / by_id[pid]["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), by_id[pid]["patch_sha256"])
            with self.assertRaisesRegex(ValueError, "preimage mismatch"):
                patches.apply_patch(by_id[pid]["path"], b"wrong upstream revision")

    @unittest.skipUnless((SOURCE / "LICENSE").is_file(), "Pinned upstream cache not fetched")
    def test_patches_apply_to_pinned_bytes(self):
        manifest = json.loads((ROOT / "patches/manifest.json").read_text(encoding="utf-8"))
        node = shutil.which("node")
        for entry in manifest["patches"]:
            if entry["id"] not in WEB_TEST_PATCHES:
                continue
            original = (SOURCE / entry["path"]).read_bytes()
            patched = patches.apply_patch(entry["path"], original)
            self.assertEqual(hashlib.sha256(patched).hexdigest(), entry["output_sha256"], entry["id"])
            self.assertNotEqual(patched, original)
            text = patched.decode("utf-8")
            if entry["id"] == "web-test-openfile-gate":
                self.assertIn("approvedSha256", text)
                self.assertIn("securityConfirmation", text)
                self.assertNotIn("Handles the security confirmation dialog on first open", text)
            if entry["id"] == "web-test-ambiguous-target":
                self.assertIn("error: 'ambiguous'", text)
            if entry["id"] == "web-test-ambiguous-click":
                self.assertIn("is ambiguous", text)
            if entry["id"] == "web-test-safety-doc":
                self.assertIn("approvedSha256", text)
                self.assertIn("throws `ambiguous`", text)
            if node and entry["path"].endswith(".mjs"):
                with tempfile.TemporaryDirectory() as tmp:
                    target = Path(tmp) / Path(entry["path"]).name
                    target.write_bytes(patched)
                    result = subprocess.run([node, "--check", str(target)], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless((SOURCE / "LICENSE").is_file(), "Pinned upstream cache not fetched")
    def test_install_packages_safety_patches(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            env = dict(os.environ)
            env.pop("HERMES_HOME", None)
            result = subprocess.run([sys.executable, str(ROOT / "scripts/toolkit.py"), "install",
                                     "--agent", "hermes", "--home", str(home), "--offline",
                                     "--allow", "web-testing", "--skill", "web-test"],
                                    capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            skill = home / ".hermes/skills/web-test"
            nav = (skill / "scripts/engine/nav/navigation.mjs").read_text(encoding="utf-8")
            self.assertIn("approvedSha256", nav)
            self.assertIn("securityConfirmation", nav)
            skill_md = (skill / "SKILL.md").read_text(encoding="utf-8-sig")
            self.assertIn("approvedSha256", skill_md)
            provenance = json.loads((skill / "TOOLKIT-PROVENANCE.json").read_text(encoding="utf-8"))
            ids = {p["id"] for p in provenance.get("patches", [])}
            self.assertTrue(WEB_TEST_PATCHES <= ids, sorted(ids))


class WorkflowAndBenchmarkTests(unittest.TestCase):
    def test_acceptance_and_webtest_workflows_document_required_rules(self):
        acceptance = (ROOT / "docs/acceptance.md").read_text(encoding="utf-8")
        for marker in ("L1", "L2", "L3", "L4", "PASS", "FAIL", "BLOCKED", "NOT_APPLICABLE",
                       "элемент → команда/действие → обработчик"):
            self.assertIn(marker, acceptance)
        webtest = (ROOT / "workflows/web-testing.md").read_text(encoding="utf-8")
        for marker in ("web-test", "approvedSha256", "--session", "BLOCKED", "ambiguous", "MCP"):
            self.assertIn(marker, webtest)
        for name in ("new-feature.md", "managed-form.md", "external-processing.md",
                     "configuration-extension.md", "data-exchange.md", "regression-testing.md"):
            text = (ROOT / "workflows" / name).read_text(encoding="utf-8")
            self.assertIn("acceptance.md", text, name)
            self.assertIn("L3", text, name)
        readme = (ROOT / "workflows/README.md").read_text(encoding="utf-8")
        self.assertIn("web-testing.md", readme)

    def test_benchmark_scenarios_present_without_binaries(self):
        base = ROOT / "benchmark/end-to-end"
        for scenario in ("A-processing", "B-ui-defects", "C-change"):
            self.assertTrue((base / scenario / "task.md").is_file(), scenario)
            self.assertTrue((base / scenario / "reference/expected.md").is_file(), scenario)
            sources = base / scenario / "sources"
            self.assertTrue(list(sources.rglob("*.xml")), scenario)
            self.assertTrue(list(sources.rglob("*.bsl")), scenario)
        broken_module = (base / "B-ui-defects/broken/ДемоФорма/Forms/Форма/Ext/Form/Module.bsl").read_text(encoding="utf-8-sig")
        self.assertNotIn("ОчиститьОбработка", broken_module)
        self.assertIn("&НаКлиенте", broken_module)
        bad = [p for p in base.rglob("*") if p.suffix.lower() in {".epf", ".erf", ".cf", ".cfe", ".1cd"}]
        self.assertEqual(bad, [])
        readme = (base / "README.md").read_text(encoding="utf-8")
        self.assertIn("Сброс тестовых данных", readme)

    def test_benchmark_sources_validate_when_lxml_available(self):
        try:
            import lxml  # noqa: F401
        except ImportError:
            self.skipTest("lxml is not installed (requirements-upstream.txt)")
        scripts = ROOT / "scripts"
        skills = Path(os.environ.get("TOOLKIT_UPSTREAM", ROOT / ".toolkit/sources/cc-1c-skills" / COMMIT)) / ".agents/skills"
        if not (skills / "epf-validate/scripts/epf-validate.py").is_file():
            self.skipTest("Pinned upstream cache not fetched")
        base = ROOT / "benchmark/end-to-end"
        for rel in ("A-processing/sources", "B-ui-defects/sources", "C-change/sources"):
            source = base / rel
            epf_validate = skills / "epf-validate/scripts/epf-validate.py"
            form_validate = skills / "form-validate/scripts/form-validate.py"
            result = subprocess.run([sys.executable, str(epf_validate), "-ObjectPath", str(source)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, rel + ": " + result.stdout + result.stderr)
            for form_xml in source.rglob("Form.xml"):
                result = subprocess.run([sys.executable, str(form_validate), "-FormPath", str(form_xml)],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, str(form_xml) + ": " + result.stdout + result.stderr)


class PlaywrightDetectionTests(unittest.TestCase):
    def test_expected_revision_filters_other_browser_builds(self):
        from unittest.mock import patch
        toolkit = _load("toolkit_stage2", "scripts/toolkit.py")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            scripts = base / "scripts"
            (scripts / "node_modules/playwright-core").mkdir(parents=True)
            (scripts / "node_modules/playwright-core/browsers.json").write_text(
                json.dumps({"browsers": [{"name": "chromium", "revision": "200"},
                                         {"name": "ffmpeg", "revision": "1011"}]}), encoding="utf-8")
            self.assertEqual(toolkit.expected_chromium_revision(scripts), "200")
            cache = base / "ms-playwright"
            for rev in ("100", "200"):
                exe = cache / ("chromium-" + rev) / "chrome-win64" / "chrome.exe"
                exe.parent.mkdir(parents=True)
                exe.write_bytes(b"stub")
                (cache / ("chromium-" + rev) / "INSTALLATION_COMPLETE").write_text("", encoding="utf-8")
            with patch.object(toolkit, "playwright_browser_cache", return_value=[cache]):
                matched = toolkit.chromium_executables("200")
                self.assertEqual(len(matched), 1)
                self.assertIn("chromium-200", str(matched[0]))
                self.assertEqual(toolkit.chromium_executables("300"), [])
                self.assertEqual(len(toolkit.chromium_executables()), 2)


class GlobalAcceptanceRuleTests(unittest.TestCase):
    """The mandatory end-user rule lives in AGENTS.md and is delivered through the installers."""

    MARKER = "Обязательное правило: проверка результата с позиции пользователя"

    def test_agents_md_carries_the_mandatory_rule(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn(self.MARKER, text)
        for marker in ("Запрещается:", "BLOCKED", "NOT_APPLICABLE", "вероятно" if False else "Критерий завершения задачи",
                       "прямыми вызовами серверных процедур", "проверкой синтаксиса",
                       "успешную сборку", "docs/acceptance.md", "acceptance.py"):
            self.assertIn(marker, text)
        self.assertIn("Обязательное правило", (ROOT / "rules/README.md").read_text(encoding="utf-8"))

    def test_role_templates_embed_the_rule(self):
        toolkit = _load("toolkit_rules", "scripts/toolkit.py")
        for agent_id, subagents_dir, suffix in (("codex", ".codex/agents", ".toml"),
                                                ("claude-code", ".claude/agents", ".md"),
                                                ("opencode", ".config/opencode/agents", ".md"),
                                                ("cursor", ".cursor/agents", ".md")):
            files, note = toolkit.role_files({"id": agent_id, "subagents_dir": subagents_dir}, Path("."))
            self.assertTrue(files, agent_id)
            key = subagents_dir + "/1c-toolkit-developer" + suffix
            self.assertIn(key, files, agent_id)
            body = files[key].decode("utf-8")
            self.assertIn(self.MARKER, body, agent_id)
            self.assertIn("Общие рабочие правила" if False else "Проверка и завершение", body, agent_id)

    def test_fresh_install_delivers_rule_and_keeps_user_agents_md(self):
        # Role templates (which embed AGENTS.md) are packaged with --team.
        for agent_id, role_file in (("claude-code", ".claude/agents/1c-toolkit-developer.md"),
                                    ("codex", ".codex/agents/1c-toolkit-developer.toml")):
            with tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp) / "home"
                home.mkdir()
                user_rules = home / "AGENTS.md"
                user_rules.write_text("user-owned rules", encoding="utf-8")
                env = dict(os.environ)
                env.pop("HERMES_HOME", None)
                for command in ("install", "update"):
                    result = subprocess.run([sys.executable, str(ROOT / "scripts/toolkit.py"), command,
                                             "--agent", agent_id, "--profile", "minimal", "--team",
                                             "--home", str(home), "--offline"],
                                            capture_output=True, text=True, env=env)
                    self.assertEqual(result.returncode, 0, f"{agent_id} {command}: {result.stderr}")
                    role_text = (home / role_file).read_text(encoding="utf-8")
                    self.assertIn(self.MARKER, role_text, f"{agent_id} {command}")
                self.assertEqual(user_rules.read_text(encoding="utf-8"), "user-owned rules", agent_id)

    def test_ui_checks_cannot_all_be_not_applicable(self):
        criteria, results = _example()
        for item in results["results"]:
            if item["id"] in ("AC-3", "AC-4", "AC-5"):
                item["status"] = "NOT_APPLICABLE"
                item["not_applicable_reason"] = "no UI in this change"
                item.pop("evidence", None)
        errors, _, _ = acc.check(criteria, results)
        self.assertTrue(any("every L3/L4 criterion is NOT_APPLICABLE" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
