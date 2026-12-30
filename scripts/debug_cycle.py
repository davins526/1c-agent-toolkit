"""Trace a managed command, stage an exact agent fix, recheck and optionally rebuild a test EPF."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile

import knowledge
import toolkit as t
from task_context import read, require, fingerprint
from workload import checksum


def stage(source, candidate, patch):
    base = knowledge.workspace(source)
    out = t.inside(Path.cwd(), candidate)
    require(not out.exists() and not out.is_relative_to(base), "use a new sibling directory")
    edits = patch["edits"]
    require(isinstance(edits,list) and 1 <= len(edits) <= 20, "expected 1..20 exact edits")
    require(patch["source_sha256"]==fingerprint(source), "source changed; diagnose again")
    files = {}
    for edit in edits:
        path = t.inside(base, edit["file"])
        require(path.suffix.lower()==".bsl" and not any(p.startswith(".") for p in path.relative_to(base).parts),
                "only visible BSL modules can be patched")
        if path not in files:
            files[path]=path.read_bytes()
        old, new = edit["old"].encode(), edit["new"].encode()
        require(old.strip() and old!=new and files[path].count(old)==1, "anchor missing or ambiguous")
        files[path]=files[path].replace(old,new,1)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        root = Path(tmp)/"src"
        for path in base.rglob("*"):
            t.no_links(path)
            require(not path.name.startswith("."), "use a clean dedicated export")
            if not path.is_file():
                continue
            rel = path.relative_to(base)
            dst = t.inside(root,rel.as_posix())
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(path,dst)
        require(fingerprint(root.relative_to(Path.cwd()).as_posix())==patch["source_sha256"],"snapshot changed")
        for path,data in files.items():
            (root/path.relative_to(base)).write_bytes(data)
        require(not out.exists(), "candidate already exists")
        root.rename(out)


def build(a, revision):
    # Only trusted, installed epf-build, never commands from a patch or the project.
    require(a.allow_build and a.test_base and a.v8 and a.entry and a.home and a.agent,
            "supply --allow-build --test-base --v8 --entry --home --agent")
    require(a.home.is_absolute() and a.v8.is_absolute() and a.v8.name.lower() in ("1cv8.exe","ibcmd.exe","1cv8","ibcmd"),
            "use absolute installed paths")
    agent = t.get_agent(a)
    state = t.read_state(a.home,agent)
    script = agent["skills_dir"]+"/epf-build/scripts/epf-build.py"
    require(script in state["files"] and state["files"][script].get("sha256") and
            script.replace("epf-build.py","_toolkit_policy.py") in state["files"],
            "install epf-build with --allow build")
    for name,record in state["files"].items():
        if name.startswith(agent["skills_dir"]+"/epf-build/"):
            require(checksum(t.inside(a.home,name))==record["sha256"],"changed installed skill")
    base = t.inside(Path.cwd(),a.test_base)
    require(t.inside(base,"1Cv8.1CD").is_file(),"expected local file infobase")
    cfg = read(Path(".v8-project.json"))
    require(not any(k.lower().endswith("args") for k in cfg),"use a dedicated lab without extra arguments")
    # Windows runner TEMP may contain an 8.3 alias. Compare the two canonical
    # directories symmetrically, after rejecting redirections on either path.
    canonical = base.resolve(strict=True)
    entries = [d for d in cfg["databases"] if d.get("path") and
               t.no_links(Path(d["path"])).resolve()==canonical]
    require(len(entries)==1 and entries[0].get("environment")=="test" and
            entries[0].get("confirmed_test_copy") is True,"dedicated test base required")
    xml = t.inside(knowledge.workspace(a.candidate),a.entry)
    require(xml.is_file() and xml.suffix.lower()==".xml","invalid XML entry")
    output = t.inside(Path.cwd(),a.candidate+".epf")
    require(not output.exists() and revision==fingerprint(a.candidate),"existing output or changed snapshot")
    args = [sys.executable,"-I",str(t.inside(a.home,script)),"-V8Path",str(t.no_links(a.v8)),
            "-Checks","modules,handlers",
            "-InfoBasePath",str(base),"-SourceFile",str(xml),"-OutputFile",str(output)]
    # Upstream creates its own transient check database, even for a supplied test base.
    # Confine it and any logs to the private project workspace.
    temp_root = t.inside(Path.cwd(),".1c-toolkit/build")
    temp_root.mkdir(parents=True,exist_ok=True,mode=0o700)
    work = tempfile.mkdtemp(dir=temp_root)
    env = dict(os.environ, TMPDIR=work,TEMP=work,TMP=work)
    try:
        run = subprocess.run(args,timeout=a.timeout,stdin=subprocess.DEVNULL,stdout=sys.stderr,env=env)
    except subprocess.TimeoutExpired:
        return {"status":"UNKNOWN","next":"Check child process and artifact before retry. Do not replay."}
    shutil.rmtree(work,ignore_errors=True)
    if run.returncode or not output.is_file() or not output.stat().st_size or revision!=fingerprint(a.candidate):
        return {"status":"FAILED","exit":run.returncode}
    return {"status":"BUILT","sha256":checksum(output),"artifact":output.name}


def run(a):
    def inspect(src):
        knowledge.lookup(src, create=True)
        return knowledge.lookup(src,a.command,trace=True,form=a.form,limit=25,depth=6)
    before = inspect(a.source)
    result = dict(source_sha256=fingerprint(a.source),before=before,ui="NOT RUN",ready=False)
    if not a.patch:
        return result
    require(a.candidate and before["matches"] and not before["truncated"],"choose candidate and unambiguous command")
    patch = read(a.patch)
    require(patch["command"]==a.command and patch["source_sha256"]==result["source_sha256"],"wrong command or revision")
    stage(a.source,a.candidate,patch)
    after = inspect(a.candidate)
    result.update(after=after,candidate_sha256=fingerprint(a.candidate))
    if after["diagnostics"] or not after["matches"] or after["truncated"]:
        result.update(status="RECHECK FAILED")
    elif a.allow_build:
        result.update(build(a,result["candidate_sha256"]))
    else:
        result.update(status="STATIC ONLY")
    return result


def main(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("command")
    for key in ("form","candidate","entry","test-base","agent"):
        p.add_argument("--"+key)
    for key in ("home","patch","v8"):
        p.add_argument("--"+key,type=Path)
    p.add_argument("--allow-build",action="store_true")
    p.add_argument("--timeout",type=int,default=120)
    a = p.parse_args(argv)
    try:
        require(1<=a.timeout<=600 and (not a.allow_build or a.patch),"invalid timeout or missing patch")
        result = run(a)
        print(json.dumps(result,ensure_ascii=False))
        return int(result.get("status") in ("UNKNOWN","FAILED","RECHECK FAILED") or
                   (not a.patch and bool(result["before"]["diagnostics"])))
    except (KeyError,ValueError,TypeError,AttributeError,OSError,ImportError,sqlite3.Error,t.ToolkitError) as e:
        print("Debug refused:",e,file=sys.stderr)
        return 2
