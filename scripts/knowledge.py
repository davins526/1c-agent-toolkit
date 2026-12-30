"""Local, opt-in navigation of 1C XML/BSL exports. Never launches a client or executes source."""
import argparse
from collections import deque
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from contextlib import closing

import toolkit as t
import workload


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
SCHEMA = "4"
EDGES = ("call", "use", "type", "handler", "register", "query", "right")
TABLES = {k.casefold():v for k,v in OBJECTS.items() if v}
TABLES.update({"справочник":"Справочники", "документ":"Документы",
               "регистрсведений":"РегистрыСведений", "регистрнакопления":"РегистрыНакопления",
               "регистрбухгалтерии":"РегистрыБухгалтерии", "перечисление":"Перечисления"})
QUERY_SOURCE = re.compile(rf"\b(?:из|from|соединение|join)\s+({WORD})\.({WORD})", re.I)


def module_name(path):
    """Distinguish same-named form and object modules in a Designer export."""
    parts = Path(path).parts
    stem = Path(path).stem
    if len(parts) >= 3 and parts[-3:] == ("Ext", "Form", "Module.bsl"):
        return ".".join((*parts[:-3], "Form"))
    if len(parts) >= 3 and parts[-2].lower() == "ext":
        if stem.lower() == "module":
            return parts[-3]
        return ".".join((*parts[:-2], stem))
    return stem


def xml_rows(path, data):
    from lxml import etree
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    root = etree.fromstring(data, parser)
    if root.getroottree().docinfo.doctype:
        raise ValueError(f"DTD refused in {path}")
    parts = Path(path).parts
    if (etree.QName(root).localname == "Rights" and len(parts)>=4 and parts[-4]=="Roles"
            and parts[-2:]==("Ext","Rights.xml") and re.fullmatch(WORD, parts[-3])):
        for obj in root.findall("./{*}object"):
            kind, _, name = (obj.findtext("{*}name") or "").partition(".")
            if not OBJECTS.get(kind) or not re.fullmatch(WORD, name):
                continue
            for right in obj.findall("./{*}right"):
                permission = right.findtext("{*}name") or ""
                if right.findtext("{*}value") == "true" and re.fullmatch(WORD, permission):
                    yield "right", OBJECTS[kind]+"."+name, right.sourceline, "Роли."+parts[-3]+"."+permission
        return
    if etree.QName(root).localname == "Form":
        for item in root.findall("./{*}Commands/{*}Command"):
            command = item.get("name", "")
            if re.fullmatch(WORD, command):
                yield "Command", command, item.sourceline, "form-info"
                action = item.find("{*}Action")
                if action is not None and re.fullmatch(WORD, (action.text or "").strip()):
                    module = module_name(Path(path).with_suffix("") / "Module.bsl")
                    yield "handler", module+"."+action.text.strip(), action.sourceline, command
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
        if kind == "Document":
            for ref in obj.findall("./{*}Properties/{*}RegisterRecords/{*}Item"):
                group, _, target = (ref.text or "").strip().partition(".")
                if group.endswith("Register") and group in OBJECTS and re.fullmatch(WORD, target):
                    yield "register", OBJECTS[group]+"."+target, ref.sourceline, key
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
    from bsl_review import annotations
    code = data.decode("utf-8-sig")
    yield from annotations(path, code)
    parts = Path(path).parts
    module = module_name(path)
    owner = module
    line, offset = 1, 0
    for m in TOKENS.finditer(code):
        line += code.count("\n", offset, m.start())
        offset = m.start()
        if m["ignored"] and m["ignored"].startswith('"'):
            # Keep only table identifiers, never SQL text, parameter values or strings.
            literal = m["ignored"]
            if re.search(r"\b(?:выбрать|select)\b", literal, re.I):
                query = "\n".join(re.sub(r'""[^"]*""', " ", fragment).split("//",1)[0].lstrip(" \t|")
                                  for fragment in literal.splitlines())
                for ref in QUERY_SOURCE.finditer(query):
                    group = TABLES.get(ref[1].casefold())
                    if group:
                        yield "query", group+"."+ref[2], line+query.count("\n",0,ref.start(1)), owner
        elif m["start"]:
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
            elif (len(parts) >= 6 and parts[-5] == "Forms" and parts[-3:] == ("Ext","Form","Module.bsl")
                  and target.count(".") == 1 and target.split(".")[0].casefold() in ("объект","object")):
                target = ".".join((*parts[:-5], "ObjectModule", target.split(".")[1]))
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
    resources = workload.policy()
    db.execute("PRAGMA cache_size=-%d" % resources["cache_kib"])
    db.execute("BEGIN IMMEDIATE" if create else "BEGIN")
    if create:
        db.execute("CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, hash TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS symbols(path TEXT, kind TEXT, name TEXT, line INT, detail TEXT, key TEXT)")
        db.execute("CREATE INDEX IF NOT EXISTS by_file ON symbols(path)")
        db.execute("CREATE INDEX IF NOT EXISTS by_key ON symbols(key)")
        db.execute("CREATE INDEX IF NOT EXISTS by_owner ON symbols(detail,kind)")
        db.execute("CREATE TABLE IF NOT EXISTS scope(id TEXT PRIMARY KEY)")
    key = t.sha((SCHEMA + str(base)).encode())
    row = db.execute("SELECT id FROM scope").fetchone()
    if create and row and row[0] in {t.sha((v+str(base)).encode()) for v in ("1","2","3")}:
        db.execute("DELETE FROM files")
        db.execute("DELETE FROM symbols")
        db.execute("DELETE FROM scope")
        row = None
    if row and row[0] != key:
        raise ValueError("different project or schema; rebuild in a clean cache")
    if create and not row:
        db.execute("INSERT INTO scope VALUES (?)", (key,))
    if not create and not row:
        raise ValueError("missing index binding")
    old = dict(db.execute("SELECT path,hash FROM files"))
    changed = total = 0
    hashes = {}
    for p,digest in workload.hashes(sources(base), resources["workers"]):
        rel = p.relative_to(base).as_posix()
        hashes[rel] = digest
        total += 1
        if old.pop(rel, None) == digest:
            continue
        if not create:
            raise ValueError("stale index; repeat knowledge build")
        changed += 1
        data = p.read_bytes()
        if t.sha(data) != digest:
            raise ValueError("export changed during indexing")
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
    return dict(files=total, parsed=changed, removed=len(old), resources=resources,
                revision=t.sha(json.dumps(hashes, sort_keys=True).encode()))


def trace_command(db, base, term, limit, depth, form):
    """Follow one unambiguous managed command. Only resolve declarations in this export."""
    import acceptance
    forms = db.execute("SELECT path,name,line FROM symbols WHERE key=? AND kind='Command' "
                       "AND detail='form-info' AND (? IS NULL OR path=?) ORDER BY path LIMIT ?",
                       (term, form, form, limit+1)).fetchall()
    if len(forms) != 1:
        return dict(matches=[], diagnostics=["select exactly one command using --form" if forms else "command not found"],
                    candidates=[r[0] for r in forms[:limit]], truncated=len(forms)>limit)
    path, command, line = forms[0]
    xml = t.inside(base, path)
    module = t.no_links(xml.with_suffix("") / "Module.bsl")
    issues = acceptance.form_errors(xml, module, command) if module.is_file() else ["missing form module"]
    rows = [dict(kind="Command", name=command, path=path, line=line, depth=0)]
    queue = deque([(command, "handler", 1)])
    seen = set()
    while queue and len(rows) < limit:
        owner, kind, level = queue.popleft()
        if owner in seen:
            continue
        seen.add(owner)
        edges = db.execute("SELECT path,line,name,key FROM symbols WHERE detail=? AND kind=? "
                           "AND (?='call' OR path=?) ORDER BY path,line LIMIT ?",
                           (owner,kind,kind,path,limit+1))
        for origin, at, name, key in edges:
            if len(rows) >= limit:
                return dict(matches=rows, diagnostics=issues, truncated=True)
            matches = db.execute("SELECT path,line,name FROM symbols WHERE key=? AND kind='routine' LIMIT 2",
                                 (key,)).fetchall()
            item = dict(kind=kind, name=name, caller=owner, path=origin, line=at, depth=level)
            if len(matches)==1:
                file, number, declared = matches[0]
                item["definition"] = dict(path=file, line=number)
                if level < depth:
                    queue.append((declared, "call", level+1))
            else:
                item["resolution"] = "ambiguous" if matches else "unresolved"
            rows.append(item)
    return dict(matches=rows, diagnostics=issues, truncated=bool(queue))


def locate_frame(db, base, frame, limit):
    """Match a single sanitized Designer stack frame. Never print or store the failing line."""
    match = re.fullmatch(rf"({WORD}(?:\.{WORD}){{2,4}})\(([1-9][0-9]{{0,7}})\)", frame)
    if not match:
        raise ValueError("expected one module address and (line), without log text")
    parts = match[1].casefold().split(".")
    line = int(match[2])
    folders = {"документ":"documents", "справочник":"catalogs", "общиймодуль":"commonmodules",
               "обработка":"dataprocessors", "отчет":"reports", "внешняяобработка":"",
               "внешнийотчет":"", "регистрсведений":"informationregisters",
               "регистрнакопления":"accumulationregisters"}
    files = {"модульобъекта":"objectmodule.bsl", "модульменеджера":"managermodule.bsl",
             "модульнаборазаписей":"recordsetmodule.bsl", "модуль":"module.bsl"}
    if parts[0] not in folders:
        raise ValueError("unsupported module kind")
    tail = [folders[parts[0]], parts[1]]
    if len(parts)==5 and parts[2]==parts[-1]=="форма":
        tail.extend(["forms",parts[3],"ext","form","module.bsl"])
    elif len(parts)==3 and parts[2] in files:
        tail.extend(["ext",files[parts[2]]])
    else:
        raise ValueError("unsupported module address")
    suffix = "/" + "/".join(filter(None,tail))
    candidates = [p for p, in db.execute("SELECT path FROM files WHERE path LIKE '%.bsl' ORDER BY path")
                  if ("/"+p.casefold()).endswith(suffix)]
    if len(candidates)!=1:
        return dict(matches=[],candidates=candidates[:limit],truncated=len(candidates)>limit,
                    diagnostics=["ambiguous module" if candidates else "module not found"])
    path = candidates[0]
    source = t.inside(base,path).read_text(encoding="utf-8-sig")
    if line > len(source.splitlines()):
        raise ValueError("frame line outside current file; check source revision")
    routine = None
    number, previous = 1, 0
    for token in TOKENS.finditer(source):
        number += source.count("\n",previous,token.start())
        previous = token.start()
        if number > line:
            break
        if token["start"]:
            routine = dict(name=module_name(path)+"."+token["name"], line=number)
        elif token["end"] and number < line:
            routine = None
    refs = []
    if routine:
        rows = db.execute("SELECT path,line,detail FROM symbols WHERE key=? AND kind IN ('call','handler') "
                          "ORDER BY path,line LIMIT ?", (routine["name"].casefold(), limit+1))
        refs = [dict(path=p,line=n,caller=owner) for p,n,owner in rows]
    return dict(matches=[dict(path=path,line=line,routine=routine,callers=refs[:limit])],
                truncated=len(refs)>limit,diagnostics=[])


def lookup(source, query=None, limit=10, impact=False, create=False, *, trace=False, depth=3, form=None,
           suggest=False, locate=False, review=None):
    base = workspace(source)
    with closing(connect(base, create)) as db, db:
        result = refresh(db, base, create)
        if create:
            return result
        if (review not in ("analyze","bsp") and not (query or "").strip()) or not 1 <= limit <= 50 or not 1 <= depth <= 6:
            raise ValueError("provide a query, limit 1..50 and depth 1..6")
        term = (query or "").strip().casefold()
        if review:
            import bsl_review
            db.create_function("fold",1,str.casefold)
            result.update(static_only=True,depth_limit=depth,**bsl_review.review(db,review,term,limit,depth))
            return result
        if locate:
            result.update(static_only=True, **locate_frame(db,base,query.strip(),limit))
            return result
        if trace:
            result.update(static_only=True, depth_limit=depth,
                          **trace_command(db,base,term,limit,depth,form))
            return result
        sql = ("SELECT path,kind,name,line,detail FROM symbols WHERE "
               + (f"kind IN {EDGES} AND (key=? OR substr(key,-length(?)-1)='.'||?)"
                  if impact else "instr(key,?)>0")
               + f" ORDER BY key<>?, kind IN {EDGES}, length(key),path,line LIMIT ?")
        args = ([term]*3 if impact else [term]) + [term, limit+1]
        rows = db.execute(sql, args).fetchall()
        result.update(truncated=len(rows)>limit, static_only=True, matches=[])
        for path, kind, name, line, detail in rows[:limit]:
            item = dict(path=path, kind=kind, name=name, line=line)
            item["caller" if kind in EDGES else "tool"] = detail
            result["matches"].append(item)
        if suggest and any(r["kind"]=="Command" and r.get("tool")=="form-info" and r["name"].casefold()==term
                           for r in result["matches"]):
            result["trace"] = trace_command(db,base,term,limit,depth,form)
        return result


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build","find","impact","trace","locate","analyze","bsp","regress"))
    parser.add_argument("source", help="relative dedicated XML/BSL export directory")
    parser.add_argument("query", nargs="?")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--form", help="exact Form.xml path relative to the export (trace)")
    parser.add_argument("--depth", type=int, default=3, help="trace depth 1..6")
    a = parser.parse_args(argv)
    if a.form and a.action!="trace":
        parser.error("--form is only available for trace")
    try:
        result = lookup(a.source, a.query, a.limit, a.action=="impact", a.action=="build",
                        trace=a.action=="trace", depth=a.depth, form=a.form, locate=a.action=="locate",
                        review=a.action if a.action in ("analyze","bsp","regress") else None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return int(bool(result.get("diagnostics")))
    except ImportError:
        print("Install lxml from requirements-upstream.txt", file=sys.stderr)
    except (ValueError, OSError, sqlite3.Error, t.ToolkitError) as exc:
        print("Knowledge index:", exc, file=sys.stderr)
    return 2
