"""Synthetic AT-001 checks. No network, desktop client or external providers."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import acceptance as acc
import project_checks as pc
import toolkit as t
import mcp


class ProjectChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def plan(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = pc.main(["context", "--project-dir", str(self.root), *args])
        return rc, json.loads(out.getvalue() or "{}").get("plan")

    def test_preserve_context_precedence_plan_drift_and_rollback(self):
        user = self.root / "AGENTS.md"
        user.write_bytes(b"user")
        path = self.root / ".hermes.md"
        path.write_bytes(b"role\r\n")
        rc, token = self.plan()
        self.assertEqual(rc, 0)
        self.assertEqual(path.read_bytes(), b"role\r\n")
        path.write_bytes(b"edited\r\n")
        self.assertEqual(self.plan("--apply-plan", token)[0], 1)
        self.assertEqual(self.plan("--apply-plan", self.plan()[1])[0], 0)
        self.assertEqual(path.read_bytes().count(b"1C-CORE-"), 1)
        self.assertEqual(self.plan("--remove", "--apply-plan", self.plan("--remove")[1])[0], 0)
        self.assertEqual(path.read_bytes(), b"edited\r\n")
        self.assertEqual(user.read_bytes(), b"user")

    def test_refuse_modified_managed_block(self):
        self.plan("--apply-plan", self.plan()[1])
        path = self.root / "AGENTS.md"
        path.write_bytes(path.read_bytes() + b"user edits")
        self.assertEqual(self.plan("--remove")[0], 1)
        self.assertTrue(path.read_bytes().endswith(b"user edits"))

    def test_profile_matching(self):
        home = self.root / "profiles" / "test-a"
        home.mkdir(parents=True)
        (home.parent / "test-b").mkdir()
        with mock.patch.dict(pc.os.environ, {"HERMES_HOME": str(home)}), \
                contextlib.redirect_stdout(io.StringIO()):
            for name in ("test-a", "test-b"):
                agent = t.get_agent(pc.argparse.Namespace(home=self.root, agent="hermes", hermes_profile=name))
                t.atomic_write(t.state_path(self.root, agent), t.json_bytes(
                    dict(agent="hermes", schema_version=1, version=t.VERSION, files={})))
            self.assertEqual(pc.preflight(None, "test-a", self.root), 0)
            self.assertEqual(pc.preflight(None, "test-b", self.root), 1)

    def test_preflight(self):
        target = dict(base="test-a", platform="8.3", configuration="3", client="thin",
                      role="operator", purpose="test")
        doc = dict(target=target, required=["ui", "com", "designer"])
        for channel in doc["required"]:
            doc[channel] = dict(target, login=True, tool="computer_use")
        path = self.root / "obs.json"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pc.preflight(None), 0)
            for channel, field, value in (("ui", "login", False), ("ui", "tool", ""),
                                          ("designer", "platform", "8.5"), ("com", "base", "demo"),
                                          ("target", "purpose", "production")):
                path.write_text(json.dumps(doc))
                self.assertEqual(pc.preflight(path), 0)
                old = doc[channel][field]
                doc[channel][field] = value
                path.write_text(json.dumps(doc))
                self.assertEqual(pc.preflight(path), 1)
                doc[channel][field] = old

    def test_actual_roots_exchange_with_stdio_fixture(self):
        server = """
import sys,json
def recv(): return json.loads(sys.stdin.readline())
def reply(req, result): print(json.dumps(dict(id=req["id"],result=result)),flush=True)
init=recv()
assert "roots" in init["params"]["capabilities"]
reply(init,{})
recv()
reply(recv(),dict(tools=[dict(name="analyze_file",inputSchema=dict(properties=dict(file={})))]))
for name in ("Good.bsl","Bad.bsl"):
 req=recv()
 assert req["params"]["arguments"]["file"].endswith(name)
 if name=="Good.bsl":
  print(json.dumps(dict(method="roots/list",id=3)),flush=True)
  assert recv()["result"]["roots"][0]["uri"].startswith("file:")
 ds=[] if name=="Good.bsl" else [dict(code="ParseError")]
 reply(req,dict(content=[dict(text=json.dumps(dict(diagnostics=ds)))]))
"""
        result = mcp.handshake([sys.executable, "-u", "-c", server], timeout=4, root=self.root)
        self.assertTrue(result["roots"])
        self.assertEqual(result["analysis"]["Bad.bsl"], ["ParseError"])

    def test_fallback_preserves_first_failure(self):
        error = "File is not part of any registered workspace"
        with mock.patch.object(mcp, "handshake", side_effect=t.ToolkitError(error)) as call, \
                mock.patch.object(mcp, "cli_probe", return_value={"Bad.bsl": ["ParseError"]}), \
                contextlib.redirect_stderr(io.StringIO()):
            result = mcp.probe([], "auto")
            call.assert_called_once()
            self.assertEqual(result["mcp"]["error"], error)
            self.assertEqual(result["platform_compile"], "NOT_RUN")
        with self.assertRaises(t.ToolkitError):
            mcp.verify_pair({"Good.bsl": [], "Bad.bsl": []})

    def test_ready(self):
        c, r = [acc.load(ROOT / "examples/acceptance" / (name + ".json"))
                for name in ("criteria", "results")]
        artifact = self.root / "synthetic.epf"
        artifact.write_bytes(b"demo")
        c.update(artifact_sha256=t.sha(b"demo"), target={k: r["environment"][k]
                 for k in ("test_base", "platform")})
        for criterion, item, gate in zip(c["criteria"], r["results"], ["COMPILE", "VERIFY", "RUN", "VERIFY"]):
            criterion["gate"] = gate
            item["expected"] = criterion["expected"]
            item["evidence"]["artifact_sha256"] = c["artifact_sha256"]
        first = r["results"][0]
        first["evidence"]["kind"] = "command"
        c["criteria"][-1]["optional"] = True
        r["results"][-1].update(status="NOT_APPLICABLE", not_applicable_reason="Excluded by test design")
        self.assertFalse(acc.check(c, r)[0])
        self.assertFalse(acc.readiness(c, r, artifact))
        for status in ("FAIL", "BLOCKED", "NOT_RUN", "NOT_APPLICABLE"):
            first["status"] = status
            self.assertTrue(acc.readiness(c, r, artifact))
        first["status"] = "PASS"
        r["client"] = "thin"
        self.assertTrue(acc.readiness(c, r, artifact))
        r["client"] = "web"
        first["evidence"]["artifact_sha256"] = "0" * 64
        self.assertTrue(acc.readiness(c, r, artifact))
        first["evidence"]["artifact_sha256"] = c["artifact_sha256"]
        artifact.write_bytes(b"changed")
        self.assertTrue(acc.readiness(c, r, artifact))
