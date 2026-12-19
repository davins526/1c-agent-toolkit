#!/usr/bin/env python3
"""Audit toolkit metadata; no 1C or agent runtime tests.
Baseline uses stdlib. --full requires PyYAML and jsonschema.
--cache audits downloaded source bytes against the immutable lock.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {".git", ".1c-toolkit", ".toolkit", ".venv", "venv", "__pycache__", "node_modules", "dist", "build"}
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
SEMVER = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?\Z")
REQUIRED = {"id", "name", "description", "category", "version", "tags", "status", "risk",
            "supported_agents", "platform_versions", "dependencies", "license", "origin",
            "source_url", "path", "testing"}
SECRETS = [
    ("GitHub token", r"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})"),
    ("API key", r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}\b"),
    ("AWS key", r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    ("private key", r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
]
FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})(.*)$")
LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*(<[^>\n]+>|[^\s)\n]+)(?:\s+['\"][^'\"]*['\"])?\s*\)")


def object_unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate JSON key: " + key)
        value[key] = item
    return value


CAPABILITY_IDS = {"build", "database", "web-testing", "admin"}


def safe_path(value):
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        return False
    path = PurePosixPath(value)
    if path.is_absolute() or any(x in {"", ".", ".."} for x in value.split("/")):
        return False
    return not any(x.endswith((".", " ")) or re.match(r"(?i)^(con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\.|$)", x) for x in path.parts)


def strings(value, nonempty=False):
    return isinstance(value, list) and (bool(value) or not nonempty) and all(isinstance(x, str) and x.strip() for x in value) and len(set(value)) == len(value)


class Audit:
    def __init__(self, root):
        self.root, self.errors, self.notes = root, [], []
        self.text, self.json = {}, {}
        self.yaml = None

    def fail(self, where, message):
        if isinstance(where, Path):
            try:
                where = where.relative_to(self.root)
            except ValueError:
                where = where.name
        self.errors.append(f"{where}: {message}")

    def required_json(self, path):
        result = self.json.get(self.root / path)
        if not isinstance(result, dict):
            self.fail(path, "required JSON object missing or invalid")
            return {}
        return result

    def read_files(self):
        count = 0
        for directory, dirs, files in os.walk(self.root, followlinks=False):
            base = Path(directory)
            kept = []
            for name in dirs:
                target = base / name
                if name in EXCLUDED:
                    continue
                if target.is_symlink() or (hasattr(target, "is_junction") and target.is_junction()):
                    self.fail(target, "linked directory is not audited")
                else:
                    kept.append(name)
            dirs[:] = kept
            for name in files:
                path = base / name
                count += 1
                if path.is_symlink():
                    self.fail(path, "linked file is not audited")
                    continue
                if path.suffix.lower() in {".cf", ".cfe", ".epf", ".erf", ".dt", ".1cd"}:
                    self.fail(path, "binary 1C artifact must not be published in source distribution")
                    continue
                try:
                    data = path.read_bytes()
                    if b"\0" in data:
                        continue
                    text = data.decode("utf-8-sig")
                except UnicodeDecodeError:
                    if path.suffix.lower() in {".json", ".md", ".yaml", ".yml", ".py", ".ps1", ".sh", ".bsl", ".toml"}:
                        self.fail(path, "text must be UTF-8")
                    continue
                except OSError as exc:
                    self.fail(path, f"cannot read ({exc.strerror})")
                    continue
                self.text[path] = text
                for label, pattern in SECRETS:
                    match = re.search(pattern, text)
                    if match:
                        line = text.count("\n", 0, match.start()) + 1
                        self.fail(path, f"possible {label} at line {line}; value omitted")
                if path.suffix.lower() == ".json":
                    try:
                        self.json[path] = json.loads(text, object_pairs_hook=object_unique)
                    except ValueError as exc:
                        self.fail(path, f"invalid JSON ({exc})")
        return count

    def markdown(self):
        for path, text in self.text.items():
            if path.suffix.lower() != ".md":
                continue
            opened, start = None, None
            for number, line in enumerate(text.splitlines(), 1):
                match = FENCE.match(line)
                if match:
                    fence, suffix = match.groups()
                    if opened is None:
                        opened, start = fence, number
                    elif fence[0] == opened[0] and len(fence) >= len(opened) and not suffix.strip():
                        opened = None
                    continue
                if opened:
                    continue
                prose = re.sub(r"(\x60+).*?\1", "", line)
                for match in LINK.finditer(prose):
                    raw = match.group(1).strip("<>")
                    try:
                        parsed = urlsplit(raw)
                    except ValueError:
                        self.fail(path, f"line {number}: invalid link URL")
                        continue
                    if parsed.scheme or parsed.netloc or not parsed.path:
                        continue
                    relative = unquote(parsed.path)
                    if "\\" in relative:
                        self.fail(path, f"line {number}: link uses backslashes")
                        continue
                    target = self.root / relative.lstrip("/") if relative.startswith("/") else path.parent / relative
                    try:
                        resolved = target.resolve()
                        if not resolved.is_relative_to(self.root):
                            self.fail(path, f"line {number}: local link escapes repository")
                        elif not resolved.exists():
                            self.fail(path, f"line {number}: missing local link {relative!r}")
                    except (ValueError, OSError):
                        self.fail(path, f"line {number}: invalid local link")
            if opened:
                self.fail(path, f"unclosed Markdown fence at line {start}")
        self.notes.append("Markdown: file targets and balanced fences checked; full grammar and remote URLs not checked.")

    def lock(self):
        components = self.required_json("catalog/dependency-lock.json").get("components")
        if not isinstance(components, list) or not components:
            self.fail("dependency-lock", "components must be nonempty list")
            return []
        valid, identifiers = [], set()
        for c in components:
            if not isinstance(c, dict) or not {"id", "repository", "commit", "license", "license_path", "skills_root", "files"} <= c.keys():
                self.fail("dependency-lock", "component fields missing")
                continue
            where = "dependency-lock " + str(c["id"])
            if not isinstance(c["id"], str) or not ID.fullmatch(c["id"]) or c["id"] in identifiers:
                self.fail(where, "invalid/duplicate component id")
                continue
            identifiers.add(c["id"])
            if not isinstance(c["repository"], str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", c["repository"]):
                self.fail(where, "invalid owner/repository")
            if not isinstance(c["commit"], str) or not SHA.fullmatch(c["commit"]):
                self.fail(where, "immutable 40-character commit required")
            for key in ("skills_root", "license_path"):
                if not safe_path(c[key]):
                    self.fail(where, "unsafe " + key)
            if not isinstance(c["license"], str) or not c["license"].strip():
                self.fail(where, "license missing")
            if not isinstance(c["files"], list) or not c["files"]:
                self.fail(where, "files must be nonempty list")
                continue
            paths = set()
            for f in c["files"]:
                if not isinstance(f, dict) or not {"path", "size", "git_blob_sha"} <= f.keys():
                    self.fail(where, "locked file fields missing")
                    continue
                if not safe_path(f["path"]):
                    self.fail(where, "unsafe source path")
                else:
                    folded = f["path"].casefold()
                    if folded in paths:
                        self.fail(where, "case-insensitive duplicate path")
                    paths.add(folded)
                if not isinstance(f["git_blob_sha"], str) or not SHA.fullmatch(f["git_blob_sha"]):
                    self.fail(where, "invalid Git blob SHA")
                if isinstance(f["size"], bool) or not isinstance(f["size"], int) or f["size"] < 0:
                    self.fail(where, "invalid file size")
            if isinstance(c["license_path"], str) and c["license_path"].casefold() not in paths:
                self.fail(where, "license must be in locked files")
            valid.append(c)
        self.notes.append(f"Lock: {len(valid)} components checked; hashes are Git blob hashes.")
        return valid

    def catalog(self, components):
        data = self.required_json("catalog/skills.json")
        if data.get("schema_version") != "1.0.0":
            self.fail("skills.json", "unsupported schema_version")
        skills = data.get("skills")
        if not isinstance(skills, list) or not skills:
            self.fail("skills.json", "skills must be nonempty list")
            return []
        agents = self.required_json("adapters/registry.json").get("agents", [])
        agent_ids = {a["id"] for a in agents if isinstance(a, dict) and isinstance(a.get("id"), str)}
        if len(agent_ids) != len(agents):
            self.fail("adapters/registry.json", "invalid/duplicate agent ids")
        statuses = {"VERIFIED", "DOCUMENTED", "FALLBACK", "UNSUPPORTED"}
        for a in agents:
            if not isinstance(a, dict):
                continue
            if not safe_path(a.get("skills_dir")):
                self.fail("adapters/registry.json", "unsafe skills_dir")
            if not safe_path(a.get("project_skills_dir")):
                self.fail("adapters/registry.json", "missing or unsafe project_skills_dir for " + str(a.get("id")))
            if set(a.get("scopes", [])) != {"user", "project"}:
                self.fail("adapters/registry.json", "scopes must document user and project for " + str(a.get("id")))
            if a.get("status") not in statuses:
                self.fail("adapters/registry.json", "invalid verification status for " + str(a.get("id")))
            if not isinstance(a.get("source_url"), str) or not a["source_url"].startswith("https://"):
                self.fail("adapters/registry.json", "source_url must be HTTPS for " + str(a.get("id")))
        formats = self.required_json("adapters/registry.json").get("formats", [])
        if not isinstance(formats, list) or not formats:
            self.fail("adapters/registry.json", "universal format must be documented in formats")
        else:
            for fmt in formats:
                if not isinstance(fmt, dict) or not safe_path(fmt.get("skills_dir")) or fmt.get("status") not in statuses:
                    self.fail("adapters/registry.json", "invalid format record")
                elif fmt.get("id") in agent_ids:
                    self.fail("adapters/registry.json", "format must not be listed as an agent platform")
        primary = [c for c in components if isinstance(c, dict) and c.get("id") == "cc-1c-skills"]
        if len(primary) != 1:
            self.fail("dependency-lock", "exactly one cc-1c-skills component required")
        locked_skill_ids = set()
        if len(primary) == 1 and isinstance(primary[0].get("skills_root"), str):
            prefix = primary[0]["skills_root"].rstrip("/") + "/"
            for f in primary[0].get("files", []):
                if isinstance(f, dict) and isinstance(f.get("path"), str) and f["path"].startswith(prefix):
                    rest = f["path"][len(prefix):]
                    if "/" in rest:
                        locked_skill_ids.add(rest.split("/", 1)[0])
        locked = {f["path"] for c in components for f in c["files"] if isinstance(f, dict) and isinstance(f.get("path"), str)}
        valid, ids = [], set()
        for s in skills:
            if not isinstance(s, dict) or not REQUIRED <= s.keys():
                self.fail("skills.json", "skill record fields missing")
                continue
            identifier = s["id"]
            if not isinstance(identifier, str) or not ID.fullmatch(identifier) or len(identifier) > 64:
                self.fail("skills.json", "invalid skill id")
                continue
            if identifier in ids:
                self.fail(identifier, "duplicate skill id")
            ids.add(identifier)
            for key in ("name", "description", "category", "version", "risk", "license", "origin", "source_url"):
                if not isinstance(s[key], str) or not s[key].strip():
                    self.fail(identifier, key + " must be a nonempty string")
            if not isinstance(s["category"], str) or not ID.fullmatch(s["category"]):
                self.fail(identifier, "invalid category")
            if not isinstance(s["version"], str) or not SEMVER.fullmatch(s["version"]):
                self.fail(identifier, "semantic version required")
            if not isinstance(s["status"], str) or s["status"] not in {"stable", "beta", "experimental", "planned", "deprecated"}:
                self.fail(identifier, "invalid readiness status")
            for key in ("tags", "supported_agents", "platform_versions", "dependencies"):
                if not strings(s[key], key in {"supported_agents", "platform_versions"}):
                    self.fail(identifier, key + " must contain unique nonempty strings")
            if "python_dependencies" in s and not strings(s["python_dependencies"]):
                self.fail(identifier, "python_dependencies must contain unique nonempty strings")
            if "runtime_dependencies" in s and not strings(s["runtime_dependencies"]):
                self.fail(identifier, "runtime_dependencies must contain unique nonempty strings")
            capabilities = s.get("capabilities", [])
            if not strings(capabilities) or set(capabilities) - CAPABILITY_IDS:
                self.fail(identifier, "invalid capabilities")
            if s.get("risk") not in {"read-only", "source-change", "live-runtime", "network"}:
                self.fail(identifier, "invalid risk classification")
            if strings(s["supported_agents"]) and set(s["supported_agents"]) - agent_ids:
                self.fail(identifier, "unknown supported agent")
            if not safe_path(s["path"]):
                self.fail(identifier, "unsafe skill path")
            elif PurePosixPath(s["path"]).name != identifier:
                self.fail(identifier, "directory must equal skill id")
            elif isinstance(s["origin"], str) and s["origin"] in {"upstream", "adapted-upstream"} and s["path"] + "/SKILL.md" not in locked:
                self.fail(identifier, "upstream SKILL.md not in dependency lock")
            if not isinstance(s["source_url"], str) or not s["source_url"].startswith("https://"):
                self.fail(identifier, "source_url must use HTTPS")
            if isinstance(s["description"], str) and len(s["description"]) > 1024:
                self.fail(identifier, "description exceeds Agent Skills limit")
            t = s["testing"]
            if not isinstance(t, dict) or not all(isinstance(t.get(k), str) and t[k].strip() for k in ("static", "runtime")):
                self.fail(identifier, "separate static/runtime test status required")
            elif s["status"] == "stable" and t["runtime"] in {"not-tested", "not-run", "untested"}:
                self.fail(identifier, "stable cannot have untested runtime")
            valid.append(s)
        graph = {}
        for s in valid:
            if strings(s["dependencies"]):
                graph[s["id"]] = s["dependencies"]
                for dep in s["dependencies"]:
                    if dep not in ids:
                        self.fail(s["id"], "unknown dependency " + dep)
        done, active = set(), set()
        def visit(key):
            if key in active:
                self.fail(key, "dependency cycle")
                return
            if key in done:
                return
            active.add(key)
            for dep in graph.get(key, []):
                visit(dep)
            active.remove(key)
            done.add(key)
        for key in graph:
            visit(key)
        profiles = self.required_json("catalog/profiles.json").get("profiles")
        if not isinstance(profiles, dict) or not profiles:
            self.fail("profiles.json", "profiles must be nonempty object")
        else:
            for key, profile in profiles.items():
                if not isinstance(profile, dict) or not strings(profile.get("skills"), True):
                    self.fail("profiles.json " + key, "skills must contain unique identifiers")
                elif set(profile["skills"]) - ids:
                    self.fail("profiles.json " + key, "unknown skill")
        if locked_skill_ids != ids:
            missing = sorted(locked_skill_ids - ids)
            extra = sorted(ids - locked_skill_ids)
            self.fail("skills.json", f"catalog/lock ID mismatch; missing={missing}; extra={extra}")
        self.notes.append(f"Catalog: {len(valid)} records checked; lock/catalog ID sets match ({len(locked_skill_ids)} skills). Adapter list does not prove agent execution.")
        return valid

    def frontmatter(self, path, text, expected):
        text = text.replace("\r\n", "\n")
        closing = re.search(r"(?m)^---[ \t]*$", text[4:]) if text.startswith("---\n") else None
        if not closing:
            self.fail(path, "SKILL.md requires closed YAML frontmatter")
            return
        header, body = text[4:][:closing.start()], text[4:][closing.end():]
        if not body.lstrip("- \r\n"):
            self.fail(path, "empty skill body")
        if self.yaml:
            try:
                meta = self.yaml.safe_load(header)
            except self.yaml.YAMLError:
                self.fail(path, "invalid frontmatter YAML")
                return
        else:
            meta = {}
            for key in ("name", "description"):
                match = re.search(rf"(?m)^{key}:\s*(.+)$", header)
                if match:
                    meta[key] = match.group(1).strip().strip("'\"")
        if not isinstance(meta, dict):
            self.fail(path, "frontmatter must be mapping")
            return
        name, desc = meta.get("name"), meta.get("description")
        if not isinstance(name, str) or not ID.fullmatch(name) or len(name) > 64 or name != expected:
            self.fail(path, "frontmatter name invalid or differs from directory/catalog id")
        if not isinstance(desc, str) or not desc.strip() or len(desc) > 1024:
            self.fail(path, "frontmatter description invalid")

    def cache(self, parent, components, skills):
        wanted = {s["path"] + "/SKILL.md": s["id"] for s in skills if safe_path(s["path"])}
        checked, bodies = 0, set()
        for c in components:
            if not isinstance(c["commit"], str) or not SHA.fullmatch(c["commit"]):
                continue
            location = parent / c["id"] / c["commit"]
            for f in c["files"]:
                if not isinstance(f, dict) or not {"path", "size", "git_blob_sha"} <= f.keys() or not safe_path(f["path"]):
                    continue
                path = location.joinpath(*PurePosixPath(f["path"]).parts)
                try:
                    resolved = path.resolve()
                    if path.is_symlink() or not resolved.is_relative_to(parent.resolve()):
                        self.fail(path, "cache path outside expected root")
                        continue
                    data = path.read_bytes()
                except OSError as exc:
                    self.fail(path, f"locked cache file unavailable ({exc.strerror})")
                    continue
                blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
                if len(data) != f["size"] or blob != f["git_blob_sha"]:
                    self.fail(path, "source size/Git blob hash mismatch")
                    continue
                checked += 1
                if f["path"] in wanted:
                    try:
                        text = data.decode("utf-8-sig")
                        self.frontmatter(path, text, wanted[f["path"]])
                        body = text.replace("\r\n", "\n").split("\n---", 1)[-1].strip()
                        signature = hashlib.sha256(body.encode()).hexdigest()
                        if signature in bodies:
                            self.fail(path, "duplicate skill instruction body")
                        bodies.add(signature)
                    except UnicodeDecodeError:
                        self.fail(path, "SKILL.md is not UTF-8")
        self.notes.append(f"Cache: {checked} files matched locked Git blobs.")

    def full(self):
        try:
            import yaml
            import jsonschema
        except ImportError as exc:
            self.fail("--full", f"missing {exc.name}; install requirements-dev.txt")
            return
        self.yaml = yaml
        for path, text in self.text.items():
            if path.suffix.lower() in {".yaml", ".yml"}:
                try:
                    yaml.safe_load(text)
                except yaml.YAMLError:
                    self.fail(path, "invalid YAML syntax")
        schema, catalog = self.required_json("schemas/skills.schema.json"), self.required_json("catalog/skills.json")
        try:
            jsonschema.Draft202012Validator.check_schema(schema)
            checker = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
            for error in checker.iter_errors(catalog):
                pointer = "/".join(map(str, error.absolute_path)) or "/"
                self.fail("skills.json", f"JSON Schema {pointer}: {error.message}")
        except jsonschema.SchemaError as exc:
            self.fail("skills.schema.json", "invalid schema: " + exc.message)
        for example_name, schema_name in (("examples/acceptance/criteria.json", "schemas/acceptance-criteria.schema.json"),
                                          ("examples/acceptance/results.json", "schemas/acceptance-results.schema.json")):
            example_schema, example = self.required_json(schema_name), self.required_json(example_name)
            try:
                jsonschema.Draft202012Validator.check_schema(example_schema)
                checker = jsonschema.Draft202012Validator(example_schema)
                for error in checker.iter_errors(example):
                    pointer = "/".join(map(str, error.absolute_path)) or "/"
                    self.fail(example_name, f"JSON Schema {pointer}: {error.message}")
            except jsonschema.SchemaError as exc:
                self.fail(schema_name, "invalid schema: " + exc.message)
        self.notes.append("Full mode: PyYAML syntax and Draft 2020-12 JSON Schema checks executed.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--cache", type=Path, help="Source cache parent, normally .toolkit/sources")
    args = parser.parse_args(argv)
    if not args.root.is_dir():
        print("ERROR: repository root missing", file=sys.stderr)
        return 1
    audit = Audit(args.root.resolve())
    count = audit.read_files()
    if args.full:
        audit.full()
    audit.markdown()
    components = audit.lock()
    skills = audit.catalog(components)
    for path, text in audit.text.items():
        if path.name == "SKILL.md":
            audit.frontmatter(path, text, path.parent.name)
    if args.cache:
        audit.cache(args.cache.resolve(), components, skills)
    else:
        audit.notes.append("Upstream cached bytes/frontmatter not checked; use --cache after audited fetch.")
    for name in ("LICENSE", "NOTICE"):
        path = audit.root / name
        if not path.is_file() or path.stat().st_size == 0:
            audit.fail(name, "license/notice missing or empty")
    for note in audit.notes:
        print("CHECK: " + note)
    for error in audit.errors:
        print("ERROR: " + error, file=sys.stderr)
    print(f"Validated {count} owned files; {len(audit.errors)} error(s). No 1C or agent runtime tests executed.")
    return 1 if audit.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
