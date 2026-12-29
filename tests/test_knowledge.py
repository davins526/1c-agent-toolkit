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
