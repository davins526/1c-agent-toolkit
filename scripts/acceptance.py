#!/usr/bin/env python3
"""Check machine-readable acceptance criteria/results for a 1C change.

Stdlib only; no 1C or browser execution. Levels L1-L4 and the evidence rules are
described in docs/acceptance.md. Stage 3 consumes the same files.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import json
import hashlib
import re
import sys
from pathlib import Path

LEVELS = ("L1", "L2", "L3", "L4")
STATUSES = ("PASS", "FAIL", "BLOCKED", "NOT_RUN", "NOT_APPLICABLE")
CLIENTS = ("web", "thin", "thick", "server", "none")
EVIDENCE_KINDS = ("ui", "data", "command", "static", "build")
EVIDENCE_BY_LEVEL = {
    "L1": {"static", "command"},
    "L2": {"data", "command", "static"},
    "L3": {"ui"},
    "L4": {"ui"},
}
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
REVISION = re.compile(r"^[0-9a-f]{7,40}$")
ADMIN = re.compile(r"^(администратор|administrator|admin|полные права)$", re.I)


class AcceptanceError(Exception):
    pass


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AcceptanceError(f"{path}: cannot read JSON ({exc})") from exc


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _check_header(doc, kind, errors):
    if not isinstance(doc, dict):
        errors.append(f"{kind}: top level must be an object")
        return False
    if doc.get("schema_version") != "1.0.0":
        errors.append(f"{kind}: schema_version must be 1.0.0")
    for key in ("requirement_id", "revision"):
        if not _text(doc.get(key)):
            errors.append(f"{kind}: {key} must be a nonempty string")
    if _text(doc.get("revision")) and not REVISION.fullmatch(doc["revision"]):
        errors.append(f"{kind}: revision must be 7-40 lowercase hex characters")
    return True


def check(criteria_doc, results_doc):
    errors, warnings = [], []
    if not _check_header(criteria_doc, "criteria", errors) or not _check_header(results_doc, "results", errors):
        return errors, warnings, {}
    if not _text(criteria_doc.get("title")):
        errors.append("criteria: title must be a nonempty string")
    if not isinstance(criteria_doc.get("ui_impact"), bool):
        errors.append("criteria: ui_impact must be a boolean")
    if criteria_doc.get("requirement_id") != results_doc.get("requirement_id"):
        errors.append("requirement_id differs between criteria and results")
    if criteria_doc.get("revision") != results_doc.get("revision"):
        errors.append("revision differs: results must belong to the tested criteria revision")

    criteria = criteria_doc.get("criteria")
    if not isinstance(criteria, list) or not criteria:
        errors.append("criteria: criteria must be a nonempty list")
        criteria = []
    by_id = {}
    for index, item in enumerate(criteria):
        where = f"criteria[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{where}: must be an object")
            continue
        cid = item.get("id")
        if not isinstance(cid, str) or not ID.fullmatch(cid):
            errors.append(f"{where}: invalid id")
            continue
        where = f"criterion {cid}"
        if cid in by_id:
            errors.append(f"{where}: duplicate id")
        by_id[cid] = item
        if item.get("level") not in LEVELS:
            errors.append(f"{where}: level must be one of {', '.join(LEVELS)}")
        for key in ("statement", "expected"):
            if not _text(item.get(key)):
                errors.append(f"{where}: {key} must be a nonempty string")
        if "client" in item and item["client"] not in CLIENTS:
            errors.append(f"{where}: invalid client")
        if item.get("level") == "L4":
            if not _text(item.get("role")):
                errors.append(f"{where}: L4 criterion requires role")
            if item.get("role_kind") not in ("target", "restricted", "admin"):
                errors.append(f"{where}: L4 criterion requires role_kind target|restricted|admin")
    if criteria_doc.get("ui_impact") is True and not any(c.get("level") in ("L3", "L4") for c in by_id.values()):
        errors.append("criteria: ui_impact is true but no L3/L4 criterion is declared")

    environment = results_doc.get("environment")
    if not isinstance(environment, dict) or not _text(environment.get("description")) or not _text(environment.get("platform")):
        errors.append("results: environment.description and environment.platform are required")
    client = results_doc.get("client")
    if client not in CLIENTS:
        errors.append(f"results: client must be one of {', '.join(CLIENTS)}")

    results = results_doc.get("results")
    if not isinstance(results, list) or not results:
        errors.append("results: results must be a nonempty list")
        results = []
    seen = set()
    counts = {status: 0 for status in STATUSES}
    for index, item in enumerate(results):
        where = f"results[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{where}: must be an object")
            continue
        rid = item.get("id")
        if not isinstance(rid, str) or not ID.fullmatch(rid):
            errors.append(f"{where}: invalid id")
            continue
        where = f"result {rid}"
        if rid in seen:
            errors.append(f"{where}: duplicate id")
        seen.add(rid)
        criterion = by_id.get(rid)
        if criterion is None:
            errors.append(f"{where}: no matching criterion")
            continue
        status = item.get("status")
        if status not in STATUSES:
            errors.append(f"{where}: status must be one of {', '.join(STATUSES)}")
            continue
        counts[status] += 1
        if not isinstance(item.get("steps"), list) or not all(_text(s) for s in item["steps"]):
            errors.append(f"{where}: steps must be a list of nonempty strings")
        if not _text(item.get("expected")):
            errors.append(f"{where}: expected must be a nonempty string")
        level = criterion.get("level")
        if status == "PASS":
            if not _text(item.get("actual")):
                errors.append(f"{where}: PASS requires a nonempty actual result")
            evidence = item.get("evidence")
            if not isinstance(evidence, dict):
                errors.append(f"{where}: PASS requires evidence")
            else:
                kind = evidence.get("kind")
                if kind not in EVIDENCE_KINDS:
                    errors.append(f"{where}: invalid evidence.kind")
                elif level in EVIDENCE_BY_LEVEL and kind not in EVIDENCE_BY_LEVEL[level]:
                    errors.append(f"{where}: {level} PASS cannot be backed by evidence.kind={kind!r}; expected {sorted(EVIDENCE_BY_LEVEL[level])}")
                for key in ("artifact", "observed"):
                    if not _text(evidence.get(key)):
                        errors.append(f"{where}: evidence.{key} must be a nonempty string")
        elif status == "FAIL":
            if not _text(item.get("actual")):
                errors.append(f"{where}: FAIL requires the actual (wrong) result")
        elif status == "BLOCKED":
            if not _text(item.get("blocked_reason")):
                errors.append(f"{where}: BLOCKED requires blocked_reason")
        elif status == "NOT_APPLICABLE":
            if not _text(item.get("not_applicable_reason")):
                errors.append(f"{where}: NOT_APPLICABLE requires not_applicable_reason")
        if level == "L4" or (level == "L3" and status == "PASS" and
                             (_text(criterion.get("role")) or criterion.get("role_kind") in ("target","restricted"))):
            role = item.get("role")
            if not _text(role):
                errors.append(f"{where}: {level} result requires the role it was executed under")
            elif criterion.get("role_kind") in ("target", "restricted") and ADMIN.fullmatch(role.strip()):
                errors.append(f"{where}: administrator cannot substitute the target/restricted test role")
            elif _text(criterion.get("role")) and role.strip().casefold() != criterion["role"].strip().casefold():
                errors.append(f"{where}: role {role!r} differs from criterion role {criterion['role']!r}")
    for cid in by_id:
        if cid not in seen:
            errors.append(f"criterion {cid}: no result recorded")

    if criteria_doc.get("ui_impact") is True:
        ui = [by_id[i] for i in by_id if by_id[i].get("level") in ("L3", "L4")]
        by_result = {r["id"]: r for r in results if isinstance(r, dict) and _text(r.get("id"))}
        ui_statuses = [by_result[c.get("id")].get("status") for c in ui if c.get("id") in by_result]
        if ui and ui_statuses and all(status == "NOT_APPLICABLE" for status in ui_statuses):
            errors.append("criteria: ui_impact is true but every L3/L4 criterion is NOT_APPLICABLE; "
                          "justify the UI impact instead of dismissing all UI checks")
        done = [i for i in ui if by_result.get(i.get("id"), {}).get("status") == "PASS"]
        if ui and not done:
            warnings.append("ui_impact is true but no L3/L4 criterion passed: UI behaviour is unverified")
    summary = {
        "requirement_id": results_doc.get("requirement_id"),
        "revision": results_doc.get("revision"),
        "criteria": len(by_id),
        "results": len(seen),
        "statuses": counts,
        "warnings": warnings,
    }
    return errors, warnings, summary


def table(criteria_doc, results_doc):
    criteria = {c.get("id"): c for c in criteria_doc.get("criteria", []) if isinstance(c, dict)}
    lines = [
        "| ID | Уровень | Статус | Роль | Клиент | Ожидаемый результат | Фактический результат | Доказательство |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for item in results_doc.get("results", []):
        if not isinstance(item, dict):
            continue
        criterion = criteria.get(item.get("id"), {})
        evidence = item.get("evidence") if isinstance(item.get("evidence"), dict) else {}
        proof = evidence.get("artifact", "") or item.get("blocked_reason", "") or item.get("not_applicable_reason", "")
        cells = [
            item.get("id", ""), criterion.get("level", ""), item.get("status", ""),
            item.get("role", "") or criterion.get("role", ""), results_doc.get("client", ""),
            item.get("expected", ""), item.get("actual", ""), proof,
        ]
        lines.append("| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in cells) + " |")
    return "\n".join(lines)


def numerical_conflict(*fields):
    """Compare only unambiguous scalar numbers. Narrative claims need independent review."""
    values = set()
    for field in fields:
        if isinstance(field, str) and re.fullmatch(r"[+-]?[0-9]+(?:[.,][0-9]+)?", field.strip()):
            values.add(Decimal(field.strip().replace(",", ".")))
    return len(values) > 1


def readiness(criteria, results, artifact):
    """Additional constraints after structural validation, never proof of execution."""
    errors = []
    with artifact.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if criteria.get("artifact_sha256") != digest:
        errors.append("artifact SHA-256 differs from criteria")
    ui = criteria["ui_impact"]
    target = criteria.get("target")
    if not isinstance(target, dict) or not all(
        _text(target.get(k)) and target[k] == results["environment"].get(k)
        for k in ("test_base", "platform")
    ):
        errors.append("expected test_base and platform must match results")
    if ui and results["client"] not in ("thin", "thick", "web"):
        errors.append("UI requires a real client")
    by_id = {r["id"]: r for r in results["results"]}
    gates, levels = set(), set()
    for criterion in criteria["criteria"]:
        cid = criterion["id"]
        result = by_id[cid]
        gate = criterion.get("gate")
        level = criterion["level"]
        if gate is not None and gate not in ("COMPILE", "RUN", "VERIFY"):
            errors.append(f"{cid}: invalid gate")
            continue
        if result["status"] == "NOT_APPLICABLE" and criterion.get("optional") is True:
            if gate == "COMPILE" and criteria.get("requires_compile") is False:
                gates.add(gate)
            continue
        if result["status"] != "PASS":
            errors.append(f"{cid}: {result['status']} prevents READY")
            continue
        ev = result["evidence"]
        if gate=="VERIFY" and ev["kind"] in ("build","static"):
            errors.append(cid+": actual business verification required")
        if numerical_conflict(criterion["expected"], result["actual"], ev["observed"],
                              ev.get("reference"), ev.get("measured")):
            errors.append(cid+": numeric result contradicts expected or observed evidence")
        if criterion.get("writes") or criterion.get("compare"):
            if (not _text(ev.get("reference")) or ev.get("reference")!=ev.get("measured")
                    or ev.get("verification") not in ("independent","mcp-query")):
                errors.append(cid+": missing independent comparison")
            if criterion.get("writes") and ev.get("verification")!="mcp-query":
                errors.append(cid+": missing MCP readback")
        if level in ("L3","L4") and (not _text(result.get("role")) or
                ev["observed"].strip().casefold() in ("click","clicked","ok","pass","exit 0")):
            errors.append(cid+": UI role and observed result required")
        if result["evidence"].get("artifact_sha256") != digest:
            errors.append(f"{cid}: stale or missing artifact SHA-256")
        if not result["steps"] or result["expected"] != criterion["expected"]:
            errors.append(f"{cid}: missing steps or expected result mismatch")
        if level in ("L3", "L4"):
            if criterion.get("client") != results["client"]:
                errors.append(f"{cid}: UI client mismatch")
            levels.add(level)
        if gate == "COMPILE" and (level != "L1" or result["evidence"]["kind"] != "command"):
            errors.append(f"{cid}: require platform compilation command evidence")
        if gate == "RUN" and (level not in (("L3", "L4") if ui else ("L2",))
                              or result["evidence"]["kind"] == "static"):
            errors.append(f"{cid}: insufficient execution evidence")
        gates.add(gate)
    for gate in ("COMPILE", "RUN", "VERIFY"):
        if gate not in gates:
            errors.append(f"missing {gate}")
    if ui and not any(c["level"] == "L4" and c.get("role_kind") == "target"
                      and by_id[c["id"]]["status"] == "PASS" for c in criteria["criteria"]):
        errors.append("UI requires a PASS under the target role")
    if ui and not {"L3", "L4"} <= levels:
        errors.append("UI requires L3 and L4")
    return errors


def form_errors(form, module, only_command=None):
    """Narrow L1 managed-form smoke. Platform compilation remains mandatory."""
    import xml.etree.ElementTree as ET
    tree = ET.parse(form)
    source = Path(module).read_text(encoding="utf-8-sig")
    commands = {c.get("name"):c.findtext("{*}Action") for c in tree.findall(".//{*}Commands/{*}Command")}
    issues = []
    bound = False
    for node in tree.findall(".//{*}CommandName"):
        name = (node.text or "").strip()
        if not name.startswith("Form.Command."):
            continue
        if only_command is not None and name != "Form.Command." + only_command:
            continue
        bound = True
        action = commands.get(name.split(".")[-1])
        if not action:
            issues.append(name+": missing binding")
            continue
        proc = re.search(r"(?ims)^\s*(?:&(\w+)\s+)?(?:Процедура|Procedure)\s+"+re.escape(action)+
                         r"\s*\([^)]*\)\s*(?:Экспорт|Export)?(.*?)^\s*(?:КонецПроцедуры|EndProcedure)\b",source)
        if not proc:
            issues.append(action+": missing handler")
        elif not re.sub(r"(?m)//.*$","",proc[2]).strip():
            issues.append(action+": empty handler")
        elif proc[1] and proc[1].lower().startswith(("насервере","atserver")):
            issues.append(action+": server-only command handler")
    if only_command is not None and not bound:
        issues.append(only_command+": no explicit UI binding")
    return issues


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "table", "ready","form"])
    parser.add_argument("criteria", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument("--json", action="store_true", help="Print the summary as JSON")
    parser.add_argument("--artifact", type=Path)
    args = parser.parse_args(argv)
    if args.command == "ready" and not args.artifact:
        parser.error("ready requires --artifact")
    try:
        if args.command == "form":
            issues = form_errors(args.criteria,args.results)
            print(json.dumps(issues,ensure_ascii=False))
            return int(bool(issues))
        criteria_doc, results_doc = load(args.criteria), load(args.results)
        errors, warnings, summary = check(criteria_doc, results_doc)
        if args.command == "ready":
            if isinstance(results_doc,dict) and "binding" in results_doc:
                errors.append("Context Engine evidence requires toolkit.py task check in the original project")
            if not errors:
                errors.extend(readiness(criteria_doc, results_doc, args.artifact))
            summary["ready"] = not errors
    except (AcceptanceError, OSError) as exc:
        print(f"ACCEPTANCE ERROR: {exc}", file=sys.stderr)
        return 1
    if args.command == "table":
        print(table(criteria_doc, results_doc))
        return 1 if errors else 0
    for warning in warnings:
        print("WARNING: " + warning, file=sys.stderr)
    for error in errors:
        print("ERROR: " + error, file=sys.stderr)
    if args.json:
        print(json.dumps({"ok": not errors, **summary, "errors": errors}, ensure_ascii=False, indent=2))
    else:
        if args.command == "ready":
            print("READY" if not errors else "NOT READY")
        counts = ", ".join(f"{k}={v}" for k, v in summary.get("statuses", {}).items())
        print(f"ACCEPTANCE {'OK' if not errors else 'FAILED'}: {summary.get('criteria', 0)} criteria, "
              f"{summary.get('results', 0)} results ({counts}); revision {summary.get('revision')}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
