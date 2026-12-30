"""Create the input workbook or compare independently collected observations, never self-certify."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).parent
sys.path.insert(0,str(ROOT.resolve().parents[1]/"scripts"))
import toolkit as t
def unique(items):
    values = dict(items)
    if len(values)!=len(items):
        raise ValueError("duplicate JSON field")
    return values


def read(path):
    return json.loads(t.no_links(path).read_text("utf-8-sig"), object_pairs_hook=unique)


def entry(name):
    info = ZipInfo(name)
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    return info


inputs = read(ROOT/"cases.json")
CASES = {c["id"]: c for c in inputs}
if len(CASES)!=len(inputs):
    raise ValueError("duplicate case")


def workbook(path):
    # Only the fixed, non-formula rows in the synthetic fixture.
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    types = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    def relationship(kind,target):
        return (f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f'<Relationship Id="rId1" Type="{rel}/{kind}" Target="{target}"/></Relationships>')
    with ZipFile(path,"x") as z:
        z.writestr(entry("[Content_Types].xml"), '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   f'<Override PartName="/xl/workbook.xml" ContentType="{types}sheet.main+xml"/>'
                   f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{types}worksheet+xml"/></Types>')
        z.writestr(entry("_rels/.rels"),relationship("officeDocument","xl/workbook.xml"))
        z.writestr(entry("xl/_rels/workbook.xml.rels"),relationship("worksheet","worksheets/sheet1.xml"))
        z.writestr(entry("xl/workbook.xml"),f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>'
                   '<sheet name="Данные" sheetId="1" r:id="rId1"/></sheets></workbook>')
        rows = []
        for i,row in enumerate(CASES["meters"]["input"],1):
            cells = []
            for col,v in zip("ABCDE",row):
                body = f't="inlineStr"><is><t>{escape(v)}</t></is>' if isinstance(v,str) else f't="n"><v>{v}</v>'
                cells.append(f'<c r="{col}{i}" {body}</c>')
            rows.append(f'<row r="{i}">{"".join(cells)}</row>')
        z.writestr(entry("xl/worksheets/sheet1.xml"),f'<worksheet xmlns="{main}"><sheetData>{"".join(rows)}</sheetData></worksheet>')


def compare(case, path, *, actual=None, evidence=None):
    expected = read(ROOT/"expected.json")[case]
    if actual is None:
        actual = read(path)
    if actual["case"] != case or json.dumps(actual["measured"],sort_keys=True)!=json.dumps(expected,sort_keys=True):
        return False
    seen = set()
    for key in CASES[case]["proof"]:
        item = actual["proof"][key]
        p = t.inside(path.absolute().parent,item["file"])
        if p==path.absolute() or not p.is_file() or not p.stat().st_size:
            return False
        with p.open("rb") as stream:
            digest = hashlib.file_digest(stream,"sha256").hexdigest()
        if digest in seen or digest!=item["sha256"]:
            return False
        seen.add(digest)
    if evidence is not None:
        evidence.update(seen)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case",choices=["xlsx",*CASES])
    parser.add_argument("path",type=Path)
    args = parser.parse_args()
    if args.case=="xlsx":
        workbook(args.path)
    else:
        try:
            matched = compare(args.case,args.path)
        except (ValueError,TypeError,KeyError,RuntimeError,OSError,t.ToolkitError):
            matched = False
        print("MATCH (review evidence independently)" if matched else "MISMATCH or missing evidence")
        sys.exit(int(not matched))
