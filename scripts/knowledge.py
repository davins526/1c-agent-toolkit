"""Local, opt-in navigation of 1C XML/BSL exports. Never launches a client or executes source."""
import argparse
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from contextlib import closing

import toolkit as t


OBJECTS = {
    "Catalog": "Справочники", "Document": "Документы",
    "InformationRegister": "РегистрыСведений", "AccumulationRegister": "РегистрыНакопления",
    "AccountingRegister": "РегистрыБухгалтерии", "Enum": "Перечисления",
    "Report": "Отчеты", "DataProcessor": "Обработки", "Constant": "Константы",
    "CommonModule": "", "ExternalDataProcessor": "", "ExternalReport": "",
    "Role": "Роли", "Form": "Формы", "Subsystem": "Подсистемы",
}
FIELDS = {"Attribute", "Dimension", "Resource", "TabularSection", "Command"}
WORD = r"[^\W\d]\w*"
TOKENS = re.compile(
    rf'(?P<ignored>//[^\n]*|"(?:[^"]|"")*"|\'[^\']*\'|^\s*#.*$)'
    rf'|(?P<start>\b(?:Процедура|Функция|Procedure|Function)\s+(?P<name>{WORD})\s*\()'
    rf'|(?P<end>\b(?:КонецПроцедуры|КонецФункции|EndProcedure|EndFunction)\b)'
    rf'|(?P<call>(?<![\w.]){WORD}(?:\s*\.\s*{WORD})*)\s*\(', re.I | re.M)
SKIP = {"если", "if", "для", "for", "while", "пока", "возврат", "return", "и", "или", "and", "or", "не", "not"}
GROUPS = {v.casefold() for v in OBJECTS.values() if v}
GROUPS.update(("catalogs", "documents", "informationregisters", "accumulationregisters"))
HINTS = {"Form": "form-info", "Role": "role-info", "Subsystem": "subsystem-info",
         "Configuration": "cf-info", "ExternalDataProcessor": "epf-validate"}
SCHEMA = "1"


def xml_rows(path, data):
    from lxml import etree
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    root = etree.fromstring(data, parser)
    if root.getroottree().docinfo.doctype:
        raise ValueError(f"DTD refused in {path}")
    if etree.QName(root).localname == "Form":
        for item in root.findall("./{*}Commands/{*}Command"):
            command = item.get("name", "")
            if re.fullmatch(WORD, command):
                yield "Command", command, item.sourceline, "form-info"
        return
    if etree.QName(root).localname != "MetaDataObject":
        return
    for obj in root:
        if not isinstance(obj.tag, str):
            continue
        kind = etree.QName(obj).localname
        name = obj.findtext("./{*}Properties/{*}Name")
        if not name or not re.fullmatch(WORD, name):
            continue
        prefix = OBJECTS.get(kind, kind)
        key = f"{prefix}.{name}" if prefix else name
        hint = HINTS.get(kind, "meta-info")
        yield kind, key, obj.sourceline, hint
        for prop in obj.iterdescendants():
            if not isinstance(prop.tag, str):
                continue
            tag = etree.QName(prop).localname
            if tag not in FIELDS:
                continue
            child = prop.findtext("./{*}Properties/{*}Name")
            if child and re.fullmatch(WORD, child):
                parent = next((p.findtext("./{*}Properties/{*}Name") for p in prop.iterancestors()
                               if etree.QName(p).localname == "TabularSection"), None)
                field = ".".join(filter(None, (key, parent, child)))
                yield tag, field, prop.sourceline, hint
                for ref in prop.findall("./{*}Properties/{*}Type/{*}Type"):
                    refkind, _, target = (ref.text or "").split(":")[-1].partition(".")
                    group = OBJECTS.get(refkind.removesuffix("Ref"))
                    if group and re.fullmatch(WORD, target):
                        yield "type", group+"."+target, ref.sourceline, field


def bsl_rows(path, data):
    code = data.decode("utf-8-sig")
    parts = Path(path).parts
    module = Path(path).stem
    if len(parts) >= 3 and parts[-2].lower() == "ext" and module.lower() == "module":
        module = parts[-3]
    owner = module
    line, offset = 1, 0
    for m in TOKENS.finditer(code):
        line += code.count("\n", offset, m.start())
        offset = m.start()
        if m["start"]:
            owner = module + "." + m["name"]
            yield "routine", owner, line, "bsl"
        elif m["end"]:
            owner = module
        elif m["call"]:
            target = re.sub(r"\s+", "", m["call"])
            if target.casefold() in SKIP:
                continue
            if "." not in target:
                target = module + "." + target
            yield "call", target, line, owner
            if target.split(".")[0].casefold() in GROUPS and target.count(".") >= 2:
                yield "use", ".".join(target.split(".")[:2]), line, owner


def sources(base):
    def fail(error):
        raise error
    for folder, dirs, files in os.walk(base, onerror=fail):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in dirs:
            t.no_links(Path(folder) / name)
        for name in sorted(files):
            if name.lower().endswith((".xml", ".bsl")) and not name.startswith("."):
                yield t.no_links(Path(folder) / name)


def workspace(source):
    base = t.inside(Path.cwd(), source)
    if not base.is_dir() or any(v.startswith(".") for v in base.relative_to(Path.cwd()).parts):
        raise ValueError("use a dedicated export subdirectory in this project")
    return base


def connect(base, create):
    scope = t.sha(str(base).encode())
    folder = t.inside(Path.cwd(), ".1c-toolkit")
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
        ignore = t.inside(folder, ".gitignore")
        if not ignore.exists():
            t.atomic_write(ignore, b"*\n")
    db = t.inside(folder, "knowledge-" + scope + ".sqlite")
    if not create and not db.is_file():
        raise ValueError("index missing; run knowledge build")
    for suffix in ("-journal", "-shm", "-wal"):
        t.no_links(Path(str(db) + suffix))
    conn = sqlite3.connect(db, timeout=10)
    conn.execute("PRAGMA trusted_schema=OFF")
    return conn


def refresh(db, base, create):
    db.execute("BEGIN IMMEDIATE" if create else "BEGIN")
    if create:
        db.execute("CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, hash TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS symbols(path TEXT, kind TEXT, name TEXT, line INT, detail TEXT, key TEXT)")
        db.execute("CREATE INDEX IF NOT EXISTS by_file ON symbols(path)")
        db.execute("CREATE INDEX IF NOT EXISTS by_key ON symbols(key)")
        db.execute("CREATE TABLE IF NOT EXISTS scope(id TEXT PRIMARY KEY)")
    key = t.sha((SCHEMA + str(base)).encode())
    row = db.execute("SELECT id FROM scope").fetchone()
    if row and row[0] != key:
        raise ValueError("different project or schema; rebuild in a clean cache")
    if create and not row:
        db.execute("INSERT INTO scope VALUES (?)", (key,))
    if not create and not row:
        raise ValueError("missing index binding")
    old = dict(db.execute("SELECT path,hash FROM files"))
    changed = total = 0
    hashes = {}
    for p in sources(base):
        rel = p.relative_to(base).as_posix()
        data = p.read_bytes()
        digest = t.sha(data)
        hashes[rel] = digest
        total += 1
        if old.pop(rel, None) == digest:
            continue
        if not create:
            raise ValueError("stale index; repeat knowledge build")
        changed += 1
        db.execute("DELETE FROM symbols WHERE path=?", (rel,))
        rows = bsl_rows if p.suffix.lower() == ".bsl" else xml_rows
        try:
            db.executemany("INSERT INTO symbols VALUES (?,?,?,?,?,?)",
                           ((rel, kind, name, line, detail, name.casefold())
                            for kind, name, line, detail in rows(rel, data)))
        except (SyntaxError, UnicodeError) as exc:
            raise ValueError(f"cannot parse {rel}; check XML or UTF-8 encoding") from exc
        db.execute("INSERT OR REPLACE INTO files VALUES (?,?)", (rel, digest))
    if old and not create:
        raise ValueError("files removed; repeat knowledge build")
    for rel in old:
        db.execute("DELETE FROM files WHERE path=?", (rel,))
        db.execute("DELETE FROM symbols WHERE path=?", (rel,))
    if not total:
        raise ValueError("empty XML/BSL export")
    return dict(files=total, parsed=changed, removed=len(old),
                revision=t.sha(json.dumps(hashes, sort_keys=True).encode()))


def lookup(source, query=None, limit=10, impact=False, create=False):
    base = workspace(source)
    with closing(connect(base, create)) as db, db:
        result = refresh(db, base, create)
        if create:
            return result
        if not query or not query.strip() or not 1 <= limit <= 50:
            raise ValueError("provide a query and limit 1..50")
        term = query.strip().casefold()
        sql = ("SELECT path,kind,name,line,detail FROM symbols WHERE "
               + ("kind IN ('call','use','type') AND (key=? OR substr(key,-length(?)-1)='.'||?)"
                  if impact else "instr(key,?)>0")
               + " ORDER BY key<>?, kind IN ('call','use','type'), length(key),path,line LIMIT ?")
        args = ([term]*3 if impact else [term]) + [term, limit+1]
        rows = db.execute(sql, args).fetchall()
        result.update(truncated=len(rows)>limit, static_only=True, matches=[])
        for path, kind, name, line, detail in rows[:limit]:
            item = dict(path=path, kind=kind, name=name, line=line)
            item["caller" if kind in ("call","use","type") else "tool"] = detail
            result["matches"].append(item)
        return result


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build","find","impact"))
    parser.add_argument("source", help="relative dedicated XML/BSL export directory")
    parser.add_argument("query", nargs="?")
    parser.add_argument("--limit", type=int, default=10)
    a = parser.parse_args(argv)
    try:
        print(json.dumps(lookup(a.source, a.query, a.limit, a.action=="impact", a.action=="build"),
                         ensure_ascii=False, indent=2))
        return 0
    except ImportError:
        print("Install lxml from requirements-upstream.txt", file=sys.stderr)
    except (ValueError, OSError, sqlite3.Error, t.ToolkitError) as exc:
        print("Knowledge index:", exc, file=sys.stderr)
    return 2
