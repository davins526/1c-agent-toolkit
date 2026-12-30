"""Synthetic checks only. Never start a platform, browser or remote tool."""
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import autonomy
import debug_cycle
import knowledge
import task_context as task
import workload


class Autonomy(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        os.chdir(temp.name)
        self.src = Path("src")
        shutil.copytree(ROOT/"benchmark/end-to-end/B-ui-defects/sources",self.src)

    def test_fixture_format_only(self):
        import runpy
        from zipfile import ZipFile
        import xml.etree.ElementTree as ET
        helpers = runpy.run_path(str(ROOT/"benchmark/applied/check.py"))
        helpers["workbook"]("input.xlsx")
        with ZipFile("input.xlsx") as z:
            for name in z.namelist():
                ET.fromstring(z.read(name))
            self.assertIn(b"0007",z.read("xl/worksheets/sheet1.xml"))
        expected = json.loads((ROOT/"benchmark/applied/expected.json").read_text(encoding="utf8"))
        self.assertEqual(set(helpers["CASES"]),set(expected))
        self.assertEqual(len(expected),7)
        case = "receipt"
        measured = expected[case]
        proof = {}
        for key in helpers["CASES"][case]["proof"]:
            path = Path(key+".txt")
            path.write_bytes(key.encode())
            proof[key]=dict(file=path.name,sha256=workload.checksum(path))
        observed = Path("sample.json")
        observed.write_text(json.dumps(dict(case=case,measured=measured,proof=proof)))
        self.assertTrue(helpers["compare"](case,observed))
        path.write_bytes(b"modified")
        self.assertFalse(helpers["compare"](case,observed))

    def test_resources(self):
        with patch("workload.os.cpu_count",return_value=8):
            for size,free,mode in [(0,0,"Light"),(8,5,"Light"),(32,1,"Light"),(12,6,"Normal"),(32,10,"Performance")]:
                with patch("workload.memory",return_value=(size*2**30,free*2**30)):
                    report = knowledge.lookup("src",create=True)
                    self.assertEqual(report["resources"]["mode"],mode)
                    if size==0:
                        rev = report["revision"]
                    self.assertEqual(report["revision"],rev)

    def test_review(self):
        file = self.src/"CommonModules/УправлениеПечатью/Ext/Module.bsl"
        file.parent.mkdir(parents=True)
        file.write_text('''&НаСервере
Процедура Печать() Экспорт
КонецПроцедуры
Процедура Обновить()
Для Каждого Стр Из Таблица Цикл
  // Объект.Записать();
  Сообщить("Запрос.Выполнить()");
  Запрос.Выполнить();
  Стр.Ссылка.ПолучитьОбъект();
  Печать();
КонецЦикла;
КонецПроцедуры''',encoding="utf8")
        knowledge.lookup("src",create=True)
        risks = knowledge.lookup("src",review="analyze")["matches"]
        self.assertEqual([(r["line"],r["hint"]) for r in risks],[(8,"query-in-loop"),(9,"expensive-in-loop"),(10,"server-in-loop")])
        self.assertEqual([r["name"] for r in knowledge.lookup("src",review="bsp")["matches"]],
                         ["УправлениеПечатью.Печать"])
        hits = knowledge.lookup("src","РассчитатьНДС",review="regress",depth=6)
        self.assertIn("ui-click",hits["checks"])
        self.assertIn("caller-regression",hits["checks"])

    def test_debug(self):
        mod = next(self.src.rglob("Module.bsl"))
        old = next(x for x in mod.read_text(encoding="utf8").splitlines() if "пустой обработчик" in x)
        data = dict(command="Очистить",source_sha256=task.fingerprint("src"),
                    edits=[dict(file=mod.relative_to(self.src).as_posix(),old=old,new="Сумма = 0;")])
        Path("fix").write_text(json.dumps(data))
        args = ["src","Очистить","--candidate","candidate","--patch","fix"]
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(debug_cycle.main(args),0)
        result = json.loads(out.getvalue())
        self.assertTrue(result["before"]["diagnostics"])
        self.assertFalse(result["after"]["diagnostics"])
        self.assertFalse(result["ready"])
        self.assertEqual(task.fingerprint("src"),data["source_sha256"])
        with redirect_stderr(io.StringIO()):
            self.assertEqual(debug_cycle.main(args),2)
            mod.write_bytes(b"changed")
            args[3]="second"
            self.assertEqual(debug_cycle.main(args),2)
            self.assertFalse(Path("second").exists())

    def test_router(self):
        target=dict(base="lab",purpose="test",identity="demo",configuration="test",role="operator",
                    client="web",platform="83",alias="lab",access="read",confirmed_test_copy=True)
        identity=dict(target,test_base="lab")
        obs=dict(target=target,required=["ui","mcp","com","designer"],bsl_ls=True)
        for name in obs["required"]:
            obs[name]=dict(target,login=True)
        obs["mcp"].update(gateway=True,tools=["execute_query","execute_code"],allow_query=True,allow_code=True)
        obs["ui"].update(tool="web-test")
        obs["com"].update(read_only=True,allow_query=True)
        grant={"build","database","web-testing"}
        plan=autonomy.routes(identity,obs,grant)
        self.assertEqual(plan["ui"],["web-test"])
        self.assertEqual(plan["query"],["mcp.execute_query","com"])
        self.assertEqual(plan["build"],["designer"])
        self.assertEqual(plan["static"][0],"bsl-ls")
        self.assertFalse(plan["run"])
        self.assertFalse(autonomy.routes(identity,obs,set())["query"])
        obs["ui"]["tool"]="computer_use"
        self.assertFalse(autonomy.routes(identity,obs,grant)["ui"])
        obs["com"]["base"]="wrong"
        with self.assertRaises(ValueError):
            autonomy.routes(identity,obs,grant)

    def test_build_boundary(self):
        from types import SimpleNamespace
        base = Path("ib")
        base.mkdir()
        (base/"1Cv8.1CD").touch()
        entry = dict(path="ib",environment="test",confirmed_test_copy=True)
        cfg = Path(".v8-project.json")
        cfg.write_text(json.dumps(dict(databases=[entry],externalCheck=False)))
        args = SimpleNamespace(allow_build=True,test_base="ib",v8=Path("ibcmd.exe").absolute(),
                               entry="ДемоФорма.xml",home=Path.cwd(),agent="hermes",candidate="src",timeout=5)
        files = {}
        for name in ("epf-build.py","_toolkit_policy.py"):
            script = Path(".hermes/skills/epf-build/scripts")/name
            script.parent.mkdir(parents=True,exist_ok=True)
            script.write_text("# placeholder")
            files[script.as_posix()]=dict(sha256=workload.checksum(script))
        with patch("debug_cycle.t.read_state",return_value=dict(files=files)), patch("debug_cycle.subprocess.run") as run:
            revision = task.fingerprint("src")
            run.return_value.returncode = 0
            self.assertEqual(debug_cycle.build(args,revision)["status"],"FAILED")  # no artifact
            command = run.call_args.args[0]
            self.assertEqual(command[command.index("-Checks")+1],"modules,handlers")
            tmp = Path(run.call_args.kwargs["env"]["TEMP"])
            self.assertEqual(tmp.parent.resolve(),(Path.cwd()/".1c-toolkit/build").resolve())
            self.assertFalse(tmp.exists())
            entry["environment"]="production"
            cfg.write_text(json.dumps(dict(databases=[entry])))
            with self.assertRaises(ValueError):
                debug_cycle.build(args,revision)
            run.assert_called_once()

    def test_restart(self):
        def cli(action,*args,rc=0):
            with redirect_stdout(io.StringIO()) as stream, redirect_stderr(io.StringIO()) as err:
                self.assertEqual(task.main([action,"demo",*args]),rc,err.getvalue())
            return json.loads(stream.getvalue()) if not rc else None
        cli("init","--source","src","--spec",str(ROOT/"benchmark/end-to-end/B-ui-defects/task.md"),
            "--criteria",str(ROOT/"examples/acceptance/criteria.json"))
        def signal(sig,tool="save",rc=0):
            cli("evidence","--signal",sig,"--tool",tool,"--reason","step1",rc=rc)
        module = next(self.src.rglob("Module.bsl")).relative_to(self.src).as_posix()
        cmd = ["excerpt","--file",module,"--lines","3"]
        self.assertEqual(len(cli(*cmd)["lines"]),3)
        self.assertTrue(cli(*cmd)["unchanged"])
        self.assertIn("lines",cli(*cmd,"--repeat"))
        cli("excerpt","--file","../other.bsl",rc=2)
        signal("discovered","designer")
        signal("read","form")
        signal("read","form")
        signal("started")
        signal("uncertain")
        signal("started",rc=2)
        signal("called","another-adapter",rc=2)
        cli("checkpoint","--artifact","src",rc=2)
        signal("succeeded",rc=2)
        before=cli("brief","--budget","1500")
        self.assertIn("designer",before["unused"])
        self.assertTrue(before["duplicate_reads_or_calls"])
        self.assertTrue(before["checks"])
        self.assertTrue(before["pending"])
        with patch("sys.stdin",io.StringIO(json.dumps(dict(cwd=os.getcwd(),hook_event_name="SessionStart")))):
            self.assertIn("reconcile",cli("session")["hookSpecificOutput"]["additionalContext"])
        (self.src/"new.bsl").write_text("X();")
        cli("resume")
        self.assertTrue(cli("brief")["pending"])
        signal("reconciled")
        self.assertFalse(cli("brief")["pending"])
        self.assertLessEqual(cli("brief","--budget","128")["estimated_tokens"],128)
        self.assertFalse(cli("brief")["ready"])
