"""Synthetic Designer exports and one checked-in benchmark fixture."""
import io
import json
import os
import shutil
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import knowledge
import toolkit
import task_context


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        self.module = Path("src/CommonModules/Расчеты/Ext/Module.bsl")
        self.module.parent.mkdir(parents=True)
        self.module.write_text("""Функция Итог() Экспорт
    // Лишний.Вызов();
    Текст = "Лишний.Вызов()";
    Возврат Сумма();
КонецФункции

Функция Сумма()
    Возврат 10;
КонецФункции""", encoding="utf-8-sig")
        self.other = Path("src/Document.bsl")
        self.other.write_text("""Процедура ОбработкаПроведения()
    Расчеты.Итог();
    Справочники.Товары.НайтиПоКоду("01");
КонецПроцедуры""", encoding="utf8")
        self.xml = Path("src/Orders.xml")
        self.xml.write_text("""<MetaDataObject xmlns="urn:demo" xmlns:v8="urn:core">
<Document><Properties><Name>Заказ</Name></Properties>
<ChildObjects><TabularSection><Properties><Name>Позиции</Name></Properties>
<ChildObjects><Attribute><Properties><Name>Товар</Name>
<Type><v8:Type>cfg:CatalogRef.Товары</v8:Type></Type>
</Properties></Attribute></ChildObjects></TabularSection></ChildObjects>
</Document></MetaDataObject>""", encoding="utf8")

    def build(self):
        return knowledge.lookup("src", create=True)

    def test_index(self):
        self.assertEqual(self.build()["parsed"], 3)
        found = knowledge.lookup("src", "позиции.товар")["matches"]
        self.assertEqual(found[0]["name"], "Документы.Заказ.Позиции.Товар")
        self.assertEqual(knowledge.lookup("src", "лишний")["matches"], [])
        hits = knowledge.lookup("src", "справочники.товары", impact=True)["matches"]
        self.assertEqual({i["kind"] for i in hits}, {"type","use"})
        calls = knowledge.lookup("src", "расчеты.Итог", impact=True)["matches"]
        self.assertEqual(calls[0]["caller"], "Document.ОбработкаПроведения")
        self.assertEqual(calls[0]["line"], 2)
        self.assertEqual(knowledge.lookup("src", "Сумма", impact=True)["matches"][0]["line"], 4)
        self.assertTrue(knowledge.lookup("src", "итог", limit=1)["truncated"])

    def test_demo_form(self):
        form = next((ROOT/"benchmark/end-to-end/B-ui-defects/sources").rglob("Form.xml"))
        shutil.copyfile(form, "src/Form.xml")
        self.build()
        result = knowledge.lookup("src", "Рассчитать")
        self.assertEqual(result["matches"][0]["tool"], "form-info")

    def test_trace_real_form_and_ambiguity(self):
        src = ROOT/"benchmark/end-to-end/B-ui-defects/sources"
        shutil.copytree(src, "src/copy")
        self.build()
        trace = knowledge.lookup("src","Рассчитать",trace=True)
        self.assertFalse(trace["diagnostics"])
        self.assertEqual([r["depth"] for r in trace["matches"]], [0,1,2,3])
        self.assertTrue(trace["matches"][-1]["definition"]["path"].endswith("Ext/ObjectModule.bsl"))
        self.assertTrue(knowledge.lookup("src","Рассчитать",trace=True,limit=2)["truncated"])
        result = knowledge.lookup("src","Очистить",suggest=True)
        self.assertIn("empty handler",str(result["trace"]["diagnostics"]))
        shutil.copytree(src,"src/other")
        self.build()
        ambiguous = knowledge.lookup("src","Рассчитать",trace=True)
        self.assertEqual(len(ambiguous["candidates"]),2)
        self.assertFalse(ambiguous["matches"])
        exact = knowledge.lookup("src","Рассчитать",trace=True,form=trace["matches"][0]["path"])
        self.assertEqual(exact["matches"], trace["matches"])

    def test_document_register_query_and_declared_right(self):
        self.xml.write_text(self.xml.read_text(encoding="utf8").replace(
            "</Name></Properties>", "</Name><RegisterRecords><Item>AccumulationRegister.Остатки</Item>"
            "</RegisterRecords></Properties>", 1),encoding="utf8")
        self.other.write_text('''Процедура Анализ()
    Текст = "ВЫБРАТЬ Поле
    |ИЗ
    | РегистрНакопления.Остатки.Остатки() КАК Склад
    | ЛЕВОЕ СОЕДИНЕНИЕ Документ.Заказ КАК Док
    | // ИЗ Документ.Лишний
    | ГДЕ Имя = ""ЧастныеДанные""";
КонецПроцедуры''',encoding="utf8")
        rights = Path("src/Roles/Оператор/Ext/Rights.xml")
        rights.parent.mkdir(parents=True)
        rights.write_text("""<Rights><object><name>Document.Заказ</name>
          <right><name>Read</name><value>true</value></right>
          <right><name>Delete</name><value>false</value></right></object></Rights>""",encoding="utf8")
        self.build()
        refs = knowledge.lookup("src","РегистрыНакопления.Остатки",impact=True)["matches"]
        self.assertEqual({(ref["kind"],ref["caller"]) for ref in refs},
                         {("register","Документы.Заказ"),("query","Document.Анализ")})
        self.assertEqual(next(r["line"] for r in refs if r["kind"]=="query"),4)
        hits = knowledge.lookup("src","Документы.Заказ",impact=True)["matches"]
        self.assertEqual({r["caller"] for r in hits},{"Роли.Оператор.Read","Document.Анализ"})
        self.assertFalse(knowledge.lookup("src","Лишний")["matches"])
        self.assertNotIn("ЧастныеДанные".encode(), next(Path(".1c-toolkit").glob("*.sqlite")).read_bytes())

    def test_locate_stack_frame_without_log_or_source_text(self):
        src = ROOT/"benchmark/end-to-end/B-ui-defects/sources"
        shutil.copytree(src,"src/one")
        self.build()
        frame = "ВнешняяОбработка.ДемоФорма.Форма.Форма.Форма(20)"
        result = knowledge.lookup("src",frame,locate=True)["matches"][0]
        self.assertEqual(result["routine"]["line"],18)
        self.assertEqual(result["callers"][0]["line"],5)
        self.assertNotIn("Ставка",str(result))
        common = knowledge.lookup("src","ОбщийМодуль.Расчеты.Модуль(8)",locate=True)
        self.assertEqual(common["matches"][0]["routine"]["name"],"Расчеты.Сумма")
        for invalid in [frame+" log text",frame.replace("20","1234")]:
            with self.assertRaises(ValueError):
                knowledge.lookup("src",invalid,locate=True)
        shutil.copytree(src,"src/two")
        self.build()
        ambiguous = knowledge.lookup("src",frame,locate=True)
        self.assertFalse(ambiguous["matches"])
        self.assertEqual(len(ambiguous["candidates"]),2)

    def test_refresh_and_rollback(self):
        self.build()
        self.assertEqual(self.build()["parsed"], 0)
        original = self.xml.read_bytes()
        self.xml.write_bytes(b'<!DOCTYPE x><x/>')
        with self.assertRaises(ValueError):
            self.build()
        self.xml.write_bytes(original)
        self.assertEqual(self.build()["parsed"], 0)
        self.other.write_text("NewCall();")
        with self.assertRaisesRegex(ValueError, "stale"):
            knowledge.lookup("src", "Итог")
        self.assertEqual(self.build()["parsed"], 1)
        self.other.unlink()
        with self.assertRaisesRegex(ValueError, "removed"):
            knowledge.lookup("src", "NewCall")
        self.assertEqual(self.build()["removed"], 1)
        self.assertFalse(knowledge.lookup("src", "NewCall")["matches"])

    def test_command_routing_excludes_unrelated_analysis_skills(self):
        shutil.copytree(ROOT/"benchmark/end-to-end/B-ui-defects/sources","src/demo")
        self.build()
        with redirect_stdout(io.StringIO()):
            self.assertEqual(task_context.main(["init","buttons","--spec",str(ROOT/"benchmark/end-to-end/B-ui-defects/task.md"),
                             "--criteria",str(ROOT/"examples/acceptance/criteria.json"),"--source","src"]),0)
        for name,expected in [("Рассчитать",{"form-info"}),("Очистить",{"form-info","form-validate"})]:
            with redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(task_context.main(["route","buttons","--workflow","managed-form",
                                                    "--knowledge","--query",name]),0)
            report = json.loads(stream.getvalue())
            self.assertEqual({item["id"] for item in report["skills"]},expected)
            self.assertEqual(bool(report["knowledge"]["trace"]["diagnostics"]),name=="Очистить")

    def test_project_scope_and_routing(self):
        self.build()
        with self.assertRaises(toolkit.ToolkitError):
            knowledge.lookup("../src", "Заказ")
        Path("other").mkdir()
        with self.assertRaisesRegex(ValueError, "missing"):
            knowledge.lookup("other", "Заказ")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(task_context.main(["init","sample","--spec",str(ROOT/"benchmark/end-to-end/B-ui-defects/task.md"),
                             "--criteria",str(ROOT/"examples/acceptance/criteria.json"),"--source","src"]), 0)
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(task_context.main(["route","sample","--query","Заказ","--knowledge"]), 0)
        report = json.loads(stream.getvalue())
        self.assertTrue(report["knowledge"]["matches"])
        by_id = {s["id"]:s for s in toolkit.catalog()}
        self.assertIn("meta-info",[s["id"] for s in report["skills"]])
        self.assertTrue(all(not by_id[x["id"]]["capabilities"] for x in report["skills"]))
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(toolkit.main(["knowledge","find","src","Заказ","--limit","0"]), 2)
