#!/usr/bin/env python3
"""Offline integration: real locked skill bytes, temporary agent homes only."""
import argparse
import ast
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import toolkit as t


def run(args):
    with redirect_stdout(io.StringIO()):
        code = t.main(args)
    if code:
        raise RuntimeError(f"Toolkit smoke command failed: {args}")


def main():
    focused = argparse.ArgumentParser()
    focused.add_argument("--focused", action="store_true")
    focused = focused.parse_args().focused
    component = t.component_lock()
    cache = t.ROOT / ".toolkit/sources"
    source = cache / component["id"] / component["commit"]
    scripts_checked = 0
    for entry in component["files"]:
        if entry["path"].endswith(".py"):
            ast.parse((source / entry["path"]).read_text(encoding="utf-8-sig"), filename=entry["path"])
            scripts_checked += 1
    results = []
    with tempfile.TemporaryDirectory(prefix="1c-toolkit-smoke-") as temp:
        for agent in (["hermes"] if focused else list(t.load_agents())):
            print(f"Checking isolated adapter: {agent}", file=sys.stderr, flush=True)
            home = Path(temp) / agent
            base = ["--agent", agent, "--home", str(home), "--cache", str(cache), "--offline"]
            profile = "full" if agent == "hermes" and not focused else "minimal"
            extra = ["--allow", "build,database,web-testing,admin"] if profile == "full" else []
            run(["install", *base, "--profile", profile, "--team", *extra])
            run(["install", *base, "--profile", profile, "--team", *extra])
            run(["verify", *base])
            run(["update", *base, *extra])
            run(["uninstall", *base])
            results.append({"agent": agent, "profile": profile, "file_lifecycle": "passed",
                            "agent_discovery": "not-tested"})
    # Exercise the existing community XML reader without a 1C runtime.
    info = source / component["skills_root"] / "form-info/scripts/form-info.py"
    info_result = "not-in-distribution"
    if info.is_file():
        result = subprocess.run([sys.executable, str(info), "--help"], capture_output=True, text=True, timeout=20)
        if result.returncode or "FormPath" not in result.stdout:
            raise RuntimeError("Upstream form-info CLI smoke failed: " + result.stderr)
        info_result = "argument-parser-passed; no-1C-execution"
    print(json.dumps({"source_commit": component["commit"], "python_scripts_syntax_checked": scripts_checked,
                      "upstream_form_info": info_result, "adapters": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
