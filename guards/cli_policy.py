"""Runtime CLI policy guard for live 1C operations (deny by default).

Installed by 1C Agent Toolkit into every skill that can touch a live 1C infobase.
This check is defense in depth, not a security boundary: the real boundary is
OS ACLs, network segmentation and 1C role permissions around the agent account.
"""
from __future__ import annotations

import json
import os
import sys
from urllib.parse import urlsplit

PRODUCTION = "production"
READ_SCRIPTS = {"db-dump-xml", "db-dump-cf", "db-dump-dt", "epf-dump", "erf-dump"}
EXEC_SCRIPTS = {"db-run"}
WRITE_SCRIPTS = {"db-create", "db-load-cf", "db-load-dt", "db-load-git", "db-load-xml",
                 "db-update", "web-publish", "db-cfe-admin", "db-repo"}
TEMP_BUILD = {"epf-build", "erf-build"}
NO_SECURE_CMDLINE = {"db-create", "web-publish"}
DANGEROUS_V8_KEYS = {"/f", "/s", "/n", "/p", "/url", "/execute", "/c", "/out", "/uc",
                     "createinfobase", "designer", "enterprise", "/dumpib", "/restoreib",
                     "configurationrepositorycreate", "configurationrepositorybindcfg",
                     "configurationrepositorylock", "configurationrepositorycommit",
                     "configurationrepositoryupdatecfg"}
CAPABILITY = {"db-cfe-admin": "admin", "db-repo": "admin", "web-publish": "admin",
              "web-test": "web-testing", "epf-build": "build", "epf-dump": "build",
              "erf-build": "build", "erf-dump": "build"}


class PolicyDenied(ValueError):
    pass


def _norm(value):
    return str(value).strip().lower()


def _parse_args(argv):
    args, positional = {}, []
    tokens = [str(x) for x in argv]
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.startswith("-") and tok not in ("-", "--"):
            raw = tok.lstrip("-")
            if ":" in raw and "=" not in raw and not raw.lower().startswith(("infobase", "additional", "username", "password")):
                raw, val = raw.split(":", 1)
                args[_norm(raw)] = val
                i += 1
                continue
            if "=" in raw:
                key, val = raw.split("=", 1)
                args[_norm(key)] = val
                i += 1
                continue
            key = _norm(raw)
            if i + 1 < len(tokens) and not (tokens[i + 1].startswith("-") and tokens[i + 1] not in ("-", "--")):
                args[key] = tokens[i + 1]
                i += 2
            else:
                args[key] = True
                i += 1
        else:
            positional.append(tok)
            i += 1
    return args, positional


def _find_project(cwd=None):
    current = os.path.abspath(cwd or os.getcwd())
    for _ in range(30):
        candidate = os.path.join(current, ".v8-project.json")
        if os.path.isfile(candidate):
            return current, candidate
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return None, None


def _windows_long_path(absolute):
    """Expand DOS aliases independently of realpath, even for a future db-create leaf."""
    import ctypes
    import stat
    from pathlib import Path

    current = Path(absolute)
    if any(part.endswith((" ", ".")) for part in current.parts[1:]):
        raise PolicyDenied("ambiguous target path")
    suffix = []
    existing = None
    for part in (current, *current.parents):
        try:
            attrs = part.lstat().st_file_attributes
        except FileNotFoundError:
            if existing is not None:
                raise PolicyDenied("cannot verify target parent")
            suffix.append(part.name)
            continue
        except OSError as exc:
            raise PolicyDenied("cannot verify target path") from exc
        if attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise PolicyDenied("linked InfoBasePath is denied")
        if existing is None:
            existing = part
    if existing is None:
        raise PolicyDenied("cannot verify target root")
    if "~" not in str(existing):
        return absolute
    buffer = ctypes.create_unicode_buffer(32768)
    size = ctypes.windll.kernel32.GetLongPathNameW(str(existing), buffer, len(buffer))
    if not 0 < size < len(buffer):
        raise PolicyDenied("cannot expand Windows short path")
    return os.path.join(buffer.value, *reversed(suffix))


def _canonical(path, root):
    raw = str(path)
    if raw.startswith("~") or any(ch in raw for ch in ("$","%")) or ".." in raw.replace(chr(92),"/").split("/"):
        raise PolicyDenied("ambiguous target path")
    if not os.path.isabs(raw):
        raw = os.path.join(root, raw)
    absolute = os.path.abspath(raw)
    if os.name == "nt":
        absolute = _windows_long_path(absolute)
    real = os.path.realpath(absolute)
    return os.path.normcase(os.path.normpath(absolute)), os.path.normcase(os.path.normpath(real)), os.path.normcase(absolute) != os.path.normcase(real)


def _url_key(value):
    try:
        parsed = urlsplit(str(value).strip())
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    path = parsed.path.rstrip("/") or "/"
    return (parsed.scheme.lower(), parsed.netloc.lower(), path.lower())


def _load_registry(project_root, project_file):
    try:
        with open(project_file, encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        raise PolicyDenied("cannot read .v8-project.json policy registry: %s" % exc)
    if not isinstance(data, dict) or not isinstance(data.get("databases"), list):
        raise PolicyDenied(".v8-project.json must contain a databases list")
    seen = set()
    for entry in data["databases"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"].strip():
            raise PolicyDenied("every database needs a non-empty id")
        if entry["id"].lower() in seen:
            raise PolicyDenied("duplicate database id in registry: " + entry["id"])
        seen.add(entry["id"].lower())
        if entry.get("environment") not in ("test", "production"):
            raise PolicyDenied("database %r needs explicit environment test|production" % entry["id"])
        for flag in ("confirmed_test_copy", "read_only", "read_only_identity", "allow_query",
                     "allow_code", "allow_write", "secureCommandLine"):
            if flag in entry and not isinstance(entry[flag], bool):
                raise PolicyDenied("database %r flag %s must be boolean" % (entry["id"], flag))
        caps = entry.get("allowed_capabilities")
        if caps is not None and (not isinstance(caps, list) or any(not isinstance(c, str) for c in caps)):
            raise PolicyDenied("database %r allowed_capabilities must be a list of strings" % entry["id"])
        ops = entry.get("allowed_operations")
        if ops is not None and (not isinstance(ops, list) or any(not isinstance(o, str) for o in ops)):
            raise PolicyDenied("database %r allowed_operations must be a list of strings" % entry["id"])
    for key in ("v8args", "ibcmdargs"):
        if data.get(key):
            raise PolicyDenied("project %s are denied by CLI policy; remove launch overrides" % key)
    return data


def _match_database(data, project_root, args):
    path_arg = args.get("infobasepath")
    server = args.get("infobaseserver")
    ref = args.get("infobaseref")
    url_arg = args.get("url") or args.get("weburl")
    matches = []
    if path_arg is not None and not isinstance(path_arg, bool):
        wanted_abs, wanted_real, linked = _canonical(path_arg, project_root)
        if linked:
            raise PolicyDenied("linked InfoBasePath is denied: " + str(path_arg))
        for entry in data["databases"]:
            if entry.get("path"):
                eabs, ereal, elinked = _canonical(entry["path"], project_root)
                if elinked:
                    raise PolicyDenied("registry path is linked and denied: " + entry["id"])
                if ereal == wanted_real:
                    matches.append(entry)
    elif server or ref:
        if not server or not ref or isinstance(server, bool) or isinstance(ref, bool):
            raise PolicyDenied("both InfoBaseServer and InfoBaseRef are required")
        for entry in data["databases"]:
            if (_norm(entry.get("server", "")) == _norm(server)
                    and _norm(entry.get("ref", "")) == _norm(ref)):
                matches.append(entry)
    elif url_arg is not None and not isinstance(url_arg, bool):
        key = _url_key(url_arg)
        if key is None:
            raise PolicyDenied("invalid target URL")
        for entry in data["databases"]:
            if entry.get("webUrl") and _url_key(entry["webUrl"]) == key:
                matches.append(entry)
    else:
        return None
    if len(matches) != 1:
        if not matches:
            raise PolicyDenied("target base is not registered in .v8-project.json")
        raise PolicyDenied("target base matches multiple registry entries")
    return matches[0]


def _operation(script, args):
    name = script.lower()
    if name in READ_SCRIPTS:
        return "read"
    if name in EXEC_SCRIPTS:
        return "exec"
    if name == "db-cfe-admin":
        command = _norm(args.get("command", "list"))
        return "read" if command in ("list", "check") else "write"
    if name == "db-repo":
        command = _norm(args.get("command", ""))
        return "read" if command in ("report", "dump-cfg") else "write"
    if name in TEMP_BUILD:
        return "read"
    if name in WRITE_SCRIPTS:
        return "write"
    return "write"


def check_policy(script_path, argv, cwd=None, project_root=None):
    script = os.path.splitext(os.path.basename(str(script_path)))[0]
    args, _ = _parse_args(argv)
    if list(argv) in (["-h"], ["--help"]):
        return {"allowed": True, "script": script, "operation": "help", "base": None}
    apache = script in ("web-stop","web-unpublish","web-publish")
    live_script = apache or script in (READ_SCRIPTS | EXEC_SCRIPTS | WRITE_SCRIPTS | TEMP_BUILD)
    if not live_script:
        return {"allowed": True, "script": script, "operation": "not-live", "base": None}
    protected = ("apachepath","appname","all","infobasepath","infobaseserver","infobaseref","url","weburl","command","repositorypath",
                 "password","repositorypassword","additionalv8arguments","additionalibcmdarguments")
    keys = [v.lstrip("-").split("=")[0].split(":")[0].lower() for v in argv if v.startswith("-")]
    for key in keys:
        if key in protected and (keys.count(key)>1 or key not in args):
            raise PolicyDenied("duplicate or ambiguous policy option")
        if key and key not in protected and any(p.startswith(key) for p in protected):
            raise PolicyDenied("abbreviated policy option denied")
    if sum(("infobasepath" in args, "infobaseserver" in args or "infobaseref" in args,
            "url" in args, "weburl" in args))>1:
        raise PolicyDenied("mixed base selectors")
    if args.get("additionalv8arguments") not in (None, "", False):
        raise PolicyDenied("AdditionalV8Arguments is denied; launch overrides can bypass base policy")
    if args.get("additionalibcmdarguments") not in (None, "", False):
        raise PolicyDenied("AdditionalIbcmdArguments is denied; launch overrides can bypass base policy")
    if args.get("password") not in (None, "", False) or args.get("repositorypassword") not in (None, "", False):
        raise PolicyDenied("credentials on the command line are denied; use project secure store with secureCommandLine=true")
    targets_base = any(k in args for k in ("infobasepath", "infobaseserver", "infobaseref", "url", "weburl"))
    if script in TEMP_BUILD and not targets_base:
        return {"allowed": True, "script": script, "operation": "temp", "base": None}
    if not targets_base and not apache:
        raise PolicyDenied("no explicit base target; pass registered -InfoBasePath or -InfoBaseServer/-InfoBaseRef")
    if project_root is None:
        project_root, project_file = _find_project(cwd)
    else:
        project_file = os.path.join(project_root, ".v8-project.json")
    if not project_file or not os.path.isfile(project_file):
        raise PolicyDenied("no .v8-project.json registry found; live 1C operations are denied by default")
    data = _load_registry(project_root, project_file)
    entry = _match_database(data, project_root, args)
    if apache:
        target = args.get("apachepath")
        if not isinstance(target,str) or not os.path.isabs(target) or "all" in args:
            raise PolicyDenied("explicit private ApachePath required; bulk removal denied")
        _, path, linked = _canonical(target, project_root)
        matches = [x for x in data["databases"] if x.get("apachePath") and
                   _canonical(x["apachePath"],project_root)[1:] == (path,False)]
        if linked or len(matches)!=1 or (entry is not None and matches[0]!=entry):
            raise PolicyDenied("dedicated Apache instance not registered")
        if script == "web-publish" and entry is None:
            raise PolicyDenied("explicit test database required")
        entry = matches[0]
        if (not isinstance(entry.get("approved_admin_actions"),list) or script not in entry["approved_admin_actions"] or
                "admin" not in (entry.get("allowed_capabilities") or []) or
                (script!="web-stop" and (not args.get("appname") or args["appname"]!=entry.get("appName")))):
            raise PolicyDenied("unapproved Apache operation or publication")
    if entry is None:
        raise PolicyDenied("no matching registered base")
    if entry.get("environment") != "test":
        raise PolicyDenied("database %r is %s; CLI live operations are allowed only for confirmed test copies"
                           % (entry["id"], entry.get("environment")))
    if entry.get("confirmed_test_copy") is not True:
        raise PolicyDenied("database %r requires confirmed_test_copy=true" % entry["id"])
    operation = _operation(script, args)
    capability = "admin" if apache else CAPABILITY.get(script, "database")
    caps = entry.get("allowed_capabilities")
    if caps is not None and capability not in caps:
        raise PolicyDenied("capability %r is not allowed for database %r" % (capability, entry["id"]))
    ops = entry.get("allowed_operations")
    if ops is not None and operation not in [str(x).lower() for x in ops]:
        raise PolicyDenied("operation %r is not allowed for database %r" % (operation, entry["id"]))
    if operation != "read":
        if entry.get("read_only_identity") is True or entry.get("read_only") is True:
            raise PolicyDenied("database %r has read_only_identity=true; write operations are denied" % entry["id"])
        if entry.get("allow_write") is False:
            raise PolicyDenied("database %r has allow_write=false" % entry["id"])
        if entry.get("read_only") is not False and entry.get("allow_write") is not True:
            raise PolicyDenied("database %r must explicitly set read_only=false for write operations" % entry["id"])
        if operation == "exec" and entry.get("allow_code") is not True:
            raise PolicyDenied("database %r requires allow_code=true for execution" % entry["id"])
    if "repositorypath" in args and args.get("repositorypath") not in (None, True, ""):
        repo_path = args["repositorypath"]
        repo = entry.get("repository") if isinstance(entry.get("repository"), dict) else {}
        if not repo.get("path"):
            raise PolicyDenied("repository path is not registered for database %r" % entry["id"])
        rabs, rreal, rlinked = _canonical(repo_path, project_root)
        erepo_abs, erepo_real, elinked = _canonical(repo["path"], project_root)
        if rlinked or erepo_real != rreal:
            raise PolicyDenied("repository path differs from the registered repository")
    if script in ("web-publish",):
        for key in ("username", "password"):
            if args.get(key) not in (None, "", False) and key == "password":
                raise PolicyDenied("password on the command line is denied")
    if entry.get("password"):
        if script in NO_SECURE_CMDLINE:
            raise PolicyDenied("database %r stores a password but %s cannot pass it securely; use trusted 1C auth"
                               % (entry["id"], script))
        if entry.get("secureCommandLine") is not True:
            raise PolicyDenied("database %r has a stored password; set secureCommandLine=true to avoid argv exposure"
                               % entry["id"])
    return {"allowed": True, "script": script, "operation": operation, "base": entry["id"]}


def enforce(script_path, argv=None):
    try:
        check_policy(script_path, sys.argv[1:] if argv is None else argv)
    except PolicyDenied as exc:
        sys.stderr.write("CLI policy denied: %s\n" % exc)
        raise SystemExit(1)
