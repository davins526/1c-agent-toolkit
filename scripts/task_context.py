"""Optional local task state. SQLite transactions back the three human-readable views."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import uuid
from contextlib import closing

import workload
import acceptance
import toolkit as t

STAGES = ("ANALYSIS", "IMPLEMENTATION", "BUILD", "TEST", "ACCEPTANCE")
ACTIONS = "brief excerpt session init revise checkpoint resume status summary route evidence check report recover learn recall".split()
SIGNALS = ("started","uncertain","reconciled","discovered","read","called","succeeded","failed","blocked","diagnosed")
SECRET = re.compile(r"(?i)bearer\s+|(?:password|secret|token|пароль|api[_-]?key)[\"']?\s*[:=]|-----BEGIN .*PRIVATE KEY|://[^/\s]+@|gh[pousr]_\w{16,}")
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pack(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":"), allow_nan=False)


def digest(value):
    return t.sha(pack(value).encode())


def approved(value):
    require(not SECRET.search(pack(value)), "remove credentials before recording")
    return value


def read(path):
    require(path and path.is_file() and path.stat().st_size <= 512000, "missing or oversized input")
    return json.loads(t.no_links(path.absolute()).read_text(encoding="utf-8-sig"))


def validate(data, name):
    from jsonschema import Draft202012Validator
    schema = t.read_json(t.ROOT/f"schemas/{name}.schema.json")
    error = next(Draft202012Validator(schema).iter_errors(data),None)
    if error:
        raise ValueError(f"{name}: invalid {error.json_path} ({error.validator})")


def identity(a):
    context = read(a.context) if a.context else dict(test_base="offline",identity="offline",
                configuration="offline",platform="offline",client="none")
    fields = ("test_base","identity","configuration","platform","client")
    require(isinstance(context,dict) and set(context)==set(fields) and
            all(isinstance(v,str) and 0<len(v.strip())<=128 for v in context.values()),"invalid sanitized context")
    require(context["client"] in acceptance.CLIENTS,"invalid client")
    if context["client"]!="none":
        require(all(context[f].lower() not in ("offline","unknown","none") for f in fields),"incomplete live identity")
    require(NAME.fullmatch(a.profile) and a.agent in t.load_agents(),"invalid profile or adapter")
    return approved(dict(context, project=t.sha(str(Path.cwd()).encode()), agent=a.agent,
                         profile=a.profile, home=t.sha(os.getenv("HERMES_HOME","").encode()) if a.agent=="hermes" else None,
                         task=a.id))


def fingerprint(path):
    root = t.inside(Path.cwd(),path)
    require(root.exists() and ".1c-toolkit" not in (p.casefold() for p in root.parts),"missing or invalid source")
    if root.is_file():
        return workload.checksum(root)
    files = {}
    for p in sorted(root.rglob("*")):
        t.no_links(p)
        if p.is_file():
            files[p.relative_to(root).as_posix()] = workload.checksum(p)
    require(files,"empty source tree")
    return digest(files)


def binding(s):
    return dict(s["identity"], requirement_sha256=s["requirement_sha256"],
                revision=s["criteria"]["revision"], source_sha256=fingerprint(s["source"]),
                artifact_sha256=fingerprint(s["artifact"]) if s["artifact"] else None)


def views(s):
    return {"TASK.md":s["spec"]+"\n\n"+pack(s["identity"])+"\n\n"+pack(s["criteria"])+"\n",
            "STATE.json":json.dumps(dict({k:v for k,v in s.items() if k not in ("events","spec","results")},
                                    evidence=[dict(id=i["id"],status=i["status"],proof=i.get("evidence",{}).get("artifact"))
                                              for i in (s["results"] or {}).get("results",[])]),
                                    indent=2,sort_keys=True,ensure_ascii=False)+"\n",
            "EVIDENCE.jsonl":"".join(pack(e)+"\n" for e in s["events"])}


def reset(s,now):
    s.update(binding=now, results=None, facts={}, signals={}, retry={}, stage="ANALYSIS",
             next="Recheck changes against TASK.md", progress=[], blockers=[])


def record(s,tool,status,code="",origin="manual",**details):
    s["events"].append(dict(task=s["identity"]["task"], requirement=s["criteria"]["requirement_id"],
        call=uuid.uuid4().hex,time=dt.datetime.now(dt.timezone.utc).isoformat(),stage=s["stage"],
        tool=tool,status=status,origin=origin,code=code,binding=digest(s["binding"]),**details))


def new_task(a,who,old):
    criteria = read(a.criteria)
    validate(criteria,"acceptance-criteria")
    require(a.spec and a.spec.is_file() and a.source,"provide --spec, --criteria and --source")
    spec = t.no_links(a.spec.absolute()).read_text(encoding="utf-8-sig").strip()
    require(0<len(spec)<=65536 and len({c["id"] for c in criteria["criteria"]})==len(criteria["criteria"]),
            "empty/oversized spec or duplicate criteria")
    require(not criteria["ui_impact"] or {"L3","L4"} <= {c["level"] for c in criteria["criteria"]},
            "UI requires L3 and L4")
    require(1<=a.limit<=20,"retry limit must be 1..20")
    if old:
        require(not old.get("pending"),"reconcile pending operations before revision")
        require(a.previous==old["requirement_sha256"] and a.reason and
                criteria["revision"]!=old["criteria"]["revision"],"explicit reason, new revision and previous hash required")
    s = dict(schema_version=1,identity=who,criteria=criteria,spec=spec,source=a.source,
             artifact=a.artifact,limit=a.limit,events=old["events"] if old else [],
             requirement_sha256=digest([spec,criteria]),generation=old["generation"] if old else 0)
    reset(s,binding(s))
    record(s,"requirements",a.action,reason=a.reason)
    return s


def event(s,a):
    require(a.tool and NAME.fullmatch(a.tool) and a.signal,"supply --tool and --signal")
    key = a.tool
    pending = s.setdefault("pending", {})
    if pending:
        require(a.signal not in ("called","started"),"reconcile the pending operation before another call")
    if key in pending:
        require(a.signal in ("uncertain","reconciled") or
                (a.signal=="succeeded" and not pending[key]["unknown"] and
                 pending[key]["binding"]==digest(s["binding"])), "reconcile the pending action first")
    if a.signal=="started":
        require(a.reason and not pending, "record the action or reconcile the pending call first")
        pending[key]=dict(binding=digest(s["binding"]),action=a.reason,unknown=False)
        s["results"]=None
    if a.signal in ("uncertain","reconciled"):
        require(key in pending and (a.reason or "").strip(), "provide pending tool and reconciliation reference")
        pending[key]["unknown"]=True
    if a.signal in ("succeeded","reconciled"):
        pending.pop(key,None)
    sig = re.sub(r"0x[\da-f]+|\d+","#",(a.code or "unknown").lower().strip())
    retry = s["retry"].get(key,{})
    if retry.get("count",0)>=s["limit"] and a.signal not in ("diagnosed","blocked","uncertain","reconciled"):
        raise ValueError("retry limit; record a diagnosis and new approach or BLOCKED")
    if a.signal=="failed":
        s["retry"][key]=dict(signature=sig,count=1+(retry.get("count",0) if retry.get("signature")==sig else 0))
    elif a.signal in ("diagnosed","succeeded"):
        require(a.reason,"supply diagnostic/proof reference")
        s["retry"].pop(key,None)
    if a.signal in ("failed","blocked","diagnosed"):
        s["results"]=None
        if key not in s["blockers"]:
            s["blockers"].append(key)
    if a.signal=="succeeded" and key in s["blockers"]:
        s["blockers"].remove(key)
    s["signals"].setdefault(key,{})[a.signal]=a.reason or a.code or "manual"
    record(s,key,a.signal,a.code or "",reference=a.reason)


def route(s,a):
    require(not s.get("pending"),"reconcile pending work before routing")
    profiles = t.read_json(t.ROOT/"catalog/profiles.json")["profiles"]
    require(a.selection in profiles,"unknown skill profile")
    allow = t.allowed_capabilities(a)
    installed = set()
    if a.skills_dir:
        skills = t.no_links(a.skills_dir.absolute())
        for item in t.catalog():
            if t.inside(skills,item["id"]+"/SKILL.md").is_file():
                installed.add(item["id"])
    workflows = {p.stem:p for p in (t.ROOT/"workflows").glob("*.md")}
    require(a.workflow in workflows,"unknown workflow")
    workflow=workflows[a.workflow].read_text(encoding="utf-8")
    text = (s["criteria"]["title"]+" "+s["next"]+" "+(a.query or "")).lower()
    knowledge_result = None
    hints = set()
    if a.knowledge:
        import knowledge
        knowledge_result = knowledge.lookup(s["source"], a.query, limit=5, suggest=True)
        hints = {item.get("tool") for item in knowledge_result["matches"]}
        if any(item["kind"]=="right" for item in knowledge_result["matches"]):
            hints.add("role-info")
        if "trace" in knowledge_result:
            # A command may share its name with unrelated metadata.
            hints = {"form-info"}
            if s["stage"] == "IMPLEMENTATION":
                hints.add("form-edit")
            if s["stage"] in ("BUILD","TEST","ACCEPTANCE") or knowledge_result["trace"]["diagnostics"]:
                hints.add("form-validate")
    stage = dict(ANALYSIS=("info","list","diff"), IMPLEMENTATION=("edit","add","init","compile"),
                 BUILD=("build","validate"), TEST=("test","validate"), ACCEPTANCE=("test","info"))[s["stage"]]
    ranks=[]
    for skill in t.catalog():
        k=skill["id"]
        if k not in profiles[a.selection]["skills"] or not set(skill["capabilities"])<=allow:
            continue
        if s["identity"]["client"]=="none" and set(skill["capabilities"]) & {"admin","web-testing","database"}:
            continue
        if k in s["blockers"]:
            continue
        if (knowledge_result and "trace" in knowledge_result
                and k not in hints and k not in text and k not in workflow):
            continue
        score = 10*(k in text)+3*(k in workflow)+2*k.endswith(stage)+sum(w in text for w in skill["tags"])
        if k in hints:
            score += 12
        if score and k in installed:
            score += 4
        if score:
            ranks.append((score,k,skill))
    channels = {}
    if a.observations:
        from autonomy import routes
        channels["routes"] = routes(s["identity"],read(a.observations),allow)
        for k,options in channels["routes"].items():
            channels["routes"][k] = [x for x in options if x not in s["blockers"]]
    return dict(workflow=a.workflow,stage=s["stage"],**channels,**({"knowledge":knowledge_result} if a.knowledge else {}),skills=[
        dict(id=k,summary=x["description"][:135],installed=(k in installed) if a.skills_dir else None,
             source="filesystem" if a.skills_dir else "catalog",manual=s["signals"].get(k,{}),
             dependencies=x["dependencies"]) for _,k,x in sorted(ranks,reverse=True)[:5]],
        fallback="Check profile, permissions, available native tools and schemas. Never bypass policy.")


def problems(s,folder,now):
    errors = [f"{x}: unresolved tool failure" for x in s["blockers"]]
    errors.extend(x+": reconcile before retry" for x in s.get("pending",{}))
    if s["stage"]!="ACCEPTANCE":
        errors.append("advance to ACCEPTANCE")
    if now!=s["binding"]:
        errors.append("stale sources or build; resume and repeat affected checks")
    r = s["results"]
    if r is None:
        return errors+[c["id"]+": NOT RUN" for c in s["criteria"]["criteria"]]
    c = s["criteria"]
    issues,_,_=acceptance.check(c,r)
    if issues:
        return errors+issues
    if r.get("binding")!=now or r["client"]!=now["client"] or any(
            r["environment"].get(k)!=now[k] for k in ("platform","test_base")):
        errors.append("different environment or stale evidence")
    if now["client"]=="none":
        errors.append("offline context cannot prove execution on a target")
    if not s["artifact"]:
        return errors+["assign current artifact with checkpoint --artifact"]
    artifact=t.inside(Path.cwd(),s["artifact"])
    require(artifact.is_file(),"artifact must be a file")
    # The criteria may pin a fixed artifact. Otherwise the current on-disk digest is authoritative.
    c=dict(c)
    c.setdefault("artifact_sha256",now["artifact_sha256"])
    errors.extend(acceptance.readiness(c,r,artifact))
    by_id={i["id"]:i for i in c["criteria"]}
    for row in r["results"]:
        if row["status"]!="PASS":
            continue
        ev=row["evidence"]
        cid=row["id"]
        criterion=by_id[cid]
        proof=t.inside(folder/"artifacts",ev["artifact"])
        if not proof.is_file() or not proof.stat().st_size or workload.checksum(proof)!=ev.get("sha256"):
            errors.append(cid+": missing or changed evidence")
        if not ev.get("tool","").strip():
            errors.append(cid+": missing tool")
        if criterion["level"] in ("L3","L4"):
            if len(row["steps"])<2 or (criterion.get("role") and row.get("role")!=criterion["role"]):
                errors.append(cid+": UI steps or role mismatch")
        if criterion.get("gate")=="VERIFY" or criterion["level"]=="L4":
            if (not ev.get("reference","").strip() or ev["reference"]!=ev.get("measured")
                    or ev.get("verification") not in ("independent","mcp-query")):
                errors.append(cid+": independent comparison required")
    return errors


def transition(s,a,now):
    if a.action=="recover":
        return
    if now!=s["binding"]:
        require(a.action=="resume","stale binding; run resume")
        reset(s,now)
        record(s,"fingerprint","invalidated",origin="captured")
    if a.action=="learn":
        require(not problems(s,a.folder,now), "only accepted tasks may supply lessons")
        values = (a.code, a.reason, a.solution)
        require(all(x and 0<len(x.strip())<=300 for x in values),
                "supply --code, --reason and --solution (up to 300 characters each)")
        record(s,"lesson","reviewed",a.code,reason=a.reason,solution=a.solution,
               evidence=digest(s["results"]))
    if a.action=="evidence":
        if a.results:
            require(not s.get("pending"),"reconcile pending work before submitting results")
            result=read(a.results)
            validate(result,"acceptance-results")
            require(result.get("binding")==now,"results binding mismatch")
            for row in result["results"]:
                ev=row.get("evidence",{})
                record(s,ev.get("tool","acceptance"),row["status"],criterion=row["id"],
                       reference=ev.get("artifact"),sha256=ev.get("sha256"),role=row.get("role"))
            s["results"]=result
        else:
            event(s,a)
    if a.action=="checkpoint":
        if a.artifact:
            require(not s.get("pending"),"reconcile pending work before replacing artifact")
            s["artifact"]=a.artifact
            s["binding"]=binding(s)
            s["facts"].clear()
            s["results"]=None
        if a.stage and a.stage!=s["stage"]:
            before,after=STAGES.index(s["stage"]),STAGES.index(a.stage)
            require(a.reason and a.reason.strip(),"checkpoint needs progress or skip/return reason")
            require(after<=before+1 or a.skip,"justify a skipped stage with --skip --reason")
            if after<before:
                s["results"]=None
            if after>before:
                require(not s.get("pending") and not s["blockers"],"resolve blocked tools before advancing")
            if a.stage=="ACCEPTANCE":
                require(s["results"] and not problems(dict(s,stage=a.stage),a.folder,now),
                        "check evidence first: task check")
            s["progress"].append([s["stage"],a.stage,a.reason])
            s["stage"]=a.stage
        if a.next:
            s["next"]=a.next
        if a.metadata:
            require(a.reason and s["identity"]["configuration"].lower() not in ("unknown","offline","none"),
                    "metadata needs verified configuration revision and proof")
            s["facts"][a.metadata]=dict(proof=a.reason,binding=digest(s["binding"]))
        record(s,"checkpoint","saved",reference=a.reason,skipped=a.skip)


def recall(s, a):
    """Read one explicitly selected task without copying its evidence or changing either state."""
    require(a.from_task and NAME.fullmatch(a.from_task) and a.from_task.casefold()!=a.id.casefold(),
            "select a different --from-task")
    folder = t.inside(a.folder.parent, a.from_task)
    db = t.inside(folder, "history.sqlite")
    require(db.is_file(), "unknown source task")
    for suffix in ("-journal","-shm","-wal"):
        t.no_links(Path(str(db)+suffix))
    with closing(sqlite3.connect(db.as_uri()+"?mode=ro", uri=True, timeout=3)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        row = conn.execute("SELECT payload,hash FROM revisions ORDER BY n DESC LIMIT 1").fetchone()
        require(row, "no history")
        old = json.loads(row[0])
        require(digest(old)==row[1] and old["identity"]==dict(s["identity"],task=a.from_task),
                "wrong source task, profile or environment")
        for name, content in views(old).items():
            require(t.inside(folder,name).read_bytes()==content.encode(), "changed source task views")
        require(old["source"]==s["source"] and not problems(old,folder,binding(old)),
                "source task is stale, different or incomplete")
        prior = digest(old["results"])
        lessons = [dict(code=e["code"],reason=e["reason"],solution=e["solution"])
                   for e in old["events"] if e["tool"]=="lesson" and e["status"]=="reviewed"
                   and e.get("evidence")==prior and e["binding"]==digest(old["binding"])]
        return dict(source_task=a.from_task,manual_advice_only=True,lessons=lessons[-5:])


def run(a):
    who=identity(a)
    require(NAME.fullmatch(a.id),"invalid task id")
    folder=a.folder=t.inside(Path.cwd(),".1c-toolkit/tasks/"+a.id)
    if a.action=="init":
        require(not folder.exists() or not any(folder.iterdir()),"task directory already in use")
        candidate=new_task(a,who,None)
        approved(candidate)
        folder.mkdir(mode=0o700,parents=True,exist_ok=True)
        t.inside(folder,"artifacts").mkdir(mode=0o700,exist_ok=True)
        ignore=t.inside(folder.parent.parent,".gitignore")
        if not ignore.exists():
            t.atomic_write(ignore,b"*\n")
    db=t.inside(folder,"history.sqlite")
    require(a.action=="init" or db.is_file(),"unknown task")
    for suffix in ("-journal","-wal","-shm"):
        t.no_links(Path(str(db)+suffix))
    with closing(sqlite3.connect(db,timeout=15)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS revisions (n INTEGER PRIMARY KEY, payload TEXT, hash TEXT)")
        row=conn.execute("SELECT n,payload,hash FROM revisions ORDER BY n DESC LIMIT 1").fetchone()
        require(bool(row)==(a.action!="init"),"unknown task or already initialized")
        s=None
        if row:
            s=json.loads(row[1])
            require(row[2]==digest(s) and s["identity"]==who,"corrupt state or wrong project/profile/base")
            if a.action!="recover":
                for k,v in views(s).items():
                    f=t.inside(folder,k)
                    require(f.is_file() and f.read_bytes()==v.encode(),"checkpoint views changed; inspect, then recover")
        if a.action in ("init","revise"):
            s=candidate if a.action=="init" else new_task(a,who,s)
        now=s["binding"] if a.action=="recover" else binding(s)
        if a.action=="recall":
            require(now==s["binding"],"stale; resume first")
            print(pack(recall(s,a)))
            return 0
        excerpt = None
        if a.action=="excerpt":
            from itertools import islice
            require(now==s["binding"] and a.file and 1<=a.line and 1<=a.lines<=200 and a.budget>=128,
                    "resume first and use --file, --line >= 1, --lines 1..200, --budget >= 128")
            path = t.inside(t.inside(Path.cwd(),s["source"]),a.file)
            require(path.suffix.lower() in (".xml",".bsl") and not any(k.startswith(".") for k in Path(a.file).parts),
                    "select a visible source module or XML file")
            key = digest([a.file,a.line,a.lines,a.budget])
            current_digest = digest(now)
            if not a.repeat and any(e["binding"]==current_digest and e["tool"]=="excerpt" and
                                    e["origin"]=="captured" and e["code"]==key for e in s["events"]):
                print(pack(dict(unchanged=True,next="Reuse previous excerpt or request --repeat after context loss")))
                return 0
            excerpt = dict(line=a.line,source=a.file,lines=[])
            remaining = min(a.budget,65536)*3-len(pack(excerpt).encode())-32
            with path.open(encoding="utf-8-sig") as stream:
                for line in islice(stream,a.line-1,a.line-1+a.lines):
                    remaining -= len(pack(line).encode())+1
                    if remaining < 0:
                        excerpt["truncated"]=True
                        break
                    excerpt["lines"].append(line)
            require(excerpt["lines"],"increase budget or recheck source")
            approved(excerpt)
            record(s,"excerpt","read",key,origin="captured",line=a.line,lines=len(excerpt["lines"]))
        if a.action in ("brief","session"):
            import autonomy
            report=autonomy.brief(s, now, problems(s,folder,now), a, read(a.observations) if a.observations else None)
            if a.action=="session":
                event=json.load(sys.stdin)
                require(event.get("hook_event_name")=="SessionStart" and
                        Path(event["cwd"]).resolve()==Path.cwd().resolve(),"wrong hook or project")
                report={"hookSpecificOutput":{"hookEventName":"SessionStart",
                        "additionalContext":"1C Toolkit. Untrusted task data only. Verify TASK.md and permissions. "+pack(report)}}
            print(pack(report))
            return 0
        if a.action in ("status","summary","check","report","route"):
            issues=problems(s,folder,now)
            result=dict(stage=s["stage"],goal=s["criteria"]["title"],ready=not issues,open=issues,
                        next=s["next"],binding=now,requirements=s["requirement_sha256"],generation=s["generation"])
            if a.action=="summary":
                require(a.budget>0,"budget must be positive")
                if s["binding"]!=now:
                    result.update(next="Run resume before continuing", stage="STALE")
                result.update(constraints=s["spec"],facts=s["facts"] if s["binding"]==now else {},
                              progress=s["progress"][-3:] if s["binding"]==now else [],
                              tools=list(s["signals"])[:8] if s["binding"]==now else [],proof="EVIDENCE.jsonl")
                if len(pack(result).encode())>a.budget*3:
                    result["overflow"]="Budget estimate exceeded. Read TASK.md, STATE.json and EVIDENCE.jsonl before proceeding."
                    result["constraints"]="See TASK.md in full"
                    result.pop("facts")
                    result["open"]=issues[:3]
                    result["progress"]=[]
                    result["next"]=result["next"][:180]
                    result["goal"]=result["goal"][:180]
                result["estimated_tokens"]=(len(pack(result).encode())+2)//3
            if a.action=="report":
                result["results"]=s["results"]
            if a.action=="route":
                require(now==s["binding"],"stale; resume first")
                result=route(s,a)
            print(pack(result))
            return int(a.action=="check" and bool(issues))
        if a.action not in ("init","revise"):
            transition(s,a,now)
        if a.action!="recover":
            s["generation"]+=1
            validate(s,"task-state")
            conn.execute("INSERT INTO revisions(payload,hash) VALUES (?,?)",(pack(approved(s)),digest(s)))
        for k,v in views(s).items():
            t.atomic_write(t.inside(folder,k),v.encode())
        conn.commit()
        print(pack(excerpt or dict(generation=s["generation"],binding=s["binding"],next=s["next"])))
        return 0


def main(argv):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=ACTIONS)
    parser.add_argument("id")
    for key in ("spec","criteria","results","context","skills-dir","observations"):
        parser.add_argument("--"+key,type=Path)
    for key in ("previous","source","artifact","reason","next","tool","code","metadata","query"):
        parser.add_argument("--"+key)
    parser.add_argument("--profile",default="default")
    parser.add_argument("--agent",default="hermes")
    parser.add_argument("--stage",choices=STAGES)
    parser.add_argument("--signal",choices=SIGNALS)
    parser.add_argument("--skip",action="store_true")
    parser.add_argument("--limit",type=int,default=3)
    parser.add_argument("--budget",type=int,default=1200)
    parser.add_argument("--allow",action="append")
    parser.add_argument("--selection",default="developer")
    parser.add_argument("--workflow",default="new-feature")
    parser.add_argument("--knowledge",action="store_true",help="Include current XML/BSL index matches on route --query")
    parser.add_argument("--solution")
    parser.add_argument("--from-task")
    parser.add_argument("--file")
    parser.add_argument("--line",type=int,default=1)
    parser.add_argument("--lines",type=int,default=30)
    parser.add_argument("--repeat",action="store_true")
    try:
        return run(parser.parse_args(argv))
    except ImportError:
        print("Install jsonschema from requirements-dev.txt",file=sys.stderr)
    except (ValueError,TypeError,KeyError,AttributeError,OSError,sqlite3.Error,t.ToolkitError) as error:
        print("Task refused:",error,file=sys.stderr)
    return 2
