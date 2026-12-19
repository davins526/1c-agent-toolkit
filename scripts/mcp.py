#!/usr/bin/env python3
"""Discover a local BSL LS JAR, prepare/merge agent MCP config, verify handshake.

No binary download and no upstream executable is launched without `check`.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import threading
import tempfile
import tomllib

import toolkit as t

SERVER = "1c-toolkit-bsl"
BEGIN = "# BEGIN 1C AGENT TOOLKIT MCP\n"
END = "# END 1C AGENT TOOLKIT MCP\n"


def parse_config(data, fmt):
    if not data:
        return {}
    if fmt == "toml":
        return tomllib.loads(data.decode("utf-8-sig"))
    try:
        result = json.loads(data.decode("utf-8-sig"))
        if not isinstance(result, dict):
            raise t.ToolkitError("MCP config root must be a mapping")
        return result
    except ValueError:
        if fmt != "yaml":
            raise t.ToolkitError("Expected strict JSON; JSONC comments must be migrated manually")
        try:
            import yaml
        except ImportError as exc:
            raise t.ToolkitError("Existing YAML requires PyYAML; install requirements-dev.txt or merge the printed fragment manually") from exc
        result = yaml.safe_load(data) or {}
        if not isinstance(result, dict):
            raise t.ToolkitError("MCP config root must be a mapping")
        return result


def nested_parent(data, key):
    parts = key.split(".")
    current = data
    for part in parts:
        if part not in current:
            current[part] = {}
        if not isinstance(current[part], dict):
            raise t.ToolkitError(f"Existing config key {part} is not a mapping")
        current = current[part]
    return current


def entry_for(agent, jar, java):
    if agent["id"] == "opencode":
        return {"type": "local", "command": [java, "-jar", str(jar), "mcp"], "disabled": False}
    return {"command": java, "args": ["-jar", str(jar), "mcp"]}


def paths(args, agent):
    config = agent["mcp"].get("config_file")
    if not config:
        raise t.ToolkitError("This agent uses composition-specific MCP setup; follow docs/compatibility.md")
    return t.inside(args.home, config), t.state_path(args.home, agent).parent / "mcp-state.json"


def configure(args, agent, remove=False):
    config_path, state_path = paths(args, agent)
    fmt = agent["mcp"]["format"]
    original_exists = config_path.exists()
    original = config_path.read_bytes() if original_exists else b""
    config = parse_config(original, fmt)
    before = copy.deepcopy(config)
    servers = nested_parent(config, agent["mcp"]["servers_key"])
    old_state = t.read_json(state_path) if state_path.exists() else None
    if old_state and old_state.get("config") != str(config_path):
        raise t.ToolkitError("MCP ownership state belongs to a different config path")
    existing = servers.get(SERVER)
    if existing is not None and (not old_state or existing != old_state.get("entry")):
        raise t.ToolkitError("Existing MCP entry is user-owned or modified; refusing overwrite")
    if remove:
        if not old_state:
            raise t.ToolkitError("No MCP entry owned by this toolkit")
        servers.pop(SERVER, None)
        if fmt == "toml" and not servers and old_state.get("parent_was_absent"):
            config.pop("mcp_servers", None)
        entry = None
    else:
        jar = args.jar or (Path(os.environ["BSL_LS_JAR"]) if os.environ.get("BSL_LS_JAR") else None)
        if not jar or not jar.is_file():
            raise t.ToolkitError("Local BSL LS JAR missing; provide --jar or BSL_LS_JAR")
        jar = t.no_links(jar.absolute())
        digest = t.sha(jar.read_bytes())
        if not args.sha256 or digest.lower() != args.sha256.lower():
            raise t.ToolkitError("Supply --sha256 matching the independently verified local JAR")
        java = shutil.which("java")
        if not java:
            raise t.ToolkitError("Java executable unavailable")
        entry = entry_for(agent, jar, java)
        servers[SERVER] = entry
    if fmt == "toml":
        text = original.decode("utf-8-sig")
        if BEGIN in text:
            if text.count(BEGIN) != 1 or text.count(END) != 1:
                raise t.ToolkitError("Malformed toolkit TOML markers")
            start = text.index(BEGIN)
            finish = text.index(END, start) + len(END)
            text = text[:start] + text[finish:]
        elif existing is not None:
            raise t.ToolkitError("Toolkit TOML entry has no ownership markers")
        if not remove:
            text = text.rstrip() + "\n\n" + BEGIN + f"[mcp_servers.{SERVER}]\n"
            text += f"command = {json.dumps(entry['command'])}\nargs = {json.dumps(entry['args'])}\n" + END
        data = text.encode()
        if tomllib.loads(text) != config:
            raise t.ToolkitError("TOML merge would alter unrelated config; merge manually")
    else:
        # JSON is a valid YAML subset. All mappings are retained; comments may
        # be lost, but the complete original file is saved before writing.
        data = t.json_bytes(config)
    print(json.dumps({"agent": agent["id"], "config": str(config_path), "entry": entry,
                      "apply": args.apply, "runtime": "not-tested", "binary_download": False}, ensure_ascii=False, indent=2))
    if not args.apply:
        return
    if not remove and data == original and old_state and old_state.get("jar_sha256") == digest:
        print("MCP configuration already matches")
        return
    backup_root = state_path.parent / "mcp-backups"
    backup_root.mkdir(parents=True, exist_ok=True)
    import tempfile
    backup = Path(tempfile.mkdtemp(prefix="transaction-", dir=backup_root))
    (backup / "config.original").write_bytes(original)
    old_state_bytes = state_path.read_bytes() if state_path.exists() else None
    try:
        t.atomic_write(config_path, data)
        if remove:
            if state_path.exists():
                state_path.unlink()
        else:
            t.atomic_write(state_path, t.json_bytes({"config": str(config_path), "entry": entry,
                "jar_sha256": digest, "parent_was_absent": old_state.get("parent_was_absent", False) if old_state else agent["mcp"]["servers_key"] not in before}))
    except BaseException:
        if original_exists:
            t.atomic_write(config_path, original)
        elif config_path.exists():
            config_path.unlink()
        if old_state_bytes is not None:
            t.atomic_write(state_path, old_state_bytes)
        raise
    print(f"MCP configuration saved; original bytes in {backup}")


def handshake(command, timeout=30, root=None):
    process = subprocess.Popen(command, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, encoding="utf-8", bufsize=1)
    incoming = queue.Queue()
    def consume():
        for line in process.stdout:
            try:
                incoming.put(json.loads(line))
            except ValueError:
                pass
    reader = threading.Thread(target=consume, daemon=True)
    reader.start()
    # Drain stderr so a verbose server cannot block its transport.
    def drain_errors():
        for _ in process.stderr:
            pass
    errors = threading.Thread(target=drain_errors, daemon=True)
    errors.start()
    def send(data):
        process.stdin.write(json.dumps(data) + "\n")
        process.stdin.flush()
    registered = False
    def response(identifier):
        nonlocal registered
        import time
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                msg = incoming.get(timeout=max(0.01, deadline - time.monotonic()))
            except queue.Empty:
                break
            if root and msg.get("method") == "roots/list" and "id" in msg:
                send({"jsonrpc": "2.0", "id": msg["id"], "result": {
                    "roots": [{"name": "synthetic", "uri": root.as_uri()}]}})
                registered = True
                continue
            if msg.get("id") == identifier and "method" not in msg:
                if "error" in msg:
                    raise t.ToolkitError(f"MCP error: {msg['error']}")
                return msg.get("result", {})
        raise t.ToolkitError(f"MCP timeout waiting for response {identifier}")
    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18" if root else "2024-11-05",
            "capabilities": {"roots": {"listChanged": True}} if root else {},
            "clientInfo": {"name": "1c-agent-toolkit-check", "version": t.VERSION}}})
        initialized = response(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools = response(2).get("tools", [])
        if not tools:
            raise t.ToolkitError("Server returned no tools")
        if root:
            print("initialize OK; tools/list:", len(tools), file=sys.stderr)
            analyze = next((x for x in tools if x["name"] == "analyze_file"), {})
            if "file" not in analyze.get("inputSchema", {}).get("properties", {}):
                raise t.ToolkitError("Unsupported analyze_file schema")
            schema=analyze["inputSchema"]
            if (schema["properties"]["file"].get("type","string")!="string" or
                    set(schema.get("required",[]))-{"file"}):
                raise t.ToolkitError("Unsupported analyze_file parameter types")
            diagnostics = {}
            for i, name in enumerate(("Good.bsl", "Bad.bsl"), 3):
                send({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {
                    "name": "analyze_file", "arguments": {"file": str(root / name)}}})
                result = response(i)
                content = result["content"][0]["text"]
                if result.get("isError"):
                    raise t.ToolkitError(content)
                diagnostics[name] = json.loads(content)["diagnostics"]
            return {"server": initialized.get("serverInfo"), "roots": registered,
                    "tools": [tool["name"] for tool in tools], "analysis": verify_pair(diagnostics)}
        return {"initialize": initialized, "tools": [tool["name"] for tool in tools],
                "tool_execution": "not-tested", "scope": "initialize-and-tools-list-only"}
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        reader.join(timeout=2)
        errors.join(timeout=2)
        for stream in (process.stdin, process.stdout, process.stderr):
            stream.close()


def verify_pair(data):
    codes = {name: [item["code"] for item in data[name]] for name in ("Good.bsl", "Bad.bsl")}
    if codes["Good.bsl"] or "ParseError" not in codes["Bad.bsl"]:
        raise t.ToolkitError(f"Unexpected synthetic diagnostics: {codes}")
    return codes


def cli_probe(command, root):
    base = command[:command.index("-jar") + 2] + ["analyze"]
    rc, out, err, timed = t.run_capture(base + ["--help"], cwd=root, timeout=60)
    if timed or rc or not all(x in out + err for x in
                              ("--srcDir", "--workspaceDir", "--reporter", "--outputDir", "json")):
        raise t.ToolkitError("CLI analyze help unavailable or unsupported")
    output = root.parent / "reports"
    output.mkdir()
    rc, out, err, timed = t.run_capture(base + ["-s", str(root), "-w", str(root),
                                              "-r", "json", "-o", str(output)], cwd=root, timeout=120)
    if timed or rc:
        raise t.ToolkitError(f"CLI analyze failed ({rc}, timeout={timed}): {(err or out)[-500:]}")
    files = t.read_json(output / "bsl-json.json")["fileinfos"]
    return verify_pair({x["path"].rsplit("/", 1)[-1]: x["diagnostics"] for x in files})


def probe(command, mode):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "src"
        root.mkdir()
        (root / "Good.bsl").write_text("Процедура Пример() Экспорт\n    Возврат;\nКонецПроцедуры\n", encoding="utf-8")
        (root / "Bad.bsl").write_text("Процедура Ошибка(\nКонецПроцедуры\n", encoding="utf-8")
        report = {"platform_compile": "NOT_RUN", "mcp": "NOT_RUN", "cli": "NOT_RUN"}
        if mode != "cli":
            try:
                report["mcp"] = handshake(command, timeout=60, root=root)
                return report
            except (t.ToolkitError, ValueError, KeyError, IndexError, TypeError, OSError) as exc:
                if mode != "auto":
                    raise
                print(f"MCP: {exc}", file=sys.stderr)
                report["mcp"] = {"error": str(exc)}
        report["cli"] = cli_probe(command, root)
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["configure", "remove", "check"])
    parser.add_argument("--agent", default="auto")
    parser.add_argument("--hermes-profile")
    parser.add_argument("--probe", choices=("mcp", "cli", "auto"), help="Check synthetic BSL pair")
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--jar", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        args.home = t.no_links(args.home.absolute())
        agent = t.get_agent(args)
        if args.hermes_profile and agent["id"] != "hermes":
            raise t.ToolkitError("Select Hermes for --hermes-profile")
        if args.probe and args.command != "check":
            raise t.ToolkitError("--probe requires check")
        if args.command == "check":
            config_path, state_path = paths(args, agent)
            if not state_path.exists():
                raise t.ToolkitError("Configure this MCP entry before checking it")
            state = t.read_json(state_path)
            current = nested_parent(parse_config(config_path.read_bytes(), agent["mcp"]["format"]), agent["mcp"]["servers_key"]).get(SERVER)
            if current != state["entry"]:
                raise t.ToolkitError("MCP entry changed since configuration")
            entry = state["entry"]
            command = entry["command"] if isinstance(entry["command"], list) else [entry["command"], *entry["args"]]
            jar = Path(command[command.index("-jar") + 1])
            if args.probe and (not jar.is_absolute() or command[1:] != ["-jar", str(jar), "mcp"]):
                raise t.ToolkitError("Reconfigure with an absolute local JAR path before probing")
            if t.sha(jar.read_bytes()) != state["jar_sha256"]:
                raise t.ToolkitError("JAR changed after verification")
            print(json.dumps(probe(command, args.probe) if args.probe else handshake(command), ensure_ascii=False, indent=2))
        elif args.apply:
            with t.install_lock(args.home, agent):
                configure(args, agent, args.command == "remove")
        else:
            configure(args, agent, args.command == "remove")
    except (t.ToolkitError, OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
