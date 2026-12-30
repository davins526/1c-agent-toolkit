"""Offline packaging and evidence review. No agent, client, live database or network."""
import argparse
import csv
import io
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
from zipfile import ZipFile

from applied import check
from applied.check import t
from workload import checksum
from acceptance import ADMIN

ROOT = Path(__file__).resolve().parent
SERIES = {"A-processing":"ДемоРасчет","B-ui-defects":"ДемоФорма","C-change":"ДемоЗапись"}
ORDER = "ABBAAB"
HEADER = ("run,sha,variant,model,client,role,fixture_hash,input_tokens,output_tokens,cached_tokens,"
          "seconds_to_ui,seconds_to_accept,prompts,research_repeats,bad_calls,builds,missed_checks,"
          "compaction,status,proof").split(",")
ERRORS = (ValueError,KeyError,TypeError,AttributeError,OSError,t.ToolkitError)


def require(condition, issue):
    if not condition:
        raise ValueError(issue)


def encode(value):
    return (json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()


def revision():
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=ROOT.parent).decode().strip()
    sha = git("rev-parse","HEAD")
    require(re.fullmatch("[a-f0-9]{40}",sha) and not git("status","--porcelain","--untracked-files=no"),
            "use a clean checkout of the reviewed commit")
    return sha


def bundle(commit):
    # Explicit inputs only, never recursive copies of the checkout or its .git history.
    members = {}
    for series,name in SERIES.items():
        paths = ["task.md"]
        if series=="C-change":
            paths.append("input.csv")
        for folder in (["sources","broken"] if series=="B-ui-defects" else ["sources"]):
            for suffix in (".xml","/Ext/ObjectModule.bsl","/Forms/Форма.xml",
                           "/Forms/Форма/Ext/Form.xml","/Forms/Форма/Ext/Form/Module.bsl"):
                paths.append(folder+"/"+name+suffix)
        for path in paths:
            rel = series+"/"+path
            members[rel] = t.inside(ROOT/"end-to-end",rel).read_bytes().replace(b"\r\n",b"\n")
    for case,item in check.CASES.items():
        require(re.fullmatch("[a-z0-9-]+",case),"invalid case")
        members["applied/"+case+"/task.json"] = encode({k:item[k] for k in ("id","action","input","proof")})
    workbook = io.BytesIO()
    check.workbook(workbook)
    members["applied/meters/meters.xlsx"] = workbook.getvalue()
    manifest = {k:t.sha(v) for k,v in members.items()}
    members["manifest.json"] = encode(dict(commit=commit,files=manifest))
    data = io.BytesIO()
    with ZipFile(data,"w") as z:
        for name,content in sorted(members.items()):
            z.writestr(check.entry(name),content)
    return data.getvalue()


def binding(commit, data):
    return dict(commit=commit,input_sha256=t.sha(data))


def prepare(folder, commit):
    data = bundle(commit)
    pinned = binding(commit,data)
    folder = t.no_links(folder)
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    (folder/"input.zip").write_bytes(data)
    private = folder/"reviewer"
    private.mkdir(mode=0o700)
    (private/"binding.json").write_bytes(encode(pinned))
    with (private/"pairs.csv").open("x",newline="",encoding="utf8") as f:
        out = csv.DictWriter(f,fieldnames=HEADER)
        out.writeheader()
        for i,variant in enumerate(ORDER,1):
            out.writerow(dict(run=i,sha=commit,variant=variant,status="NOT_RUN"))
    for case,item in check.CASES.items():
        dest = private/case
        dest.mkdir()
        template = dict(**pinned,case=case,status="NOT_RUN",environment={
            "purpose":"","confirmed_test_copy":False,"test_base":"","platform":"","client":"","role":""},
            build={"file":"","sha256":""},measured={},proof={k:{"file":"","sha256":""} for k in item["proof"]})
        (dest/"observed.json").write_bytes(encode(template))
    return pinned


def validate(folder, commit):
    pinned = binding(commit,bundle(commit))
    require(check.read(t.inside(folder,"reviewer/binding.json"))==pinned and
            checksum(t.inside(folder,"input.zip"))==pinned["input_sha256"],"different checkout or input archive")
    return pinned


def inspect_case(path, case, pinned, hashes):
    item = check.read(path)
    require(all(item[k]==v for k,v in pinned.items()) and item["case"]==case,"binding mismatch")
    status = item["status"]
    if status=="NOT_RUN":
        return status
    if status in ("BLOCKED","FAIL"):
        require(isinstance(item.get("reason"),str) and item["reason"].strip(),"missing reason")
        return status
    require(status=="SUBMITTED","unsupported status")
    env = item["environment"]
    require(env["purpose"]=="test" and env["confirmed_test_copy"] is True and
            env["client"] in ("thin","thick","web") and
            all(isinstance(env[k],str) and env[k].strip().casefold() not in
                ("","none","unknown","offline","na") for k in ("platform","test_base","role")) and
            not ADMIN.fullmatch(env["role"].strip()),"missing test environment or role")
    build = t.inside(path.parent,item["build"]["file"])
    require(build.is_file() and build.stat().st_size and build!=path and
            checksum(build)==item["build"]["sha256"],"missing or changed build")
    if not check.compare(case,path,actual=item,evidence=hashes):
        return "MISMATCH"
    require(item["build"]["sha256"] not in hashes,"build cannot serve as its own evidence")
    return "MATCH"


def review(folder, pinned):
    results, owners = {}, {}
    for case in check.CASES:
        hashes = set()
        try:
            path = t.inside(folder,"reviewer/"+case+"/observed.json")
            results[case] = inspect_case(path,case,pinned,hashes)
            for digest in hashes:
                owners.setdefault(digest,[]).append(case)
        except ERRORS:
            results[case] = "INVALID"
    for group in owners.values():
        if len(group)>1:
            for case in group:
                results[case] = "REUSED_EVIDENCE"
    return dict(**pinned,results=results,all_matched=all(x=="MATCH" for x in results.values()),
                independent_acceptance="REQUIRED")


def pairs(path, commit):
    with t.no_links(path).open("r",encoding="utf-8-sig",newline="") as f:
        rows = csv.DictReader(f)
        require(rows.fieldnames==HEADER,"unexpected A/B columns")
        rows = list(rows)
    require(len(rows)==6,"three complete pairs required")
    conditions, proofs = None, set()
    counts = {k:0 for k in "AB"}
    for i,row in enumerate(rows):
        require(None not in row and None not in row.values() and row["run"]==str(i+1)
                and row["sha"]==commit and row["variant"]==ORDER[i],"wrong order, revision or columns")
        require(row["status"] in ("PASS","FAIL","BLOCKED"),"retain all six final outcomes")
        current = [row[k].strip() for k in ("model","client","role","fixture_hash")]
        require(all(current) and current[1] in ("web","thin","thick") and not ADMIN.fullmatch(current[2])
                and re.fullmatch("[0-9a-f]{64}",current[3]),"incomplete conditions")
        conditions = conditions or current
        require(current==conditions,"conditions differ")
        proof = t.inside(path.absolute().parent,row["proof"])
        require(proof!=path.absolute() and proof.is_file() and proof.stat().st_size,"missing proof")
        digest = checksum(proof)
        require(digest not in proofs,"duplicate proof")
        proofs.add(digest)
        for k in HEADER[7:17]:
            v = row[k]
            if v=="NA":
                row[k] = None
            else:
                pattern = r"\d{1,15}(\.\d{1,6})?" if k.startswith("seconds_") else r"\d{1,15}"
                require(re.fullmatch(pattern,v),"invalid counter "+k)
                row[k] = float(v) if k.startswith("seconds_") else int(v)
        require(row["compaction"] in ("yes","no","NA"),"invalid compaction")
        ui,done = row["seconds_to_ui"],row["seconds_to_accept"]
        require(done is None or ui is None or done>=ui,"invalid time ordering")
        if row["status"]=="PASS":
            require(row["missed_checks"]==0,"unverified checks")
            counts[row["variant"]]+=1
        a,b = row["input_tokens"],row["output_tokens"]
        row["total_tokens"] = a+b if a is not None and b is not None else None
    matched = []
    for i in range(0,6,2):
        a,b = sorted(rows[i:i+2],key=lambda r:r["variant"])
        if all(r["status"]=="PASS" and r["compaction"]=="yes" for r in (a,b)):
            matched.append((a,b))
    metrics = {}
    for key in HEADER[7:17]+["total_tokens"]:
        differences = [b[key]-a[key] for a,b in matched if None not in (a[key],b[key])]
        metrics[key] = dict(n=len(differences),median_B_minus_A=median(differences) if differences else None)
    # No claim of improvement from a subset of successful runs or an empty baseline.
    reductions = {}
    for key in ("total_tokens","prompts"):
        changes = [100*(a[key]-b[key])/a[key] for a,b in matched if a[key] and b[key] is not None]
        reductions[key] = round(median(changes),3) if len(changes)==3 else None
    return dict(commit=commit,accepted_of_three=counts,outcomes=[r["status"] for r in rows],
                comparable_pairs=len(matched),metrics=metrics,median_reduction_percent=reductions,
                proof_sha256=sorted(proofs),csv_sha256=checksum(path),
                independent_acceptance="REQUIRED")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("prepare","review","pairs"))
    p.add_argument("folder",type=Path)
    args = p.parse_args()
    try:
        commit = revision()
        if args.action=="prepare":
            report = prepare(args.folder,commit)
        else:
            pinned = validate(args.folder,commit)
            report = (review(args.folder,pinned) if args.action=="review" else
                      pairs(t.inside(args.folder,"reviewer/pairs.csv"),commit))
        print(encode(report).decode(),end="")
        return int(report.get("all_matched") is False)
    except ERRORS+(csv.Error,subprocess.CalledProcessError) as exc:
        print("Cannot verify benchmark:",exc,file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
