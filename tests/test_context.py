"""Synthetic engineering tests only. No platform, UI or model is mocked as a live result."""
import io
import json
import os
import sys
import tempfile
import subprocess
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import toolkit as t
import task_context as task
import acceptance
import onec_runtime


class ContextTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        os.chdir(tmp.name)
        self.dir=Path(".1c-toolkit/tasks/qa")
        self.c,self.r=[t.read_json(ROOT/"examples/acceptance"/(k+".json")) for k in ("criteria","results")]
        self.c["target"]=dict(test_base="demo",platform="demo")
        self.r["environment"].update(self.c["target"])
        for row,gate in zip(self.c["criteria"],("COMPILE","VERIFY","RUN","VERIFY","VERIFY")):
            row["gate"]=gate
        self.c["criteria"][-1]["optional"]=True
        self.r["results"][-1].update(status="NOT_APPLICABLE",not_applicable_reason="fixture")
        self.r["results"][0]["evidence"]["kind"]="command"
        self.context=dict(**self.c["target"],identity="ib1",configuration="rev1",client="web")
        self.write("ctx",self.context)
        self.write("criteria",self.c)
        Path("job").write_text("Inspect a synthetic form")
        Path("src").write_bytes(b"src")
        Path("build").write_bytes(b"output")
        self.params="--spec job --criteria criteria --source src --artifact build"
        self.binding=self.cli("init",self.params)["binding"]

    def write(self,f,d):
        Path(f).write_text(json.dumps(d),encoding="utf8")

    def cli(self,action,params="",rc=0):
        out=io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code=task.main([action,"qa","--context","ctx",*params.split()])
        self.assertEqual(code,rc,out.getvalue())
        if rc!=2:
            return json.loads(out.getvalue())

    def results(self):
        self.r["binding"]=self.binding
        for index,row in enumerate(self.r["results"][:-1]):
            raw=str(index).encode()
            (self.dir/"artifacts"/str(index)).write_bytes(raw)
            row["steps"]=["open","operate","check"]
            row["evidence"].update(tool="fixture",artifact=str(index),sha256=t.sha(raw),
                artifact_sha256=t.sha(b"output"),reference="120.11",measured="120.11",verification="independent")
        self.submit()

    def submit(self):
        self.write("result",self.r)
        self.cli("evidence","--results result")

    def test_unresolved_call_cannot_preload_results(self):
        self.results()
        self.cli("evidence","--signal started --tool post --reason D1")
        self.cli("evidence","--signal uncertain --tool post --reason timeout")
        self.cli("evidence","--results result",2)
        self.cli("evidence","--signal reconciled --tool post --reason proof")
        self.cli("checkpoint","--stage ACCEPTANCE --skip --reason demo",2)

    def test_form_role_must_match(self):
        self.results()
        self.c["criteria"][2].update(role="Operator",role_kind="target")
        self.r["results"][2]["role"]="Administrator"
        self.assertIn("administrator cannot substitute",str(acceptance.check(self.c,self.r)[0]))
        self.r["results"][2]["role"]="Auditor"
        self.assertIn("differs from criterion",str(acceptance.check(self.c,self.r)[0]))

    def test_ready_only_with_current_evidence(self):
        self.cli("checkpoint","--stage ACCEPTANCE --skip --reason demo",2)
        self.results()
        self.cli("checkpoint","--stage ACCEPTANCE --skip --reason demo")
        self.assertTrue(self.cli("check")["ready"])
        (self.dir/"artifacts/0").write_bytes(b"changed")
        self.cli("check",rc=1)
        Path("build").write_bytes(b"new")
        self.cli("resume")
        self.assertEqual(self.cli("check",rc=1)["stage"],"ANALYSIS")
        self.cli("evidence","--results result",2)

    def test_conflicting_measurements_invalidate_ready(self):
        self.results()
        self.cli("checkpoint","--stage ACCEPTANCE --skip --reason reviewed")
        row=self.r["results"][3]
        for key in ("actual","observed"):
            target=row if key=="actual" else row["evidence"]
            target[key]="120,110"
            self.submit()
            self.cli("check")
            target[key]="21"
            self.submit()
            self.assertIn("numeric result",str(self.cli("check",rc=1)["open"]))
            target[key]="120.11"
        self.assertTrue(acceptance.numerical_conflict("25", "21", "21", "25", "25"))

    def test_bound_results_require_task_check(self):
        self.results()
        self.c.update(artifact_sha256=t.sha(b"output"))
        self.write("criteria",self.c)
        (self.dir/"artifacts/0").unlink()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(acceptance.main(["ready","criteria","result","--artifact","build"]),1)
        self.assertIn("task check",err.getvalue())

    def test_incomplete(self):
        self.results()
        for status in ["BLOCKED","FAIL","NOT_APPLICABLE"]:
            self.r["results"][2].update(status=status,blocked_reason="no UI",not_applicable_reason="no UI")
            self.submit()
            self.cli("checkpoint","--stage ACCEPTANCE --skip --reason demo",2)
        self.r["results"][2]["status"]="PASS"
        self.r["results"][3]["evidence"]["measured"]="21.00"
        self.submit()
        self.cli("checkpoint","--stage ACCEPTANCE --skip --reason demo",2)

    def test_ownership_and_recovery(self):
        self.cli("status","--profile another",2)
        self.write("ctx",dict(self.context,identity="ib2"))
        self.cli("resume",rc=2)
        self.write("ctx",self.context)
        (self.dir/"TASK.md").write_text("changed")
        self.cli("resume",rc=2)
        self.cli("recover")
        self.cli("resume")
        with patch.object(t,"atomic_write",side_effect=OSError("interruption")):
            self.cli("checkpoint","--next lost",2)
        self.assertNotEqual(self.cli("status")["next"],"lost")

    def test_repeat_router_summary(self):
        self.assertTrue(self.cli("route","--query form-info --workflow managed-form")["skills"])
        for i in range(3):
            self.cli("evidence","--signal failed --tool form-info --code E"+str(i))
        self.cli("evidence","--signal called --tool form-info",2)
        self.cli("evidence","--signal diagnosed --tool form-info --reason alternate")
        self.assertFalse(self.cli("summary")["ready"])
        self.assertIn("overflow",self.cli("summary","--budget 10"))
        self.cli("checkpoint","--next password=DEMO",2)

    def test_explicit_revision(self):
        previous=self.cli("status")["requirements"]
        self.c["revision"]="abcdef0"
        self.write("criteria",self.c)
        self.cli("revise",self.params,2)
        self.cli("revise",self.params+" --reason approved --previous "+previous)
        self.assertNotEqual(self.cli("status")["requirements"],previous)

    def test_parallel_writers_and_foreign_directory(self):
        base=[sys.executable,str(ROOT/"scripts/toolkit.py"),"task"]
        writers=[subprocess.Popen([*base,"checkpoint","qa","--context","ctx","--next",str(i)],
                                  stdout=subprocess.DEVNULL) for i in range(2)]
        self.assertEqual([p.wait(timeout=60) for p in writers],[0,0])
        self.assertEqual(self.cli("status")["generation"],3)
        original=(self.dir/"TASK.md").read_bytes()
        self.cli("init",self.params,2)
        self.assertEqual((self.dir/"TASK.md").read_bytes(),original)
        Path("src").write_bytes(b"revision")
        self.assertEqual(self.cli("summary")["stage"],"STALE")

    def test_lessons_are_advice_and_require_current_proof(self):
        note="--code E01 --reason wrong-field --solution check-field"
        self.cli("learn",note,2)
        self.results()
        self.cli("checkpoint","--stage ACCEPTANCE --skip --reason reviewed")
        self.cli("learn",note)
        self.cli("learn",note+" --solution token=EXAMPLE",2)
        def run(action, *params):
            out=io.StringIO()
            with redirect_stdout(out), redirect_stderr(out):
                code=task.main([action,"other","--context","ctx",*params])
            return code,out.getvalue()
        self.assertEqual(run("init",*self.params.split())[0],0)
        code,out=run("recall","--from-task","qa")
        self.assertEqual(code,0,out)
        self.assertEqual(json.loads(out)["lessons"][0]["solution"],"check-field")
        self.assertEqual(run("check")[0],1)
        (self.dir/"artifacts/0").write_bytes(b"changed")
        self.assertEqual(run("recall","--from-task","qa")[0],2)

    def test_guard_limits(self):
        base=dict(environment="test",confirmed_test_copy=True,allow_code=True,allow_query=True)
        for change in [dict(read_only=True),dict(allowed_operations=["read"]),dict(allowed_capabilities=[])]:
            self.assertNotIn("execute_code",onec_runtime.allowed_tools(dict(base,**change)))

    def test_benchmark_static(self):
        for folder,error in [("broken","missing handler"),("sources","empty handler")]:
            form=next((ROOT/"benchmark/end-to-end/B-ui-defects"/folder).rglob("Form.xml"))
            issues=acceptance.form_errors(form,form.parent/"Form/Module.bsl")
            self.assertTrue(any(error in x for x in issues),issues)
