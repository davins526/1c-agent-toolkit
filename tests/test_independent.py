"""Packaging, result validation and arithmetic only. No 1C cases run here."""
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"benchmark"))
import independent as bench


class IndependentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)/"packet"
        self.commit = "1"*40
        self.pinned = bench.prepare(self.folder,self.commit)
        self.private = self.folder/"reviewer"

    def test_packet(self):
        raw = (self.folder/"input.zip").read_bytes()
        self.assertEqual(raw,bench.bundle(self.commit))
        self.assertEqual(bench.validate(self.folder,self.commit),self.pinned)
        with ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            self.assertEqual(set(archive.namelist()),set(manifest["files"])|{"manifest.json"})
            for name,sha in manifest["files"].items():
                self.assertEqual(bench.t.sha(archive.read(name)),sha)
                self.assertNotRegex(name,r"reference|expected|\.git|\.py$|reviewer")
            self.assertEqual(sum(n.endswith("/task.md") for n in archive.namelist()),3)
            self.assertEqual(sum(n.endswith("/task.json") for n in archive.namelist()),7)
            self.assertIn("applied/meters/meters.xlsx",archive.namelist())
        with self.assertRaises(FileExistsError):
            bench.prepare(self.folder,self.commit)
        with self.assertRaises(ValueError):
            bench.validate(self.folder,"2"*40)
        (self.folder/"input.zip").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            bench.validate(self.folder,self.commit)

    def observation(self,case,shared=False):
        dest = self.private/case
        path = dest/"observed.json"
        item = bench.check.read(path)
        item.update(status="SUBMITTED",measured=bench.check.read(bench.check.ROOT/"expected.json")[case])
        item["environment"].update(purpose="test",confirmed_test_copy=True,test_base="lab",platform="test",
                                   client="web",role="operator")
        for i,slot in enumerate([item["build"],*item["proof"].values()]):
            file = dest/f"fixture-{i}"
            file.write_bytes(b"shared" if i==1 and shared else (case+str(i)).encode())
            slot.update(file=file.name,sha256=bench.checksum(file))
        path.write_bytes(bench.encode(item))
        return path,item

    def test_observations(self):
        def status():
            report = bench.review(self.folder,self.pinned)
            self.assertFalse(report["all_matched"])
            return report["results"]["receipt"]
        self.assertEqual(status(),"NOT_RUN")
        path,item = self.observation("receipt",True)
        self.assertEqual(status(),"MATCH")
        self.observation("sync",True)
        self.assertEqual(status(),"REUSED_EVIDENCE")
        item["environment"]["purpose"]="production"
        path.write_bytes(bench.encode(item))
        self.assertEqual(status(),"INVALID")
        item["environment"]["purpose"]="test"
        item["measured"]["due"]=1
        path.write_bytes(bench.encode(item))
        self.assertEqual(status(),"MISMATCH")
        item["commit"]="2"*40
        path.write_bytes(bench.encode(item))
        self.assertEqual(status(),"INVALID")
        path.write_text('{"status":"BLOCKED","status":"FAIL"}')
        self.assertEqual(status(),"INVALID")

    def test_paired_counters(self):
        path = self.private/"pairs.csv"
        with path.open(encoding="utf8") as stream:
            rows = list(csv.DictReader(stream))
        with self.assertRaises(ValueError):
            bench.pairs(path,self.commit)
        for i,row in enumerate(rows):
            proof=self.private/f"run-{i}"
            proof.write_text(str(i))
            row.update({k:"NA" for k in bench.HEADER[7:17]})
            row.update(model="fixture",client="web",role="user",fixture_hash="a"*64,
                       input_tokens="100" if row["variant"]=="A" else "75",output_tokens="10",
                       cached_tokens="25" if row["variant"]=="A" else "15",missed_checks="0",
                       compaction="yes",status="PASS",proof=proof.name)
        def calculate():
            with path.open("w",newline="",encoding="utf8") as stream:
                writer=csv.DictWriter(stream,fieldnames=bench.HEADER)
                writer.writeheader()
                writer.writerows(rows)
            return bench.pairs(path,self.commit)
        rows[0]["status"]="FAIL"
        result = calculate()
        self.assertEqual(result["accepted_of_three"],{"A":2,"B":3})
        self.assertEqual(result["metrics"]["total_tokens"],dict(n=2,median_B_minus_A=-25))
        self.assertIsNone(result["metrics"]["prompts"]["median_B_minus_A"])
        self.assertIsNone(result["median_reduction_percent"]["total_tokens"])
        rows[0]["status"]="PASS"
        self.assertAlmostEqual(calculate()["median_reduction_percent"]["total_tokens"],22.727)
        rows[1]["proof"]=rows[0]["proof"]
        with self.assertRaisesRegex(ValueError,"duplicate"):
            calculate()
        rows[1]["proof"]="run-1"
        rows[1]["client"]="thin"
        with self.assertRaisesRegex(ValueError,"conditions"):
            calculate()
