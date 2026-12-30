#!/usr/bin/env python3
"""1C Agent Toolkit: pinned upstream distribution, no upstream code execution.

Python >=3.11, standard library only. All writes are planned, hashed and journaled.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import importlib.metadata
import json
import locale
import os
import time
import zipfile
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.9.0-alpha.1"
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
MAX_FILE = 8 * 1024 * 1024
CAPABILITIES = ("build", "database", "web-testing", "admin")
RUNTIMES = ("python", "powershell")
EXTRAS_DIRS = (".claude/hooks", ".opencode/plugins/cc-1c-skills-hooks", ".1c-agent-toolkit/upstream")
PINNED_PYTHON = {"lxml": "6.2.1", "Pillow": "13.0.0", "psutil": "7.2.2"}


class ToolkitError(Exception):
    """Expected validation or environment failure."""


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (ValueError, OSError) as exc:
        raise ToolkitError(f"Cannot read JSON {path}: {exc}") from exc


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def safe_relative(value):
    if not isinstance(value, str) or "\\" in value or ":" in value:
        raise ToolkitError(f"Unsafe relative path: {value!r}")
    p = PurePosixPath(value)
    if p.is_absolute() or not p.parts or any(x in ("", ".", "..") for x in value.split("/")):
        raise ToolkitError(f"Unsafe relative path: {value!r}")
    if any(x.endswith((".", " ")) or re.match(r"(?i)^(con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\.|$)", x) for x in p.parts):
        raise ToolkitError(f"Windows-ambiguous path: {value!r}")
    return p


def no_links(path):
    """Reject symlink/junction redirection in any existing ancestor."""
    path = Path(os.path.abspath(path))
    for item in (path, *path.parents):
        linked = item.is_symlink()
        if item.exists():
            linked = linked or getattr(item.lstat(), "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003)
        if linked or (hasattr(item, "is_junction") and item.is_junction()):
            raise ToolkitError(f"Refusing linked path: {item}")
    return path


def inside(base, relative):
    p = safe_relative(relative)
    result = no_links(Path(base).joinpath(*p.parts))
    if not result.is_relative_to(Path(base).absolute()):
        raise ToolkitError(f"Path escapes destination: {relative}")
    return result


def load_agents():
    return {x["id"]: x for x in read_json(ROOT / "adapters/registry.json")["agents"]}


def detect(home):
    result = []
    for agent in load_agents().values():
        command = agent.get("version_command")
        exe = shutil.which(command[0]) if command else None
        if exe or (home / agent["skills_dir"]).parent.is_dir():
            version = None
            if exe:
                try:
                    p = subprocess.run([exe, *command[1:]], capture_output=True, text=True, timeout=10)
                    version = (p.stdout or p.stderr).strip()[:300] if p.returncode == 0 else "version query failed"
                except (OSError, subprocess.SubprocessError):
                    version = "version query unavailable"
            result.append({"agent": agent["id"], "executable": exe, "version": version,
                           "skills_dir": str(home / agent["skills_dir"]), "status": "detected-not-runtime-tested"})
    return result


PROFILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\Z")


def hermes_root():
    env = os.environ.get("HERMES_HOME")
    if env:
        home = no_links(Path(env).absolute())
        if home.parent.name == "profiles":
            return home.parent.parent
        return home
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA")
        return no_links((Path(base) if base else Path.home() / "AppData" / "Local").absolute() / "hermes")
    for candidate in (Path.home() / ".local/share/hermes", Path.home() / ".hermes"):
        if candidate.is_dir():
            return no_links(candidate.absolute())
    return Path.home() / ".local/share/hermes"


def resolve_hermes_profile(name):
    if not isinstance(name, str) or not PROFILE_NAME.fullmatch(name) or name in (".", ".."):
        raise ToolkitError(f"Invalid Hermes profile name: {name!r}")
    env = os.environ.get("HERMES_HOME")
    root = hermes_root()
    candidates = []
    if name == "default":
        if env:
            home = no_links(Path(env).absolute())
            if home.parent.name == "profiles":
                candidates.append(home.parent.parent)
            else:
                candidates.append(home)
        candidates += [root, Path.home() / ".hermes", Path.home() / ".local/share/hermes"]
    else:
        if env:
            home = no_links(Path(env).absolute())
            if (home/"profiles").is_dir():
                candidates.append(home/"profiles"/name)
            if home.parent.name == "profiles" and home.name == name:
                candidates.append(home)
            if home.parent.name == "profiles":
                candidates.append(home.parent / name)
            else:
                candidates.append(home / "profiles" / name)
        candidates += [root / "profiles" / name, Path.home() / ".hermes" / "profiles" / name,
                       Path.home() / ".local/share/hermes" / "profiles" / name]
    seen = []
    for candidate in candidates:
        candidate = no_links(candidate)
        if str(candidate) in seen:
            continue
        seen.append(str(candidate))
        if candidate.is_dir():
            return candidate
    raise ToolkitError(f"Hermes profile not found: {name}; checked " + ", ".join(seen))


def get_agent(args):
    agents = load_agents()
    if args.agent == "auto":
        found = detect(args.home)
        if len(found) != 1:
            raise ToolkitError("Auto-detection is ambiguous or empty; choose --agent explicitly. "
                               + ", ".join(x["agent"] for x in found))
        args.agent = found[0]["agent"]
    if args.agent not in agents:
        raise ToolkitError(f"Unknown agent: {args.agent}")
    agent = dict(agents[args.agent])
    agent["_default_skills_dir"] = agent["skills_dir"]
    agent["_scope"] = getattr(args, "scope", "user")
    explicit = getattr(args, "skills_dir", None)
    if agent["_scope"] == "project":
        if explicit:
            target = no_links(Path(explicit).absolute())
            if not target.is_relative_to(args.home):
                raise ToolkitError("--skills-dir must be inside --home so ownership stays confined")
            agent["skills_dir"] = target.relative_to(args.home).as_posix()
        else:
            project_dir = agent.get("project_skills_dir")
            if not project_dir:
                raise ToolkitError(f"Project-scope skill directory is not documented for {agent['id']}")
            agent["skills_dir"] = project_dir
        return agent
    hermes_profile = getattr(args, "hermes_profile", None)
    if explicit:
        target = no_links(Path(explicit).absolute())
        if not target.is_relative_to(args.home):
            raise ToolkitError("--skills-dir must be inside --home so ownership stays confined")
        agent["skills_dir"] = target.relative_to(args.home).as_posix()
    elif agent["id"] == "hermes" and hermes_profile:
        profile_dir = resolve_hermes_profile(hermes_profile)
        if not profile_dir.is_relative_to(args.home):
            raise ToolkitError("Hermes profile is outside --home; choose a common --home explicitly")
        agent["skills_dir"] = (profile_dir / "skills").relative_to(args.home).as_posix()
        agent["hermes_profile"] = hermes_profile
    elif agent["id"] == "hermes" and os.environ.get("HERMES_HOME") and args.home == Path.home().absolute():
        target = no_links(Path(os.environ["HERMES_HOME"]).absolute() / "skills")
        if not target.is_relative_to(args.home):
            raise ToolkitError("HERMES_HOME is outside --home; choose a common --home explicitly")
        agent["skills_dir"] = target.relative_to(args.home).as_posix()
    if agent["id"] == "hermes" and hermes_profile and not explicit:
        profile_dir = resolve_hermes_profile(hermes_profile)
        config = no_links(profile_dir / "config.yaml")
        if config.is_relative_to(args.home):
            agent["mcp"] = dict(agent.get("mcp", {}))
            agent["mcp"]["config_file"] = config.relative_to(args.home).as_posix()
    elif agent["id"] == "hermes" and os.environ.get("HERMES_HOME") and not explicit and args.home == Path.home().absolute():
        config = no_links(Path(os.environ["HERMES_HOME"]).absolute() / "config.yaml")
        if not config.is_relative_to(args.home):
            raise ToolkitError("HERMES_HOME config is outside --home")
        agent["mcp"] = dict(agent.get("mcp", {}))
        agent["mcp"]["config_file"] = config.relative_to(args.home).as_posix()
    if agent["id"] == "deepseek-harness" and os.environ.get("DSH_HOME") and not explicit:
        target = no_links(Path(os.environ["DSH_HOME"]).absolute() / "skills")
        if not target.is_relative_to(args.home):
            raise ToolkitError("DSH_HOME is outside --home")
        agent["skills_dir"] = target.relative_to(args.home).as_posix()
    return agent


def lock_components():
    lock = read_json(ROOT / "catalog/dependency-lock.json")
    components = lock.get("components")
    if not isinstance(components, list) or not components:
        raise ToolkitError("Dependency lock has no components")
    identifiers = set()
    for component in components:
        if not isinstance(component, dict) or not isinstance(component.get("id"), str) or component["id"] in identifiers:
            raise ToolkitError("Invalid or duplicate dependency component id")
        identifiers.add(component["id"])
        if not re.fullmatch(r"[0-9a-f]{40}", component.get("commit", "")):
            raise ToolkitError("Dependency must use an immutable commit SHA")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", component.get("repository", "")):
            raise ToolkitError("Invalid repository")
        files = component.get("files")
        if not isinstance(files, list) or not files:
            raise ToolkitError(f"Component {component['id']} has no locked files")
        for f in files:
            safe_relative(f["path"])
            if not re.fullmatch(r"[0-9a-f]{40}", f.get("git_blob_sha", "")):
                raise ToolkitError("Invalid blob hash")
        if len({f["path"].casefold() for f in files}) != len(files):
            raise ToolkitError("Case-insensitive duplicate source paths")
    return components


def component_lock():
    components = lock_components()
    primary = [c for c in components if c["id"] == "cc-1c-skills"]
    if len(primary) != 1:
        raise ToolkitError("Dependency lock must contain exactly one cc-1c-skills component")
    return primary[0]


def tooling_component():
    components = lock_components()
    found = [c for c in components if c["id"] == "cc-1c-skills-tooling"]
    if len(found) > 1:
        raise ToolkitError("Duplicate tooling component")
    return found[0] if found else None


def source_cache(args, component):
    return args.cache / component["id"] / component["commit"]


def decode_process_output(data):
    """Decode Windows console output without losing diagnostics to UnicodeDecodeError."""
    if isinstance(data, str):
        return data
    if not data:
        return ""
    encodings = ["utf-8", locale.getpreferredencoding(False), "cp866", "cp1251"]
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def run_capture(cmd, cwd=None, timeout=600, env=None, input_data=None):
    """Run an external tool; always return decoded stdout/stderr and timeout flag."""
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            stdin=subprocess.PIPE if input_data is not None else None, env=env,
                            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    try:
        out, err = proc.communicate(input=input_data, timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        timed_out = True
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           capture_output=True, timeout=30)
        else:
            proc.kill()
        try:
            out, err = proc.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
    return proc.returncode, decode_process_output(out), decode_process_output(err), timed_out


def find_node_tooling():
    """Resolve node/npm to executable files, avoiding Windows .cmd shims."""
    node = shutil.which("node") or shutil.which("node.exe")
    npm_path = shutil.which("npm") or shutil.which("npm.cmd") or shutil.which("npm.exe")
    npm_cli = npx_cli = None
    if npm_path:
        base = Path(npm_path).resolve().parent
        candidates = [base / "node_modules/npm/bin/npm-cli.js",
                      base / "lib/node_modules/npm/bin/npm-cli.js"]
        for candidate in candidates:
            if candidate.is_file():
                npm_cli = str(candidate)
                break
        for name in ("npx-cli.js", "npx-cli.js"):
            candidate = (Path(npm_cli).parent / name) if npm_cli else None
            if candidate and candidate.is_file():
                npx_cli = str(candidate)
                break
    return {"node": node, "npm_path": npm_path, "npm_cli": npm_cli, "npx_cli": npx_cli}


def playwright_browser_cache():
    dirs = []
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        dirs.append(Path(os.environ["LOCALAPPDATA"]) / "ms-playwright")
    dirs.append(Path.home() / ".cache/ms-playwright")
    return dirs


def expected_chromium_revision(scripts_dir):
    """Chromium revision required by the Playwright package installed next to web-test."""
    if not scripts_dir:
        return None
    for relative in ("node_modules/playwright-core/browsers.json", "node_modules/playwright/browsers.json"):
        path = Path(scripts_dir) / relative
        if not path.is_file():
            continue
        try:
            data = read_json(path)
        except (ToolkitError, OSError):
            return None
        for browser in data.get("browsers", []) if isinstance(data, dict) else []:
            if isinstance(browser, dict) and browser.get("name") == "chromium" and browser.get("revision"):
                return str(browser["revision"])
    return None


def chromium_executables(revision=None):
    found = []
    patterns = ("chromium-*/chrome-win*/chrome.exe", "chromium-*/chrome-linux*/chrome",
                "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
                "chromium_headless_shell-*/chrome-win*/headless_shell.exe",
                "chromium_headless_shell-*/chrome-linux*/headless_shell")
    if revision:
        # A browser of another Playwright revision is not usable by the installed package.
        patterns = tuple(p.replace("chromium-*", "chromium-" + revision) for p in patterns[:3])
    for root in playwright_browser_cache():
        if not root.is_dir():
            continue
        for pattern in patterns:
            for item in root.glob(pattern):
                marker = item.parents[1] / "INSTALLATION_COMPLETE" if item.parent.name.startswith("chrome-") else item.parent / "INSTALLATION_COMPLETE"
                if item.is_file() and (item.parent / "INSTALLATION_COMPLETE").is_file() or (item.is_file() and marker.is_file()):
                    found.append(item)
    return found


def fetch_source(args, component):
    cache = source_cache(args, component)
    no_links(cache)
    missing = []
    for entry in component["files"]:
        path = inside(cache, entry["path"])
        if path.is_file() and git_sha(path.read_bytes()) == entry["git_blob_sha"]:
            continue
        if path.exists():
            raise ToolkitError(f"Source cache integrity failure: {entry['path']}")
        missing.append((entry, path))
    if missing and args.offline:
        raise ToolkitError(f"Offline source cache incomplete: {len(missing)} files missing; "
                           "run `python scripts/toolkit.py fetch` while online first")
    for entry, dest in missing:
        url = f"https://raw.githubusercontent.com/{component['repository']}/{component['commit']}/{entry['path']}"
        request = urllib.request.Request(url, headers={"User-Agent": "1c-agent-toolkit/" + VERSION})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                if not response.url.startswith("https://raw.githubusercontent.com/"):
                    raise ToolkitError("Unexpected upstream redirect")
                data = response.read(MAX_FILE + 1)
        except OSError as exc:
            raise ToolkitError(f"Cannot download {entry['path']}: {exc}") from exc
        if len(data) > MAX_FILE or git_sha(data) != entry["git_blob_sha"]:
            raise ToolkitError(f"Downloaded content does not match lock: {entry['path']}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(dest, data)
    return cache


def atomic_write(path, data):
    path = no_links(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".1c-toolkit-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def catalog():
    return read_json(ROOT / "catalog/skills.json")["skills"]


def allowed_capabilities(args):
    raw = getattr(args, "allow", None) or []
    values = []
    if isinstance(raw, str):
        raw = [raw]
    for item in raw:
        values.extend(part.strip() for part in str(item).split(",") if part.strip())
    unknown = sorted(set(values) - set(CAPABILITIES))
    if unknown:
        raise ToolkitError("Unknown capability: " + ", ".join(unknown) + "; allowed: " + ", ".join(CAPABILITIES))
    return set(values)


def select_skills(args):
    entries = {x["id"]: x for x in catalog()}
    profiles = read_json(ROOT / "catalog/profiles.json")["profiles"]
    if args.skill:
        ids = set(args.skill)
    else:
        if args.profile not in profiles:
            raise ToolkitError(f"Unknown profile: {args.profile}")
        ids = set(profiles[args.profile]["skills"])
    pending = list(ids)
    while pending:
        name = pending.pop()
        if name not in entries:
            raise ToolkitError(f"Unknown skill: {name}")
        for dependency in entries[name].get("dependencies", []):
            if dependency not in ids:
                ids.add(dependency)
                pending.append(dependency)
    selected = [entries[name] for name in sorted(ids)]
    if any(x["status"] in ("planned", "deprecated") for x in selected):
        raise ToolkitError("Planned/deprecated components cannot be installed")
    if any(x["status"] == "experimental" for x in selected) and not args.experimental:
        raise ToolkitError("Experimental selection requires --experimental")
    if any(args.agent not in x["supported_agents"] for x in selected):
        raise ToolkitError("Selected skill has no adapter for this agent")
    required = sorted({cap for skill in selected for cap in skill.get("capabilities", [])})
    allowed = allowed_capabilities(args)
    missing = [cap for cap in required if cap not in allowed]
    if missing:
        raise ToolkitError("Selected skills require explicit opt-in capabilities: " + ", ".join(missing)
                           + "; re-run with --allow " + ",".join(missing)
                           + " (and verify an explicitly permitted, isolated environment)")
    return selected


def adapt_markdown(data, target, skill_file=True):
    text = data.decode("utf-8-sig")
    if skill_file and text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end < 0:
            raise ToolkitError("Unterminated SKILL frontmatter")
        # Preserve source bodies, normalize only adapter-specific frontmatter.
        # Upstream Claude allowed-tools/argument-hint are not portable metadata.
        front = text[4:end]
        fields = {}
        for field in ("name", "description"):
            m = re.search(r"^" + field + r":\s*(.+)$", front, re.M)
            if not m or m.group(1).strip() in (">", "|", ">-", "|-"):
                raise ToolkitError(f"Unsupported upstream {field} metadata; review adapter")
            fields[field] = m.group(1).strip()
        text = "---\n" + "\n".join(f"{k}: {v}" for k, v in fields.items()) + "\n---" + text[end + 4:]
    return text.replace(".agents/skills/", target.as_posix().rstrip("/") + "/").encode("utf-8")


PY_INVOCATION = re.compile(r"python\s+(?P<q>[\"']?)(?P<path>[^\"\s]+?)\.py(?P=q)")

POLICY_PY_SCRIPTS = {
    "db-create", "db-dump-cf", "db-dump-dt", "db-dump-xml", "db-load-cf", "db-load-dt",
    "db-load-git", "db-load-xml", "db-update", "db-run", "db-cfe-admin", "db-repo",
    "epf-build", "epf-dump", "web-publish", "web-stop", "web-unpublish",
}
POLICY_PS1_SCRIPTS = POLICY_PY_SCRIPTS | {"web-info", "web-stop", "web-unpublish"}


def _py_guard_prefix():
    return (
        "# Toolkit runtime policy guard (deny by default; OS/network/1C isolation remains the boundary)\n"
        "import os as _toolkit_os, sys as _toolkit_sys\n"
        "_toolkit_sys.path.insert(0, _toolkit_os.path.dirname(_toolkit_os.path.abspath(__file__)))\n"
        "from _toolkit_policy import enforce as _toolkit_enforce\n"
        "_toolkit_enforce(__file__, _toolkit_sys.argv[1:])\n"
    )


def _inject_py_guard(data):
    text = data.decode("utf-8-sig")
    if "_toolkit_policy import enforce" in text:
        return data
    bom = data.startswith(b"\xef\xbb\xbf")
    lines = text.splitlines(keepends=True)
    if lines and lines[0].startswith("#!"):
        text = lines[0] + _py_guard_prefix() + "".join(lines[1:])
    else:
        text = _py_guard_prefix() + text
    out = text.encode("utf-8")
    return (b"\xef\xbb\xbf" + out) if bom else out


def _ps1_param_end(text):
    match = re.search(r"(?mi)^[ \t]*param\s*\(", text)
    if not match:
        return None
    i = text.find("(", match.start())
    depth, quote, block_comment = 0, None, False
    while i < len(text):
        ch = text[i]
        nxt = text[i:i + 2]
        if block_comment:
            if nxt == "#>":
                block_comment = False
                i += 2
                continue
            i += 1
            continue
        if quote:
            if ch == quote:
                if i + 1 < len(text) and text[i + 1] == quote:
                    i += 2
                    continue
                quote = None
            elif quote == '"' and ch == "`":
                i += 2
                continue
            i += 1
            continue
        if nxt == "<#":
            block_comment = True
            i += 2
            continue
        if ch == "#":
            end = text.find("\n", i)
            i = len(text) if end < 0 else end + 1
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return None


def _inject_ps1_guard(data):
    bom = data.startswith(b"\xef\xbb\xbf")
    text = data.decode("utf-8-sig")
    if "Invoke-ToolkitCliPolicy" in text:
        return data
    end = _ps1_param_end(text)
    if end is None:
        return data
    guard = ("\n# Toolkit runtime policy guard\n"
             ". (Join-Path $PSScriptRoot '_toolkit_policy.ps1')\n"
             "Invoke-ToolkitCliPolicy -ScriptPath $PSCommandPath -Arguments $PSBoundParameters\n")
    text = text[:end] + guard + text[end:]
    out = text.encode("utf-8")
    return (b"\xef\xbb\xbf" + out) if bom else out


def _inject_mjs_guard(data):
    text = data.decode("utf-8")
    if "_toolkit_policy.mjs" in text:
        return data
    guard = ("import { enforceCliPolicy } from './_toolkit_policy.mjs';\n"
             "enforceCliPolicy(process.argv);\n")
    lines = text.splitlines(keepends=True)
    if lines and lines[0].startswith("#!"):
        text = lines[0] + guard + "".join(lines[1:])
    else:
        text = guard + text
    return text.encode("utf-8")


def inject_cli_policy(agent, skill, relative, data):
    """Attach the runtime CLI policy guard to live 1C skill entry points."""
    if not {"build", "database", "web-testing", "admin"} & set(skill.get("capabilities", [])):
        return data, {}
    name = Path(relative).name
    stem = Path(relative).stem.lower()
    files = {}
    if relative.startswith("scripts/") and relative.endswith(".py") and stem in POLICY_PY_SCRIPTS:
        data = _inject_py_guard(data)
        files[f"{agent['skills_dir']}/{skill['id']}/scripts/_toolkit_policy.py"] = (ROOT / "guards/cli_policy.py").read_bytes()
    elif relative.startswith("scripts/") and relative.endswith(".ps1") and stem in POLICY_PS1_SCRIPTS:
        data = _inject_ps1_guard(data)
        files[f"{agent['skills_dir']}/{skill['id']}/scripts/_toolkit_policy.ps1"] = (ROOT / "guards/cli_policy.ps1").read_bytes()
    elif skill["id"] == "web-test" and relative == "scripts/cli/commands/test.mjs":
        marker = b"    await browser.createContext(name, spec.url,"
        if data.count(marker) != 1:
            raise ToolkitError("Unknown web-test context creation")
        data = (b"import {checkWebPolicy as verifyContext} from '../../_toolkit_policy.mjs';\n" +
                data.replace(marker,b"    verifyContext(['node','run.mjs','start',spec.url]);\n"+marker))
    elif (skill["id"] == "web-test" and relative == "scripts/run.mjs"):
        data = _inject_mjs_guard(data)
        files[f"{agent['skills_dir']}/{skill['id']}/scripts/_toolkit_policy.mjs"] = (ROOT / "guards/cli_policy.mjs").read_bytes()
    return data, files




def adapt_runtime(text, runtime, agent_id, ps_relative_paths):
    """Rewrite Python invocations to PowerShell only when the same skill ships the .ps1 twin."""
    if runtime != "powershell":
        return text
    bypass = " -ExecutionPolicy Bypass" if agent_id == "codex" else ""

    def replace(match):
        path = match.group("path")
        quote = match.group("q")
        candidates = []
        for index, char in enumerate(path):
            if char in "/\\":
                candidates.append(path[index + 1:])
        if not any((candidate + ".ps1") in ps_relative_paths for candidate in candidates):
            return match.group(0)
        return f"powershell.exe -NoProfile{bypass} -File {quote}{path}.ps1{quote}"

    return PY_INVOCATION.sub(replace, text)


def role_files(agent, home):
    root = agent.get("subagents_dir")
    if not root:
        return {}, "Runtime delegation: role guides remain in agents/; no native file adapter"
    if agent["id"] not in ("claude-code", "codex", "opencode", "cursor"):
        return {}, "Native role file adapter not implemented for this agent"
    files = {}
    for role in ("developer", "architect", "reviewer", "tester", "devops", "analyst"):
        prompt = (ROOT / f"agents/{role}/AGENT.md").read_text(encoding="utf-8")
        prompt = prompt.replace("[общие правила](../../AGENTS.md)", "общие правила ниже")
        prompt += "\n\n" + (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        name = "1c-toolkit-" + role
        description = "1C Agent Toolkit: " + role
        if agent["id"] == "codex":
            # TOML basic strings use JSON-compatible escapes; literal multiline is unnecessary.
            text = f"name = {json.dumps(name)}\ndescription = {json.dumps(description)}\ndeveloper_instructions = {json.dumps(prompt, ensure_ascii=False)}\n"
            ext = ".toml"
        else:
            extra = "mode: subagent\n" if agent["id"] == "opencode" else ""
            text = f"---\nname: {name}\ndescription: {json.dumps(description)}\n{extra}---\n\n{prompt}"
            ext = ".md"
        files[root + "/" + name + ext] = text.encode()
    return files, "Role templates generated; actual native discovery requires agent smoke check"


def state_path(home, agent):
    if agent.get("_scope") == "project":
        return inside(home, f".1c-agent-toolkit/{agent['id']}/manifest.json")
    default = agent.get("_default_skills_dir", agent["skills_dir"])
    if agent["skills_dir"] == default:
        return inside(home, f".local/share/1c-agent-toolkit/{agent['id']}/manifest.json")
    key = hashlib.sha256(agent["skills_dir"].encode("utf-8")).hexdigest()[:12]
    return inside(home, f".local/share/1c-agent-toolkit/{agent['id']}/instances/{key}/manifest.json")


def prune_empty_owned_dirs(home, agent, removed_paths):
    """Remove empty directories left inside Toolkit-owned roots; foreign files keep dirs."""
    roots = []
    skills_root = (Path(home) / agent["skills_dir"]).absolute()
    roots.append((skills_root, False))
    for extra in EXTRAS_DIRS:
        roots.append(((Path(home) / extra).absolute(), True))
    if agent.get("subagents_dir"):
        roots.append(((Path(home) / agent["subagents_dir"]).absolute(), False))
    candidates = set()
    for relative in removed_paths:
        path = (Path(home) / relative).absolute()
        parent = path.parent
        for root, include_root in roots:
            if parent == root or parent.is_relative_to(root):
                while parent.is_relative_to(root) and (parent != root or include_root):
                    candidates.add(parent)
                    if parent == root:
                        break
                    parent = parent.parent
                break
    for directory in sorted(candidates, key=lambda p: len(p.parts), reverse=True):
        try:
            directory.rmdir()
        except OSError:
            pass


@contextmanager
def install_lock(home, agent):
    lock = state_path(home, agent).parent / "install.lock"
    no_links(lock)
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise ToolkitError(f"Another install or stale lock exists: {lock}; inspect the recorded PID before removing it") from exc
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(str(os.getpid()))
        yield
    finally:
        lock.unlink()


def read_state(home, agent):
    path = state_path(home, agent)
    if not path.exists() and agent["skills_dir"] != agent.get("_default_skills_dir", agent["skills_dir"]):
        legacy = inside(home, f".local/share/1c-agent-toolkit/{agent['id']}/manifest.json")
        if legacy.exists():
            candidate = read_json(legacy)
            prefix = agent["skills_dir"] + "/"
            files = candidate.get("files") if isinstance(candidate, dict) else None
            if isinstance(files, dict) and files and all(name.startswith(prefix) or
                    any(name.startswith(root + "/") for root in EXTRAS_DIRS) for name in files):
                path = legacy
    if not path.exists():
        return {"schema_version": 1, "agent": agent["id"], "files": {}}
    result = read_json(path)
    if result.get("schema_version") != 1 or result.get("agent") != agent["id"] or not isinstance(result.get("files"), dict):
        raise ToolkitError("Invalid ownership manifest; refusing changes")
    roots = [agent["skills_dir"] + "/"]
    if agent.get("subagents_dir"):
        roots.append(agent["subagents_dir"] + "/1c-toolkit-")
    extras = result.get("extras", [])
    if not isinstance(extras, list) or any(not isinstance(e, str) or e not in EXTRAS_DIRS for e in extras):
        raise ToolkitError("Invalid ownership manifest extras")
    roots.extend(extra + "/" for extra in extras)
    catalog_ids = {x["id"] for x in catalog()}
    for relative, info in result["files"].items():
        inside(home, relative)
        if not any(relative.startswith(prefix) for prefix in roots):
            raise ToolkitError("Ownership manifest path outside adapter roots")
        if relative.startswith(agent["skills_dir"] + "/"):
            skill_id = relative[len(agent["skills_dir"]) + 1:].split("/", 1)[0]
            if skill_id not in catalog_ids:
                raise ToolkitError("Ownership manifest references a skill outside the audited catalog")
        if not isinstance(info, dict) or not re.fullmatch(r"[a-f0-9]{64}", info.get("sha256", "")):
            raise ToolkitError("Invalid ownership hash")
    return result


def apply_files(home, agent, desired, state, args, remove=False):
    """Preflight ALL conflicts. Roll back bytes and ownership on any failure."""
    manifest = state_path(home, agent)
    original = {}
    changes = {}
    new_state = json.loads(json.dumps(state))
    for relative, data in desired.items():
        dest = inside(home, relative)
        if dest.exists() and not dest.is_file():
            raise ToolkitError(f"Expected a regular file: {relative}")
        current = dest.read_bytes() if dest.exists() else None
        owned = state["files"].get(relative)
        if current is not None and (not owned or sha(current) != owned["sha256"]):
            if not args.replace_local:
                raise ToolkitError(f"User file or local modification: {relative}; use --replace-local only after review")
        if data is None:
            new_state["files"].pop(relative, None)
        else:
            new_state["files"][relative] = {"sha256": sha(data)}
        if current != data:
            original[relative] = current
            changes[relative] = data
    if not remove:
        new_state.update(version=VERSION, component=component_lock()["commit"],
                         skills=sorted(set(state.get("skills", [])) | set(args.skill or [])),
                         profile=args.profile,
                         runtime=getattr(args, "runtime", state.get("runtime")),
                         scope=getattr(args, "scope", state.get("scope", "user")),
                         roctup_checkout=str(args.roctup_skills.resolve()) if getattr(args, "roctup_skills", None) else state.get("roctup_checkout"))
    else:
        new_state["skills"] = []
        new_state["extras"] = []
    new_manifest = json_bytes(new_state)
    old_manifest = manifest.read_bytes() if manifest.exists() else None
    if changes or new_manifest != old_manifest:
        original[str(manifest.relative_to(home)).replace("\\", "/")] = old_manifest
        changes[str(manifest.relative_to(home)).replace("\\", "/")] = new_manifest
    print(json.dumps({"action": "uninstall" if remove else "install", "agent": agent["id"],
                      "files_changed": list(changes), "dry_run": args.dry_run}, ensure_ascii=False, indent=2))
    if args.dry_run or not changes:
        return
    backup_root = manifest.parent / "backups"
    backup_root.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix="transaction-", dir=backup_root))
    # Keep originals for every transaction, including explicit conflict replacements.
    for relative, data in original.items():
        if data is not None:
            target = inside(backup, relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    applied = []
    try:
        for relative, data in changes.items():
            dest = inside(home, relative)
            if data is None:
                if dest.exists():
                    dest.unlink()
            else:
                atomic_write(dest, data)
            applied.append(relative)
    except BaseException:
        for relative in reversed(applied):
            previous = original[relative]
            dest = inside(home, relative)
            if previous is None:
                if dest.exists():
                    dest.unlink()
            else:
                atomic_write(dest, previous)
        raise
    if remove:
        prune_empty_owned_dirs(home, agent, [r for r, data in changes.items() if data is None])
    print(f"Verified write transaction; original files saved in {backup}")


def check_runtime(args):
    runtime = getattr(args, "runtime", "python") or "python"
    if runtime == "auto":
        runtime = "python"
    if runtime not in RUNTIMES:
        raise ToolkitError("Unknown runtime: " + str(runtime) + "; allowed: " + ", ".join(RUNTIMES))
    if runtime == "powershell" and not (shutil.which("powershell") or shutil.which("pwsh")):
        raise ToolkitError("PowerShell runtime requested but neither powershell nor pwsh is available on this host")
    args.runtime = runtime
    return runtime


def build_tooling_extras(args):
    """Return (desired_files, owned_prefixes, note) for optional upstream tooling."""
    desired = {}
    prefixes = set()
    if not getattr(args, "hooks", False) and not getattr(args, "with_upstream_tools", False):
        return desired, prefixes, None
    if args.scope != "project":
        raise ToolkitError("--with-hooks and --with-upstream-tools require --scope project --project-dir")
    component = tooling_component()
    if component is None:
        raise ToolkitError("Dependency lock has no cc-1c-skills-tooling component")
    cache = fetch_source(args, component)
    license_data = inside(cache, component["license_path"]).read_bytes()
    files = {entry["path"]: entry for entry in component["files"]}
    note = None
    if getattr(args, "hooks", False):
        if args.agent == "claude-code":
            root = ".claude/hooks"
            for path in files:
                if not path.startswith("hooks/") or path.startswith(("hooks/opencode/", "hooks/test/")):
                    continue
                rel = root + "/" + path[len("hooks/"):]
                desired[rel] = inside(cache, path).read_bytes()
            prefixes.add(root)
            note = ("Claude Code hooks packaged in .claude/hooks. Merging hooks/hooks.json into project "
                    ".claude/settings.json is a manual stage-2 step; the installer does not edit user settings.")
        elif args.agent == "opencode":
            root = ".opencode/plugins/cc-1c-skills-hooks"
            for path in files:
                if path.startswith("hooks/opencode/"):
                    rel_path = path[len("hooks/opencode/"):]
                    target = root + "/" + rel_path
                elif path.startswith("hooks/") and path.endswith(".mjs") and not path.startswith("hooks/test/"):
                    rel_path = path[len("hooks/"):]
                    target = root + "/hooks/" + rel_path
                else:
                    continue
                desired[target] = inside(cache, path).read_bytes()
            prefixes.add(root)
            note = ("OpenCode plugin packaged in .opencode/plugins/cc-1c-skills-hooks; enablement wiring "
                    "into the development cycle is a stage-2 task.")
        else:
            raise ToolkitError("--with-hooks currently supports claude-code and opencode adapters")
    if getattr(args, "with_upstream_tools", False):
        root = ".1c-agent-toolkit/upstream"
        # Runtime switching is integrated into this installer (`update --runtime`);
        # upstream switch.py is not packaged as a non-working duplicate for the
        # pinned 052f5bb layout (upstream 84ea5e expects .claude/skills in its repo).
        mapping = {
            ".v8-project.example.json": root + "/v8-project.example.json",
            "requirements.txt": root + "/requirements.txt",
        }
        for path, target in mapping.items():
            if path not in files:
                raise ToolkitError("Tooling lock is missing " + path)
            desired[target] = inside(cache, path).read_bytes()
        for path in files:
            if path.startswith("docs/") and path.endswith(".md"):
                desired[root + "/docs/" + path[len("docs/"):]] = inside(cache, path).read_bytes()
        prefixes.add(root)
        note = (note + " " if note else "") + (
            "Upstream .v8-project example/guides/requirements packaged under .1c-agent-toolkit/upstream; "
            "runtime switching is integrated into `toolkit.py update --runtime` and the incompatible "
            "switch.py duplicate is intentionally not packaged.")
    for prefix in prefixes:
        provenance = json_bytes({
            "repository": component["repository"], "commit": component["commit"],
            "license": component["license"], "packaged_root": prefix,
            "changes": ["packaged as optional project extras; no upstream edits"],
            "scope": "stage-1 packaging; runtime integration belongs to stage 2",
        })
        desired[prefix + "/UPSTREAM-LICENSE"] = license_data
        desired[prefix + "/TOOLKIT-PROVENANCE.json"] = provenance
    return desired, prefixes, note


def install(args):
    agent = get_agent(args)
    runtime = check_runtime(args)
    selected = select_skills(args)
    component = component_lock()
    state = read_state(args.home, agent)
    if args.command == "update":
        extras = set(state.get("extras",[]))
        args.hooks = bool(getattr(args,"hooks",False) or extras.intersection(EXTRAS_DIRS[:2]))
        args.with_upstream_tools = bool(getattr(args,"with_upstream_tools",False) or EXTRAS_DIRS[2] in extras)
        args.team = args.team or any(p.startswith(str(agent.get("subagents_dir"))+"/1c-toolkit-") for p in state["files"])
    if args.command == "update" and not args.skill:
        if not state.get("skills"):
            raise ToolkitError("No previous selected skills recorded; install a profile first")
        args.skill = state["skills"]
        selected = select_skills(args)
    if args.command == "update" and not getattr(args, "roctup_skills", None) and state.get("roctup_checkout"):
        args.roctup_skills = Path(state["roctup_checkout"])
    args.skill = [x["id"] for x in selected]
    required_packages = sorted({package for skill in selected for package in skill.get("python_dependencies", [])})
    versions = {}
    for package in required_packages:
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    if args.dry_run:
        collisions = []
        for entry in selected:
            path = inside(args.home, f"{agent['skills_dir']}/{entry['id']}")
            if path.exists() and not any(name.startswith(f"{agent['skills_dir']}/{entry['id']}/") for name in state["files"]):
                collisions.append(str(path))
        if getattr(args, "hooks", False) and args.scope != "project":
            raise ToolkitError("--with-hooks requires --scope project --project-dir")
        if getattr(args, "with_upstream_tools", False) and args.scope != "project":
            raise ToolkitError("--with-upstream-tools requires --scope project --project-dir")
        print(json.dumps({"agent": agent["id"], "profile": args.profile,
                          "skills": [x["id"] for x in selected], "commit": component["commit"],
                          "destination": str(args.home / agent["skills_dir"]), "team": args.team,
                          "scope": getattr(args, "scope", "user"), "runtime": runtime,
                          "allow_capabilities": sorted(allowed_capabilities(args)),
                          "hooks": bool(getattr(args, "hooks", False)),
                          "upstream_tools": bool(getattr(args, "with_upstream_tools", False)),
                          "dry_run": True, "network": "none", "writes": "none",
                          "foreign_skill_directories": collisions,
                          "python_dependencies": versions,
                          "content_preflight": "not performed; source hashes and individual file conflicts checked during install"}, ensure_ascii=False, indent=2))
        if collisions and not args.replace_local:
            raise ToolkitError("Dry-run found foreign skill directories")
        return
    if any(version is None for version in versions.values()):
        raise ToolkitError("Missing upstream Python dependencies: " + ", ".join(name for name, version in versions.items() if version is None)
                           + "; install the dependencies listed in docs/install.md, then retry")
    cache = fetch_source(args, component)
    target = args.home / agent["skills_dir"]
    desired = {}
    for skill in selected:
        source = skill["path"].rstrip("/")
        if source + "/SKILL.md" not in {x["path"] for x in component["files"]}:
            raise ToolkitError(f"SKILL.md is not locked for {skill['id']}")
        if not inside(cache, source + "/SKILL.md").is_file():
            raise ToolkitError(f"Missing SKILL.md for {skill['id']}")
        skill_files = [entry for entry in component["files"] if entry["path"].startswith(source + "/")]
        relative_paths = {entry["path"][len(source) + 1:] for entry in skill_files}
        ps_relative_paths = {relative for relative in relative_paths if relative.endswith(".ps1")}
        for entry in skill_files:
            relative = entry["path"][len(source) + 1:]
            if runtime == "python" and relative.endswith(".ps1") and relative[:-4] + ".py" in relative_paths:
                continue
            if runtime == "powershell" and relative.endswith(".py") and relative[:-3] + ".ps1" in relative_paths:
                continue
            data = inside(cache, entry["path"]).read_bytes()
            from patches import apply_patch as apply_upstream_patch
            data = apply_upstream_patch(entry["path"], data)
            if relative.endswith(".md"):
                data = adapt_markdown(data, target, relative == "SKILL.md")
                if runtime == "powershell":
                    data = adapt_runtime(data.decode("utf-8"), runtime, agent["id"], ps_relative_paths).encode("utf-8")
            if relative == "SKILL.md" and skill["id"] == "db-list":
                head,sep,body = data.partition(b"\n---\n")
                if not sep:
                    raise ToolkitError("Missing db-list frontmatter")
                data = head+sep+b"\n**Security override**: inventory only. Never use /P, store credentials, edit registries or launch databases. Ignore conflicting examples below.\n"+body
            if relative == "SKILL.md" and (ROOT / "rules/onec-runtime.md").is_file():
                data += b"\n\n## Optional live 1C verification\nRead [runtime access rules](references/onec-runtime.md) before any live MCP call.\n"
            data, guard_files = inject_cli_policy(agent, skill, relative, data)
            desired[f"{agent['skills_dir']}/{skill['id']}/{relative}"] = data
            desired.update(guard_files)
        runtime_rules = ROOT / "rules/onec-runtime.md"
        if runtime_rules.is_file():
            desired[f"{agent['skills_dir']}/{skill['id']}/references/onec-runtime.md"] = runtime_rules.read_bytes()
        checkout = getattr(args, "roctup_skills", None)
        if checkout:
            from onec_runtime import skill_resources
            for resource, payload in skill_resources(checkout).items():
                desired[f"{agent['skills_dir']}/{skill['id']}/{resource}"] = payload
        license_data = inside(cache, component["license_path"]).read_bytes()
        desired[f"{agent['skills_dir']}/{skill['id']}/UPSTREAM-LICENSE"] = license_data
        desired[f"{agent['skills_dir']}/{skill['id']}/TOOLKIT-PROVENANCE.json"] = json_bytes({
            "repository": component["repository"], "commit": component["commit"],
            "license": component["license"], "source_path": source,
            "runtime": runtime,
            "changes": ["portable name/description frontmatter", "absolute installed script paths", "versioned corrective patches (see patches/manifest.json)", "optional runtime access instructions", "runtime CLI policy guard on live 1C entry points"],
            "patches": [item for entry in skill_files
                        if (item := __import__("patches").patch_provenance(entry["path"])) is not None],
            "roctup_reference_pack": bool(getattr(args, "roctup_skills", None))})
    if args.team:
        roles, note = role_files(agent, args.home)
        print(note)
        desired.update(roles)
    extra_files, extra_prefixes, extra_note = build_tooling_extras(args)
    if extra_note:
        print(extra_note)
    desired.update(extra_files)
    state.setdefault("files", {})
    new_extras = sorted(set(state.get("extras", [])) | set(extra_prefixes))
    state["extras"] = new_extras
    # Updating a selected skill (or a packaged extra) removes obsolete owned
    # files, but preserves other profiles and unknown user files.
    selected_prefixes = [f"{agent['skills_dir']}/{x['id']}/" for x in selected]
    selected_prefixes += [prefix + "/" for prefix in extra_prefixes]
    for relative in state["files"]:
        if relative not in desired and any(relative.startswith(prefix) for prefix in selected_prefixes):
            desired[relative] = None
    apply_files(args.home, agent, desired, state, args)
    verify(args)


def verify(args):
    agent = get_agent(args)
    state = read_state(args.home, agent)
    bad = []
    for relative, entry in state["files"].items():
        target = inside(args.home, relative)
        if not target.is_file() or sha(target.read_bytes()) != entry["sha256"]:
            bad.append(relative)
    if bad:
        raise ToolkitError("Installed file verification failed: " + ", ".join(bad))
    if not state["files"]:
        raise ToolkitError("No installed files recorded")
    print(json.dumps({"verified_files": len(state["files"]), "agent_discovery": "not-tested",
                      "platform_1c": "not-tested", "agent": agent["id"],
                      "runtime": state.get("runtime", "python"), "scope": state.get("scope", "user")}, indent=2))


def uninstall(args):
    agent = get_agent(args)
    state = read_state(args.home, agent)
    apply_files(args.home, agent, {p: None for p in state["files"]}, state, args, remove=True)


def list_catalog(args):
    selected = [x for x in catalog() if (not args.category or x["category"] == args.category)
                and (not args.tag or args.tag in x["tags"])
                and (args.agent == "auto" or args.agent in x["supported_agents"])]
    print(json.dumps(selected, ensure_ascii=False, indent=2))


def _first_version(executable, arguments):
    try:
        rc, out, err, timed_out = run_capture([executable, *arguments], timeout=15)
        if timed_out:
            return "timeout"
        if rc: return None
        lines = (out or err).strip().splitlines()
        return lines[0].strip() if lines else ("exit code %s" % rc if rc else None)
    except (OSError, subprocess.SubprocessError):
        return None


def _tool_status(names, version_arguments):
    for name in names:
        path = shutil.which(name)
        if path:
            version = _first_version(path,version_arguments)
            return {"available": bool(version and re.search(r"\d+\.\d+",version)), "path": path, "version":version}
    return {"available": False, "path": None, "version": None}


def find_1c():
    env_path = os.environ.get("V8PATH") or os.environ.get("V8_PATH")
    executables = []
    existing = shutil.which("1cv8")
    if existing:
        executables.append(existing)
    if env_path:
        for name in ("1cv8", "1cv8.exe"):
            candidate = Path(env_path) / name
            if candidate.is_file():
                executables.append(str(candidate))
    if os.name == "nt":
        roots = [Path(os.environ.get(key, "")) / "1cv8" for key in ("ProgramFiles", "ProgramFiles(x86)") if os.environ.get(key)]
    else:
        roots = [Path("/opt/1cv8")]
    for root in roots:
        if not root.is_dir():
            continue
        try:
            for candidate in sorted(root.glob("*/bin/1cv8*"), reverse=True):
                if candidate.is_file() and candidate.name.lower() in ("1cv8", "1cv8.exe"):
                    executables.append(str(candidate))
        except OSError:
            pass
    executables = sorted(set(executables))
    versions = []
    for path in executables:
        parts = Path(path).parts
        for part in reversed(parts[:-1]):
            if re.fullmatch(r"\d+(?:\.\d+)+", part):
                versions.append(part)
                break
    return {"available": bool(executables), "executables": executables,
            "versions": sorted(set(versions), reverse=True), "v8path_env": bool(env_path)}


def python_package_status(names):
    result = {}
    for package in names:
        try:
            result[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            result[package] = None
    return result


def playwright_status(args=None, agent=None):
    browser_dirs = playwright_browser_cache()
    package_paths = []
    scripts_dir = None
    if agent is not None and args is not None:
        scripts_dir = args.home / agent["skills_dir"] / "web-test/scripts"
        package_paths.append(scripts_dir / "node_modules/playwright/package.json")
    revision = expected_chromium_revision(scripts_dir) if scripts_dir and scripts_dir.is_dir() else None
    executables = chromium_executables(revision) if revision else chromium_executables()
    return {"package_installed": any(path.is_file() for path in package_paths),
            "package_path_checked": [str(path) for path in package_paths],
            "expected_chromium_revision": revision,
            "browsers_downloaded": bool(executables),
            "browser_cache": [str(path) for path in browser_dirs if path.exists()],
            "chromium_executables": [str(path) for path in executables]}


def security_report():
    """Report whether this host account can reach production bases directly.

    The check is diagnostic only: Python guards and JSON registries can be bypassed
    by an agent that has a shell and OS access. Only OS ACLs, network isolation and
    1C roles make the boundary.
    """
    current = Path.cwd().absolute()
    registry = None
    for _ in range(30):
        candidate = current / ".v8-project.json"
        if candidate.is_file():
            registry = candidate
            break
        parent = current.parent
        if parent == current:
            break
        current = parent
    report = {"registry": str(registry) if registry else None,
              "bases": [], "isolation": "unknown", "warnings": []}
    if registry is None:
        report["warnings"].append(
            "no .v8-project.json found: live CLI operations are denied by default and host isolation is unverified")
        return report
    try:
        data = read_json(registry)
    except ToolkitError as exc:
        report["isolation"] = "NOT_ISOLATED"
        report["warnings"].append(str(exc))
        return report
    databases = data.get("databases") if isinstance(data, dict) else None
    if not isinstance(databases, list):
        report["isolation"] = "NOT_ISOLATED"
        report["warnings"].append(".v8-project.json has no databases list")
        return report
    production_accessible = False
    production_unknown = False
    for entry in databases:
        if not isinstance(entry, dict):
            report["warnings"].append("registry contains a non-object database entry")
            continue
        item = {"id": entry.get("id"), "environment": entry.get("environment"),
                "confirmed_test_copy": entry.get("confirmed_test_copy"),
                "read_only": entry.get("read_only"),
                "read_only_identity": entry.get("read_only_identity")}
        if entry.get("path"):
            path = Path(str(entry["path"]))
            if not path.is_absolute():
                path = registry.parent / path
            item["path"] = str(path)
            try:
                item["path_accessible"] = path.exists() and os.access(path, os.R_OK)
            except OSError:
                item["path_accessible"] = False
        if entry.get("server"):
            item["server_reachable_from_agent"] = "unknown"
        report["bases"].append(item)
        if entry.get("environment") == "production":
            if item.get("path_accessible") is True:
                production_accessible = True
            elif entry.get("server"):
                production_unknown = True
    if production_accessible:
        report["isolation"] = "NOT_ISOLATED"
        report["warnings"].append(
            "production base path is accessible to this OS account; CLI guard/JSON/hooks are not a boundary. "
            "Restrict OS ACL/network/1C roles or use the isolated SSH MCP gateway")
    elif production_unknown:
        report["isolation"] = "NOT_ISOLATED"
        report["warnings"].append(
            "production server base is configured; direct network reachability from this agent host is unverified. "
            "Prove network isolation before allowing an agent shell on this host")
    else:
        report["isolation"] = "no-accessible-production-base"
    return report


def _npm_status():
    tooling = find_node_tooling()
    if tooling["node"] and tooling["npm_cli"]:
        version = _first_version(tooling["node"], [tooling["npm_cli"], "--version"])
        return {"available": bool(version and re.search(r"\d+\.\d+",version)), "path": tooling["npm_cli"], "version": version,
                "mode": "node-cli", "shim": tooling["npm_path"],
                "shim_accessible": bool(tooling["npm_path"])}
    status = _tool_status(["npm", "npm.cmd"], ["--version"])
    status["mode"] = "shim" if status.get("available") else "missing"
    return status


def system_report(args=None, agent=None, selected=None):
    node_names = ["node", "node.exe"]
    report = {
        "os": platform.system(),
        "python": {"available": True, "version": platform.python_version(), "executable": sys.executable},
        "powershell": _tool_status(["pwsh", "powershell", "powershell.exe"],
                                   ["-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"]),
        "node": _tool_status(node_names, ["--version"]),
        "npm": _npm_status(),
        "git": _tool_status(["git"], ["--version"]),
        "platform_1c": find_1c(),
        "playwright": playwright_status(args, agent),
        "python_packages": python_package_status(["lxml", "Pillow", "psutil"]),
    }
    if selected is not None:
        packages = sorted({package for skill in selected for package in skill.get("python_dependencies", [])})
        needs_node = any("node" in " ".join(skill.get("runtime_dependencies", [])).lower() for skill in selected)
        caps = sorted({cap for skill in selected for cap in skill.get("capabilities", [])})
        pkg_status = python_package_status(packages)
        missing = [package for package, version in pkg_status.items() if version is None]
        playwright_required = any(skill["id"] == "web-test" for skill in selected)
        playwright_ready = bool(report["playwright"].get("package_installed") and report["playwright"].get("browsers_downloaded"))
        report["selection"] = {
            "skills": [skill["id"] for skill in selected],
            "required_capabilities": caps,
            "python_packages": pkg_status,
            "missing_python_packages": missing,
            "node_required": needs_node,
            "node_available": report["node"]["available"],
            "playwright_required": playwright_required,
            "playwright_ready": playwright_ready,
            "platform_1c_required": bool(caps),
            "platform_1c_available": report["platform_1c"]["available"],
            "status": "missing-dependencies" if (missing or (needs_node and not report["node"]["available"])
                                                  or (playwright_required and not playwright_ready)
                                                  or (bool(caps) and not report["platform_1c"]["available"])) else "ready",
        }
    return report


def diagnose(args):
    agent = None
    selected = None
    selection_error = None
    try:
        agent = get_agent(args) if args.agent != "auto" or args.profile != "developer" or args.skill else None
        if args.profile != "developer" or args.skill or args.agent != "auto":
            selected = select_skills(args)
    except ToolkitError as exc:
        selection_error = str(exc)
    report = system_report(args, agent, selected)
    report["security"] = security_report()
    report.update(cwd=str(Path.cwd()), toolkit=VERSION, java=_tool_status(["java"],["-version"]),
                  agent_id=args.agent, hermes_profile=getattr(args,"hermes_profile",None),
                  skills_directory=str(args.home / agent["skills_dir"]) if agent else None,
                  computer_use="check native and deferred tools in active session",
                  bsl_ls="mcp.py check --probe auto required")
    if selection_error:
        report["selection_error"] = selection_error
    report["verification"] = "environment-diagnostics-only; no 1C or agent execution"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.strict and (selection_error or (selected is not None and report["selection"]["status"] != "ready")
                        or report["security"]["isolation"] == "NOT_ISOLATED"):
        return 1
    return 0


def pinned_python_versions():
    versions = dict(PINNED_PYTHON)
    path = ROOT / "requirements-upstream.txt"
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^([A-Za-z0-9_.-]+)==([^\s#]+)", line.strip())
            if match:
                versions[match.group(1)] = match.group(2)
    return versions


def _clean_playwright_partial():
    """Remove stale Playwright lock/partial browser dirs after a failed install."""
    removed = []
    for root in playwright_browser_cache():
        if not root.is_dir():
            continue
        lock = root / "__dirlock"
        if lock.exists():
            shutil.rmtree(lock, ignore_errors=True) if lock.is_dir() else lock.unlink(missing_ok=True)
            removed.append(str(lock))
        for directory in list(root.glob("chromium-*")) + list(root.glob("chromium_headless_shell-*")):
            if not directory.is_dir():
                continue
            exes = (list(directory.glob("chrome-win*/chrome.exe")) + list(directory.glob("chrome-linux*/chrome"))
                    + list(directory.glob("chrome-mac*/Chromium.app/Contents/MacOS/Chromium"))
                    + list(directory.glob("chrome-win*/headless_shell.exe"))
                    + list(directory.glob("chrome-linux*/headless_shell")))
            marker_ok = (directory / "INSTALLATION_COMPLETE").is_file()
            if not (marker_ok and any(p.is_file() for p in exes)):
                shutil.rmtree(directory, ignore_errors=True)
                removed.append(str(directory))
    return removed


def _parse_playwright_dry_run(text):
    """Extract the Chromium install location and download URL from --dry-run output."""
    blocks = re.findall(
        r"(?m)^([^\r\n]+)\r?\n\s+Install location:\s+([^\r\n]+)\r?\n\s+Download url:\s+(\S+)",
        text)
    for title, location, url in blocks:
        low = title.lower()
        if "headless" in low or "ffmpeg" in low or "winldd" in low:
            continue
        if "chrome for testing" in low or "chromium" in low:
            return location.strip(), url.strip()
    return None, None


def _install_chromium_fallback(node, cli, scripts):
    """Recover from a stalled Playwright extractor: download and unzip Chromium with stdlib."""
    rc, out, err, timed_out = run_capture([node, cli, "install", "--dry-run", "chromium"],
                                          cwd=scripts, timeout=90)
    text = (out + "\n" + err)
    location, url = _parse_playwright_dry_run(text)
    if not location or not url:
        raise ToolkitError("Playwright dry-run did not expose Chromium location/url: " + text[-600:])
    if not url.startswith("https://"):
        raise ToolkitError("Playwright Chromium URL is not HTTPS: " + url)
    target = Path(location)
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    download = target.parent / (".toolkit-chromium-" + str(os.getpid()) + ".zip")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response, open(download, "wb") as handle:
            shutil.copyfileobj(response, handle, length=1024 * 1024)
        if not zipfile.is_zipfile(download):
            raise ToolkitError("downloaded Chromium archive is not a valid zip")
        with zipfile.ZipFile(download) as archive:
            for member in archive.infolist():
                member_path = Path(member.filename)
                if member_path.is_absolute() or ".." in member_path.parts:
                    raise ToolkitError("unsafe path in Chromium archive: " + member.filename)
            archive.extractall(target)
    except (OSError, zipfile.BadZipFile) as exc:
        raise ToolkitError("manual Chromium download/extract failed: %s" % exc) from exc
    finally:
        try:
            download.unlink(missing_ok=True)
        except OSError:
            pass
    exes = (list(target.glob("chrome-win*/chrome.exe")) + list(target.glob("chrome-linux*/chrome"))
            + list(target.glob("chrome-mac*/Chromium.app/Contents/MacOS/Chromium")))
    if not any(p.is_file() for p in exes):
        raise ToolkitError("manual Chromium archive did not contain an executable in " + str(target))
    (target / "INSTALLATION_COMPLETE").write_text("", encoding="utf-8")
    return str(exes[0])


def install_deps(args):
    agent = get_agent(args)
    selected = select_skills(args)
    version_mode = pinned_python_versions()
    packages = sorted({package for skill in selected for package in skill.get("python_dependencies", [])})
    current = python_package_status(packages)
    node_project = None
    playwright_required = any(skill["id"] == "web-test" for skill in selected)
    if any("node" in " ".join(skill.get("runtime_dependencies", [])).lower() for skill in selected):
        node_project = str(args.home / agent["skills_dir"] / "web-test/scripts")
    tooling = find_node_tooling()
    plan = {
        "agent": agent["id"], "skills": [skill["id"] for skill in selected],
        "runtime": getattr(args, "runtime", "python"),
        "python_packages": [{"package": package, "pinned": version_mode.get(package),
                             "installed": current[package],
                             "install": current[package] is None} for package in packages],
        "node_project": node_project,
        "node_tooling": tooling,
        "playwright_required": playwright_required,
        "playwright": playwright_status(args, agent),
        "apply": bool(args.apply), "offline": bool(args.offline),
        "network_required": any(current[package] is None for package in packages) or bool(node_project),
    }
    print(json.dumps({"plan": plan}, ensure_ascii=False, indent=2))
    if not args.apply:
        return 0
    if args.offline:
        raise ToolkitError("--apply cannot be combined with --offline")
    for entry in plan["python_packages"]:
        if not entry["install"]:
            continue
        pinned = entry["pinned"]
        if not pinned:
            raise ToolkitError("No pinned version recorded for " + entry["package"])
        rc, out, err, timed_out = run_capture(
            [sys.executable, "-m", "pip", "install", f"{entry['package']}=={pinned}"], timeout=900)
        if timed_out or rc:
            raise ToolkitError(f"pip install failed for {entry['package']}: " + (err or out)[-600:])
    if node_project:
        scripts = Path(node_project)
        if not scripts.is_dir():
            raise ToolkitError("Install the web-test skill before installing its Node dependencies")
        if not tooling["node"]:
            raise ToolkitError("node is unavailable; install Node.js 18+ and retry")
        if not tooling["npm_cli"]:
            raise ToolkitError("npm CLI not found next to node; install npm without relying on a blocked .cmd shim")
        rc, out, err, timed_out = run_capture(
            [tooling["node"], tooling["npm_cli"], "ci"], cwd=scripts, timeout=900)
        if timed_out or rc:
            detail = (err or out)[-800:]
            raise ToolkitError(("npm ci timed out; " if timed_out else "npm ci failed: ") + detail)
        if playwright_required:
            cli = scripts / "node_modules/playwright/cli.js"
            if not cli.is_file():
                raise ToolkitError("Playwright CLI is missing after npm ci: " + str(cli))
            revision = expected_chromium_revision(scripts)
            if (chromium_executables(revision) if revision else chromium_executables()):
                # Idempotent repeat install: Chromium of the required revision is already usable.
                rc, out, err, timed_out, mode = 0, "", "", False, "already-installed"
            else:
                timeout = int(os.environ.get("TOOLKIT_PLAYWRIGHT_TIMEOUT", "180"))
                rc, out, err, timed_out = run_capture(
                    [tooling["node"], str(cli), "install", "chromium"], cwd=scripts, timeout=timeout)
                mode = "playwright-cli"
            if timed_out or rc:
                diagnostics = {
                    "reason": "timeout" if timed_out else f"exit code {rc}",
                    "timeout_seconds": timeout,
                    "output_tail": (out + "\n" + err)[-1200:],
                }
                removed = _clean_playwright_partial()
                diagnostics["removed_partial"] = removed
                try:
                    fallback_exe = _install_chromium_fallback(tooling["node"], str(cli), scripts)
                    mode = "fallback-stdlib-extract"
                    diagnostics["fallback_executable"] = fallback_exe
                except ToolkitError as exc:
                    raise ToolkitError("playwright install failed (%s); recovery failed: %s; diagnostics: %s"
                                       % (diagnostics["reason"], exc, json.dumps(diagnostics, ensure_ascii=False)[:900]))
                print(json.dumps({"playwright_recovery": diagnostics}, ensure_ascii=False, indent=2))
            if not (chromium_executables(revision) if revision else chromium_executables()):
                raise ToolkitError("Chromium executable not found after install; check browser cache permissions")
    print(json.dumps({"applied": True, "agent": agent["id"], "skills": plan["skills"]}, ensure_ascii=False, indent=2))
    return 0
def _prompt(question, default=None, choices=None):
    suffix = f" [{default}]" if default is not None else ""
    sys.stdout.write(f"{question}{suffix}: ")
    sys.stdout.flush()
    line = sys.stdin.readline()
    if not line:
        raise ToolkitError("Interactive input ended")
    value = line.strip() or (str(default) if default is not None else "")
    if choices and value not in choices:
        raise ToolkitError(f"Expected one of: {', '.join(choices)}")
    return value


def interactive(args):
    agents = sorted(load_agents().keys())
    profiles = sorted(read_json(ROOT / "catalog/profiles.json")["profiles"])
    default_agent = args.agent if args.agent in agents else "hermes"
    args.agent = _prompt("Agent", default_agent, agents)
    args.profile = _prompt("Profile", args.profile if args.profile in profiles else "developer", profiles)
    args.runtime = _prompt("Runtime", args.runtime if args.runtime in ("python", "powershell", "auto") else "python",
                           ["python", "powershell", "auto"])
    args.scope = _prompt("Scope", args.scope if args.scope in ("user", "project") else "user", ["user", "project"])
    if args.scope == "project":
        args.project_dir = Path(_prompt("Project directory", str(args.project_dir or Path.cwd())))
    target = _prompt("Explicit skills directory (empty = adapter default)", "")
    if target:
        args.skills_dir = Path(target)
    if args.agent == "hermes" and not target:
        profile = _prompt("Hermes profile (empty = HERMES_HOME/default resolution)", "")
        if profile:
            args.hermes_profile = profile
    entries = {x["id"]: x for x in catalog()}
    profile_skills = read_json(ROOT / "catalog/profiles.json")["profiles"][args.profile]["skills"]
    needed = sorted({cap for sid in profile_skills for cap in entries.get(sid, {}).get("capabilities", [])})
    allowed = allowed_capabilities(args)
    for capability in needed:
        answer = _prompt(f"Explicit opt-in for capability '{capability}' (y/N)", "n", ["y", "n", "Y", "N"])
        if answer.lower() == "y":
            allowed.add(capability)
    args.allow = sorted(allowed)


def main(argv=None):
    runtime_args = list(sys.argv[1:] if argv is None else argv)
    if runtime_args and runtime_args[0] == "debug":
        import debug_cycle
        return debug_cycle.main(runtime_args[1:])
    if runtime_args and runtime_args[0] == "knowledge":
        import knowledge
        return knowledge.main(runtime_args[1:])
    if runtime_args and runtime_args[0] == "task":
        import task_context
        return task_context.main(runtime_args[1:])
    if runtime_args and runtime_args[0] in ("context", "preflight"):
        from project_checks import main as checks_main
        return checks_main(runtime_args)
    if runtime_args and runtime_args[0] == "runtime":
        from onec_runtime import main as runtime_main
        return runtime_main(runtime_args[1:])
    p = argparse.ArgumentParser(description=__doc__, epilog="Also: task --help, knowledge --help, debug --help, runtime --help")
    p.add_argument("command", choices=["detect", "list", "fetch", "diagnose", "install", "update", "uninstall",
                                       "verify", "install-deps", "context", "preflight"])
    p.add_argument("--version", action="version", version=VERSION)
    p.add_argument("--agent", default="auto")
    p.add_argument("--profile", default="developer")
    p.add_argument("--skill", action="append")
    p.add_argument("--category")
    p.add_argument("--tag")
    p.add_argument("--home", type=Path, default=Path.home(), help="Agent user home; temporary home for isolated tests")
    p.add_argument("--project-dir", type=Path, help="Project root for --scope project")
    p.add_argument("--scope", choices=["user", "project"], default="user")
    p.add_argument("--hermes-profile", help="Hermes named profile (resolved under HERMES_HOME/platform Hermes root)")
    p.add_argument("--runtime", choices=["python", "powershell", "auto"], default="python")
    p.add_argument("--allow", action="append", default=[],
                   help="Explicit opt-in capability; repeatable or comma-separated: build,database,web-testing,admin")
    p.add_argument("--with-hooks", dest="hooks", action="store_true",
                   help="Package upstream hooks into project scope (claude-code/opencode)")
    p.add_argument("--with-upstream-tools", action="store_true",
                   help="Package upstream .v8-project example and guides into project scope")
    p.add_argument("--interactive", "-i", action="store_true", help="Prompt for agent, profile, runtime, scope and opt-ins")
    p.add_argument("--apply", action="store_true", help="Apply install-deps plan (default is dry-run)")
    p.add_argument("--strict", action="store_true", help="diagnose exits 1 on missing selection requirements")
    p.add_argument("--cache", type=Path, default=ROOT / ".toolkit/sources")
    p.add_argument("--skills-dir", type=Path, help="Explicit skill root inside --home")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--replace-local", action="store_true", help="Explicitly replace conflicting files, saving backups")
    p.add_argument("--experimental", action="store_true")
    p.add_argument("--team", action="store_true")
    p.add_argument("--roctup-skills", type=Path, help="Verified pinned ROCTUP checkout; optional GPL reference pack")
    args = p.parse_args(argv)
    try:
        args.cache = no_links(args.cache.absolute())
        if args.interactive:
            if args.command not in ("install", "update"):
                raise ToolkitError("--interactive is supported only for install/update")
            interactive(args)
        if args.scope == "project":
            if not args.project_dir:
                raise ToolkitError("--scope project requires --project-dir")
            project = no_links(args.project_dir.absolute())
            if not project.is_dir():
                raise ToolkitError("--project-dir must be an existing directory")
            args.home = project
            args.project_dir = project
        else:
            if args.project_dir:
                raise ToolkitError("--project-dir requires --scope project")
            args.home = no_links(args.home.absolute())
        if args.command == "detect":
            print(json.dumps({"os": platform.system(), "python": platform.python_version(),
                              "agents": detect(args.home)}, ensure_ascii=False, indent=2))
        elif args.command == "list":
            list_catalog(args)
        elif args.command == "fetch":
            if args.dry_run:
                print("Dry run: dependency lock inspected; no downloads or writes")
                lock_components()
            else:
                for component in lock_components():
                    fetch_source(args, component)
                print("Pinned dependency files verified")
        elif args.command == "diagnose":
            return diagnose(args)
        elif args.command == "install-deps":
            return install_deps(args)
        elif args.command in ("install", "update"):
            if args.dry_run:
                install(args)
            else:
                with install_lock(args.home, get_agent(args)):
                    install(args)
        elif args.command == "uninstall":
            if args.dry_run:
                uninstall(args)
            else:
                with install_lock(args.home, get_agent(args)):
                    uninstall(args)
        else:
            verify(args)
    except (ToolkitError, OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
