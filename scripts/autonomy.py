"""Read-only guidance. Matching observations never grants access."""
from collections import Counter
import json

import onec_runtime
import project_checks
import toolkit as t
import workload


def routes(identity, doc, allow):
    plan = {"metadata":["knowledge"], "static":["knowledge"], "build":[], "query":[], "run":[], "ui":[]}
    if not doc:
        return plan
    if doc.get("bsl_ls") is True:
        plan["static"].insert(0,"bsl-ls")
    target = doc["target"]
    if (identity["client"] == "none" or target.get("confirmed_test_copy") is not True
            or any(target.get(k)!=identity[v] for k,v in (
                ("base","test_base"),("identity","identity"),("configuration","configuration"),
                ("platform","platform"),("client","client")))):
        raise ValueError("observations do not match confirmed task context")
    issues = project_checks.channel_issues(doc)
    if issues:
        raise ValueError(", ".join(issues))
    required = doc["required"]
    if "mcp" in required and "database" in allow:
        channel = doc["mcp"]
        if channel.get("gateway") is True:
            tools = channel.get("tools", [])
            if not isinstance(tools,list):
                raise ValueError("expected tools/list names")
            allowed = onec_runtime.allowed_tools(dict(channel, environment="test",confirmed_test_copy=True))
            for op,name in [("metadata","get_metadata"),("query","execute_query"),("run","execute_code")]:
                if name in tools and name in allowed:
                    if op=="run" and target.get("access")!="write":
                        continue
                    plan[op].insert(0,"mcp."+name)
    if "com" in required and "database" in allow and doc["com"].get("read_only") is True:
        plan["metadata"].append("com")
        if doc["com"].get("allow_query") is True:
            plan["query"].append("com")
    if "designer" in required and "build" in allow:
        plan["build"].append("designer")
    if "ui" in required:
        tool = doc["ui"]["tool"]
        if ((identity["client"] in ("thin","thick") and tool=="computer_use") or
                (identity["client"]=="web" and "web-testing" in allow and tool=="web-test")):
            plan["ui"].append(tool)
    return plan


def brief(s, now, issues, args, doc):
    if args.budget < 128:
        raise ValueError("brief requires at least 128 estimated tokens")
    policy = workload.policy()
    stale = now != s["binding"]
    events = s["events"]
    pending = s.get("pending",{})
    statuses = {} if stale else {r["id"]:r["status"] for r in (s["results"] or {}).get("results",[])}
    checks = [[c["id"],c["level"],statuses.get(c["id"],"NOT RUN")] for c in s["criteria"]["criteria"]]
    routes_by_op = routes(s["identity"],doc,t.allowed_capabilities(args))
    signals = {} if stale else s["signals"]
    known = {k for options in routes_by_op.values() for k in options}
    known.update(k for k,v in signals.items() if "discovered" in v)
    used = {k for k,v in signals.items() if set(v)&{"called","succeeded","failed","started"}}
    digest = t.sha(json.dumps(now,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode())
    copies = Counter((e["tool"],e["status"],e.get("code",""),e.get("reference") or "")
                     for e in events if e["status"] in ("read","called") and e["binding"]==digest)
    next_action = s["next"]
    if stale:
        next_action = "resume and recheck changed inputs"
    elif s["retry"]:
        next_action = "diagnose before retry: "+", ".join(s["retry"])
    if stale:
        routes_by_op = {}
    if pending:
        next_action = "reconcile before replay: "+", ".join(pending)
        routes_by_op = {}
    for operation, tools in routes_by_op.items():
        routes_by_op[operation] = [v for v in tools if v not in s["blockers"]]
    report = dict(task=s["identity"]["task"],stage="STALE" if stale else s["stage"],
                  goal=s["criteria"]["title"],next=next_action,pending=pending,ready=not issues,
                  last=events[-1],checks=checks,issues=issues,unused=sorted(known-used),
                  routes=routes_by_op,repeat_errors=s["retry"],resources=policy,
                  duplicate_reads_or_calls=[[*k[:3],v] for k,v in copies.items() if v>1][:policy["hints"]],
                  skipped_stages=[e.get("reference") for e in events if e.get("skipped")],
                  spec="TASK.md",details="task report")
    def size():
        return (len(json.dumps(report,ensure_ascii=False,sort_keys=True).encode())+2)//3
    for key in ("last","duplicate_reads_or_calls","skipped_stages","unused","routes","issues","goal",
                "checks","resources","repeat_errors","pending","next"):
        if size()+12 <= args.budget:
            break
        report["overflow"]="Read TASK.md and task report before continuing"
        del report[key]
    if size()+12 > args.budget:
        raise ValueError("increase budget")
    report["estimated_tokens"]=size()+12
    return report
