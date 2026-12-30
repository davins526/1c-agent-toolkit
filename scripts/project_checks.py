"""Opt-in project instructions and comparison of local session observations."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys

import toolkit as t


def context(project, remove, apply):
    root = t.no_links(project)
    if not root.is_dir() or root.is_relative_to(t.ROOT):
        raise t.ToolkitError("Choose an existing working project outside Toolkit")
    # Preserve existing Hermes context precedence. Never edit an ancestor.
    names = (".hermes.md", "HERMES.md", "AGENTS.override.md", "AGENTS.md", "agents.md")
    paths = [t.no_links(root / name) for name in names]
    target = next((p for p in paths if p.is_file() and p.stat().st_size), root / "AGENTS.md")
    if target.name not in names[:2] and any((p / ".git").exists() for p in (root, *root.parents)):
        for parent in root.parents:
            if (root / ".git").exists():
                break
            if any((parent / name).is_file() for name in names[:2]):
                raise t.ToolkitError("Parent Hermes context may shadow project instructions")
            if (parent / ".git").exists():
                break
    if not (target.exists() and target.stat().st_size) and any((root / n).exists() for n in
                                   ("CLAUDE.md", "claude.md", ".cursorrules", ".cursor/rules")):
        raise t.ToolkitError("Creating AGENTS.md may shadow existing project context")
    old = target.read_bytes() if target.exists() else b""
    old.decode("utf-8")
    marker = b"\n\n<!-- 1c-toolkit:"
    original, sep, tail = old.partition(marker)
    created = not target.exists()
    if sep:
        header, _, block = tail.partition(b" -->\n")
        mode, _, digest = header.partition(b":")
        created = mode == b"new"
        if (mode not in (b"new", b"append") or digest != t.sha(block).encode()
                or (created and original) or marker in block):
            raise t.ToolkitError("Managed context changed; preserve edits and reconcile manually")
    elif remove:
        raise t.ToolkitError("No managed context")
    core = (t.ROOT / "AGENTS.md").read_bytes().replace(b"\r\n", b"\n")
    core = core.split(b"<!-- toolkit-core -->\n", 1)[1].split(b"<!-- /toolkit-core -->", 1)[0]
    block = core + ("\nToolkit " + t.VERSION + " | " + str(t.ROOT) + "/workflows/README.md\n"
                    + "1C-CORE-" + t.sha(core)[:12] + "\n").encode()
    new = original if remove else (original + marker + (b"new:" if created else b"append:")
                                   + t.sha(block).encode() + b" -->\n" + block)
    plan = {"file": str(target), "remove": remove, "before": t.sha(old) if target.exists() else None,
            "after": None if remove and created else t.sha(new)}
    token = t.sha(t.json_bytes(plan))
    print(json.dumps(dict(plan, plan=token, session="unverified",
                          append=None if remove else block.decode()), ensure_ascii=False))
    if apply is None:
        return
    if apply != token:
        raise t.ToolkitError("Review a fresh plan before applying")
    if remove and created:
        target.unlink()
    elif new != old:
        t.atomic_write(target, new)


def channel_issues(doc):
    issues = []
    expected = doc["target"]
    if expected.get("purpose") != "test":
        issues.append("Confirm authorized test environment")
    fields = ("base", "platform", "configuration")
    required = doc["required"]
    if not isinstance(required, list) or not required:
        raise t.ToolkitError("List required channels: ui, com, designer")
    if "mcp" in required and expected.get("confirmed_test_copy") is not True:
        issues.append("MCP requires confirmed test copy")
    for name in required:
        if name not in ("ui", "designer", "com", "mcp"):
            raise t.ToolkitError("Unknown channel")
        actual = doc.get(name, {})
        for extra in ("alias","identity","access"):
            if extra in expected or name=="mcp":
                if not expected.get(extra) or expected[extra]!=actual.get(extra):
                    issues.append(name+": confirm "+extra)
        for key in fields + (("client", "role") if name == "ui" else ()):
            if not isinstance(expected.get(key), str) or not expected[key].strip() or actual.get(key) != expected[key]:
                issues.append(f"{name}: confirm target {key}")
        if actual.get("login") is not True:
            issues.append(f"{name}: confirm authorized login")
        if name == "ui" and not actual.get("tool", "").strip():
            issues.append("ui: discover deferred computer_use or approved client tool")
    return issues


def preflight(observations, profile=None, home=None):
    report = {"toolkit": t.VERSION, "cwd": str(Path.cwd()), "hermes_home": os.getenv("HERMES_HOME"),
              "hermes_cli": shutil.which("hermes"), "mode": "offline", "session": "unverified", "issues": []}
    issues = report["issues"]
    if profile:
        home = t.no_links(home or Path.home())
        agent = t.get_agent(argparse.Namespace(home=home, agent="hermes", hermes_profile=profile))
        state = t.read_state(home, agent)
        resolved = (home / agent["skills_dir"]).parent
        report.update(profile=profile, resolved_home=str(resolved), installed=state.get("version"),
                      skills_recorded=len(state.get("skills", [])))
        if not report["hermes_home"] or t.no_links(report["hermes_home"]) != resolved:
            issues.append("Confirm active HERMES_HOME in the intended session")
        if state.get("version") != t.VERSION:
            issues.append("Verify installed Toolkit version and profile")
    if observations:
        doc = t.read_json(observations)
        report["mode"] = "compare-observations"
        issues.extend(channel_issues(doc))
    print(json.dumps(report, ensure_ascii=False))
    return int(bool(issues))


def main(argv):
    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="action", required=True)
    ctx = subs.add_parser("context")
    ctx.add_argument("--project-dir", type=Path, required=True)
    ctx.add_argument("--remove", action="store_true")
    ctx.add_argument("--apply-plan")
    pre = subs.add_parser("preflight")
    pre.add_argument("--observations", type=Path)
    pre.add_argument("--hermes-profile")
    pre.add_argument("--home", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "preflight":
            return preflight(args.observations, args.hermes_profile, args.home)
        context(args.project_dir, args.remove, args.apply_plan)
        return 0
    except (t.ToolkitError, OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
