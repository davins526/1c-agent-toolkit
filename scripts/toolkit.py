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
import os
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
VERSION = "0.2.0-beta.1"
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
MAX_FILE = 8 * 1024 * 1024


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
    explicit = getattr(args, "skills_dir", None)
    if explicit:
        target = no_links(Path(explicit).absolute())
        if not target.is_relative_to(args.home):
            raise ToolkitError("--skills-dir must be inside --home so ownership stays confined")
        agent["skills_dir"] = target.relative_to(args.home).as_posix()
    elif agent["id"] == "hermes" and os.environ.get("HERMES_HOME"):
        target = no_links(Path(os.environ["HERMES_HOME"]).absolute() / "skills")
        if not target.is_relative_to(args.home):
            raise ToolkitError("HERMES_HOME is outside --home; choose a common --home explicitly")
        agent["skills_dir"] = target.relative_to(args.home).as_posix()
    if agent["id"] == "hermes" and os.environ.get("HERMES_HOME"):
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


def component_lock():
    lock = read_json(ROOT / "catalog/dependency-lock.json")
    components = lock["components"]
    if len(components) != 1:
        raise ToolkitError("This release expects one audited skills component")
    component = components[0]
    if not re.fullmatch(r"[0-9a-f]{40}", component["commit"]):
        raise ToolkitError("Dependency must use an immutable commit SHA")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", component["repository"]):
        raise ToolkitError("Invalid repository")
    for f in component["files"]:
        safe_relative(f["path"])
        if not re.fullmatch(r"[0-9a-f]{40}", f["git_blob_sha"]):
            raise ToolkitError("Invalid blob hash")
    if len({f["path"].casefold() for f in component["files"]}) != len(component["files"]):
        raise ToolkitError("Case-insensitive duplicate source paths")
    return component


def source_cache(args, component):
    return args.cache / component["id"] / component["commit"]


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
        raise ToolkitError(f"Offline source cache incomplete: {len(missing)} files missing")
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
    return inside(home, f".local/share/1c-agent-toolkit/{agent['id']}/manifest.json")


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
    if not path.exists():
        return {"schema_version": 1, "agent": agent["id"], "files": {}}
    result = read_json(path)
    if result.get("schema_version") != 1 or result.get("agent") != agent["id"] or not isinstance(result.get("files"), dict):
        raise ToolkitError("Invalid ownership manifest; refusing changes")
    roots = [agent["skills_dir"] + "/"]
    if agent.get("subagents_dir"):
        roots.append(agent["subagents_dir"] + "/1c-toolkit-")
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
                         roctup_checkout=str(args.roctup_skills.resolve()) if getattr(args, "roctup_skills", None) else state.get("roctup_checkout"))
    else:
        new_state["skills"] = []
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
    print(f"Verified write transaction; original files saved in {backup}")


def install(args):
    agent = get_agent(args)
    selected = select_skills(args)
    component = component_lock()
    state = read_state(args.home, agent)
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
        print(json.dumps({"agent": agent["id"], "profile": args.profile,
                          "skills": [x["id"] for x in selected], "commit": component["commit"],
                          "destination": str(args.home / agent["skills_dir"]), "team": args.team,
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
        for entry in component["files"]:
            if not entry["path"].startswith(source + "/"):
                continue
            relative = entry["path"][len(source) + 1:]
            data = inside(cache, entry["path"]).read_bytes()
            from patches import apply_patch as apply_upstream_patch
            data = apply_upstream_patch(entry["path"], data)
            if relative.endswith(".md"):
                data = adapt_markdown(data, target, relative == "SKILL.md")
            if relative == "SKILL.md" and (ROOT / "rules/onec-runtime.md").is_file():
                data += b"\n\n## Optional live 1C verification\nRead [runtime access rules](references/onec-runtime.md) before any live MCP call.\n"
            desired[f"{agent['skills_dir']}/{skill['id']}/{relative}"] = data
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
            "changes": ["portable name/description frontmatter", "absolute installed script paths", "versioned corrective patches (see patches/manifest.json)", "optional runtime access instructions"],
            "patches": [item for entry in component["files"] if entry["path"].startswith(source + "/")
                        if (item := __import__("patches").patch_provenance(entry["path"])) is not None],
            "roctup_reference_pack": bool(getattr(args, "roctup_skills", None))})
    if args.team:
        roles, note = role_files(agent, args.home)
        print(note)
        desired.update(roles)
    # Updating a selected skill removes its obsolete owned files, but preserves
    # other profiles and unknown user files. The shared preflight detects edits.
    selected_prefixes = [f"{agent['skills_dir']}/{x['id']}/" for x in selected]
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
                      "platform_1c": "not-tested", "agent": agent["id"]}, indent=2))


def uninstall(args):
    agent = get_agent(args)
    state = read_state(args.home, agent)
    apply_files(args.home, agent, {p: None for p in state["files"]}, state, args, remove=True)


def list_catalog(args):
    selected = [x for x in catalog() if (not args.category or x["category"] == args.category)
                and (not args.tag or args.tag in x["tags"])
                and (args.agent == "auto" or args.agent in x["supported_agents"])]
    print(json.dumps(selected, ensure_ascii=False, indent=2))


def main(argv=None):
    runtime_args = list(sys.argv[1:] if argv is None else argv)
    if runtime_args and runtime_args[0] == "runtime":
        from onec_runtime import main as runtime_main
        return runtime_main(runtime_args[1:])
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["detect", "list", "fetch", "install", "update", "uninstall", "verify"])
    p.add_argument("--version", action="version", version=VERSION)
    p.add_argument("--agent", default="auto")
    p.add_argument("--profile", default="developer")
    p.add_argument("--skill", action="append")
    p.add_argument("--category")
    p.add_argument("--tag")
    p.add_argument("--home", type=Path, default=Path.home(), help="Agent user home; temporary home for isolated tests")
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
        args.home = no_links(args.home.absolute())
        args.cache = no_links(args.cache.absolute())
        if args.command == "detect":
            print(json.dumps({"os": platform.system(), "python": platform.python_version(),
                              "agents": detect(args.home)}, ensure_ascii=False, indent=2))
        elif args.command == "list":
            list_catalog(args)
        elif args.command == "fetch":
            if args.dry_run:
                print("Dry run: dependency lock inspected; no downloads or writes")
                component_lock()
            else:
                fetch_source(args, component_lock())
                print("Pinned dependency files verified")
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
