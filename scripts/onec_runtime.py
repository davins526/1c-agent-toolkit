#!/usr/bin/env python3
"""ROCTUP integration: official MCP SDK transports, fixed-base fail-closed policy.

No server or processing is launched by configure/prepare. Serve opens one fixed
upstream endpoint and exposes only reviewed tools from its actual tools/list.
"""
import argparse
import asyncio
import hashlib
import secrets
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = 'https://github.com/ROCTUP/1c-mcp-toolkit.git'
COMMIT = 'ca14a987fa642c8268f77ff2b1ea78716658b1c8'
DISCOVERY = frozenset({'get_metadata', 'get_bsl_syntax_help'})
TEST_EXECUTION = frozenset({'execute_query', 'execute_code'})


class PolicyError(ValueError):
    pass


def load_base(registry, identifier):
    path = Path(registry).expanduser().resolve()
    if os.name != 'nt' and path.stat().st_mode & 0o077:
        raise PolicyError('Registry must be private: chmod 600 before use')
    data = json.loads(path.read_text(encoding='utf-8'))
    bases = data.get('bases')
    if not isinstance(bases, dict) or identifier not in bases:
        raise PolicyError('Unknown base identifier')
    origins = set()
    tokens = set()
    for key, base in bases.items():
        if not isinstance(key,str) or not re.fullmatch(r'[a-z][a-z0-9-]{0,47}',key):
            raise PolicyError('Base IDs must be simple lowercase identifiers')
        if not isinstance(base, dict) or base.get('environment') not in ('test', 'production'):
            raise PolicyError('Every base needs an explicit environment')
        match = re.fullmatch(r'http://127[.]0[.]0[.]1:([1-9][0-9]{0,4})/mcp', base.get('url', ''))
        if not match or int(match[1]) > 65535:
            raise PolicyError('ROCTUP must listen on http://127.0.0.1:PORT/mcp on the isolated gateway host')
        origin = int(match[1])
        if origin in origins:
            raise PolicyError('Each base requires a dedicated endpoint; channels are not an access boundary')
        origins.add(origin)
        token = base.get('token_env', '')
        if not re.fullmatch(r'[A-Z][A-Z0-9_]+', token) or token in tokens:
            raise PolicyError('Use a distinct token environment variable for each base')
        tokens.add(token)
        if base.get('environment') == 'production' and base.get('read_only_identity') is not True:
            raise PolicyError('Production discovery requires a verified read-only 1C identity')
        for field in ('allowed_capabilities','allowed_operations'):
            if field in base and (not isinstance(base[field],list) or not all(isinstance(v,str) for v in base[field])):
                raise PolicyError('Permission lists must contain strings')
        for flag in ('confirmed_test_copy','allow_query','allow_code','read_only','read_only_identity','allow_write'):
            if flag in base and not isinstance(base[flag], bool):
                raise PolicyError('Policy flags must be booleans')
    selected = dict(bases[identifier])
    selected['id'] = identifier
    return selected


def allowed_tools(base):
    tools = set(DISCOVERY)
    if base['environment'] == 'test' and base.get('confirmed_test_copy') is True:
        if 'database' not in base.get('allowed_capabilities',['database']):
            return frozenset(tools)
        operations = base.get('allowed_operations',['read','exec'])
        if base.get('allow_query') is True and 'read' in operations:
            tools.add('execute_query')
        if ('exec' in operations and base.get('allow_code') is True and not base.get('read_only') and
                not base.get('read_only_identity') and base.get('allow_write', True) is True):
            tools.add('execute_code')
    return frozenset(tools)


def authorize(base, name, arguments):
    if name not in allowed_tools(base):
        raise PolicyError('Tool denied for this fixed base')
    if not isinstance(arguments, dict):
        raise PolicyError('Arguments must be an object')
    if any(k in arguments for k in ('channel','url','base','base_id','endpoint','headers','token')):
        raise PolicyError('Tool arguments cannot change routing or authentication')


def verified_checkout(checkout):
    path = Path(checkout).resolve()
    actual = subprocess.check_output(['git','-C',str(path),'rev-parse','HEAD'],text=True).strip()
    dirty = subprocess.check_output(['git','-C',str(path),'status','--porcelain','--untracked-files=no'],text=True)
    if actual != COMMIT or dirty:
        raise PolicyError('ROCTUP checkout must match the pinned commit without tracked changes')
    return path


def skill_resources(checkout):
    """Original GPL resources; caller keeps these as references, not new legacy IDs."""
    checkout = verified_checkout(checkout)
    lock = json.loads((ROOT/'mcp/roctup-lock.json').read_text())
    result = {}
    for relative, expected in lock['skill_files'].items():
        path = checkout/relative
        if not path.resolve().is_relative_to(checkout) or any(x.is_symlink() for x in (path,*path.parents) if x!=checkout and x.is_relative_to(checkout)):
            raise PolicyError('Linked upstream resources are not accepted')
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected and b'\r\n' in data:
            # Legacy autocrlf checkout: allow only the exact Git text expansion.
            blob = subprocess.check_output(['git','-C',str(checkout),'show',COMMIT+':'+relative])
            if b'\x00' not in blob and b'\r\n' not in blob and data == blob.replace(b'\n',b'\r\n'):
                data = blob
        if hashlib.sha256(data).hexdigest() != expected:
            raise PolicyError('Upstream resource hash mismatch')
        destination = relative.removeprefix('skills/') if relative != 'LICENSE' else 'UPSTREAM-LICENSE'
        result['references/roctup/'+destination] = data
    return result


def configure(agent, registry, identifier):
    base = load_base(registry, identifier)
    command = ['ssh', '-T', '-oBatchMode=yes', '-oStrictHostKeyChecking=yes',
               '-oClearAllForwardings=yes', '-oForwardAgent=no', 'onec-'+identifier, 'onec-'+identifier]
    entry = {'command': command[0], 'args': command[1:]}
    if agent == 'codex':
        return '[mcp_servers.onec_runtime_'+identifier+']\ncommand = '+json.dumps(command[0])+'\nargs = '+json.dumps(command[1:])+'\n'
    if agent == 'opencode':
        return json.dumps({'mcp':{'servers':{'onec-runtime-'+identifier:{'type':'local','command':command,'disabled':False}}}},indent=2)
    if agent not in ('hermes','claude-code','cursor','gemini-cli','github-copilot'):
        raise PolicyError('No native fragment adapter; configure this stdio command manually')
    key = 'mcp_servers' if agent == 'hermes' else 'mcpServers'
    return json.dumps({key:{'onec-runtime-'+identifier:entry}},indent=2)


def load_sdk():
    # scripts/mcp.py predates this integration; do not shadow the SDK package.
    existing=sys.modules.get('mcp')
    if existing is not None and not hasattr(existing,'__path__'):
        raise PolicyError('Run gateway in a dedicated Python process; local mcp.py shadows the SDK')
    before=list(sys.path)
    sys.path[:]=[p for p in before if Path(p or '.').resolve()!=Path(__file__).resolve().parent]
    try:
        import mcp
        if not hasattr(mcp,'__path__'):
            raise PolicyError('Official MCP SDK package unavailable')
        from mcp.server import Server
        from mcp.client.streamable_http import streamablehttp_client
        return mcp
    finally:
        sys.path[:]=before


def check_listener(base):
    import psutil
    port = urlsplit(base['url']).port
    listeners = {c.laddr.ip for c in psutil.net_connections(kind='tcp')
                 if c.status == psutil.CONN_LISTEN and c.laddr.port == port}
    if listeners != {'127.0.0.1'}:
        raise PolicyError('Missing or exposed ROCTUP listener. Bind exclusively to 127.0.0.1')


def private_token(base, registry):
    # Forced SSH command, with a dedicated account and one private registry per VM.
    import psutil
    import ipaddress
    if list(json.loads(registry.read_text(encoding='utf-8'))['bases']) != [base['id']]:
        raise PolicyError('Use exactly one base per gateway host')
    connection = os.environ.get('SSH_CONNECTION','').split()
    if len(connection)!=4 or os.environ.get('SSH_ORIGINAL_COMMAND') != 'onec-'+base['id'] or os.environ.get('SSH_TTY'):
        raise PolicyError('Use a restricted remote SSH stdio session with fixed alias and no PTY')
    peer = ipaddress.ip_address(connection[0])
    local = {a.address.split('%')[0] for records in psutil.net_if_addrs().values() for a in records}
    if peer.is_loopback or peer.is_unspecified or str(peer) in local or peer in ipaddress.ip_network('::ffff:0:0/96'):
        raise PolicyError('Gateway and agent must run on separate hosts')
    path = registry.resolve().parent / base['token_env']
    if path.is_symlink() or (os.name!='nt' and (path.stat().st_mode & 0o077 or path.parent.stat().st_mode & 0o077)):
        raise PolicyError('Private token file and directory required')
    if os.environ.get(base['token_env']) is not None:
        raise PolicyError('Remove legacy token environment variable and rotate credentials')
    token = path.read_text(encoding='ascii').rstrip('\r\n')
    if not re.fullmatch(r'[A-Za-z0-9._~-]{32,128}',token):
        raise PolicyError('Generate a new ROCTUP Bearer token')
    return token


async def check_auth(client, url):
    # Never send the credential to a server accepting anonymous/invalid requests.
    for headers in ({}, {'Authorization':'Bearer '+secrets.token_hex(24)}):
        response = await client.post(url, headers=headers,
            json={'jsonrpc':'2.0','id':1,'method':'tools/list','params':{}})
        if response.status_code != 401:
            raise PolicyError('ROCTUP must reject missing and invalid Bearer credentials with HTTP 401')


def check_arguments(tool, arguments):
    from jsonschema.validators import validator_for
    schema = tool.inputSchema
    validator = validator_for(schema)
    validator.check_schema(schema)
    fields = schema.get('properties', {})
    expected = ', '.join(fields) or '(none)'
    if fields and 'additionalProperties' not in schema and not schema.get('patternProperties') and arguments.keys()-fields.keys():
        return 'Unknown parameter. Expected: '+expected
    error = next(validator(schema).iter_errors(arguments), None)
    if error:
        key = next(iter(error.path), None)
        if error.validator == 'required':
            return 'Missing required parameter(s): '+', '.join(k for k in error.validator_value if k not in error.instance)
        field = key if key in fields else 'arguments'
        return f'Invalid parameter {field}: {error.validator}={error.validator_value}. Expected fields: {expected}'


async def serve(base, registry):
    token = private_token(base, registry)
    load_sdk()
    import httpx
    from mcp import ClientSession, types
    from mcp.client.streamable_http import streamablehttp_client
    from mcp.server import Server
    from mcp.server.stdio import stdio_server

    check_listener(base)
    async with httpx.AsyncClient(timeout=5, follow_redirects=False, trust_env=False) as probe:
        await check_auth(probe, base['url'])

    def http_factory(headers=None, timeout=None, auth=None):
        return httpx.AsyncClient(headers=headers, timeout=timeout or 30, auth=auth, follow_redirects=False, trust_env=False)
    async with streamablehttp_client(base['url'], headers={'Authorization':'Bearer '+token}, timeout=30, sse_read_timeout=200, httpx_client_factory=http_factory) as (read, write, _):
        async with ClientSession(read, write) as upstream:
            await upstream.initialize()
            listed = []
            cursor = None
            while True:
                page = await upstream.list_tools(cursor=cursor)
                listed.extend(page.tools)
                cursor = page.nextCursor
                if not cursor:
                    break
            if base['environment']=='production' and any(t.name in TEST_EXECUTION for t in listed):
                raise PolicyError('Disable query and code tools in the production ROCTUP profile')
            allowed = {tool.name:tool for tool in listed if tool.name in allowed_tools(base)}
            server = Server('1c-toolkit-roctup-'+base['id'])
            @server.list_tools()
            async def list_tools():
                return list(allowed.values())
            @server.call_tool(validate_input=False)  # redact values in validation errors
            async def call_tool(name, arguments):
                try:
                    authorize(base,name,arguments)
                    if name not in allowed:
                        raise PolicyError('Tool not advertised by this upstream')
                except PolicyError:
                    return types.CallToolResult(isError=True,content=[types.TextContent(type='text',text='Access denied by fixed-base policy')])
                # No retry: an upstream timeout must never duplicate BSL writes.
                try:
                    problem = check_arguments(allowed[name],arguments)
                    if problem:
                        return types.CallToolResult(isError=True,content=[types.TextContent(type='text',text=problem)])
                    check_listener(base)
                    return await upstream.call_tool(name, arguments)
                except Exception:
                    return types.CallToolResult(isError=True,content=[types.TextContent(type='text',text='Upstream call failed; outcome unknown. Inspect 1C before any retry.')])
            async with stdio_server() as (input_stream, output_stream):
                await server.run(input_stream,output_stream,server.create_initialization_options())


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['prepare','configure','serve'])
    parser.add_argument('--checkout',type=Path)
    parser.add_argument('--registry',type=Path)
    parser.add_argument('--base')
    parser.add_argument('--agent',default='hermes')
    args=parser.parse_args(argv)
    try:
        if args.command=='prepare':
            if args.checkout is None:
                raise PolicyError('--checkout is required')
            if not args.checkout.exists():
                subprocess.run(['git','clone','--config','core.autocrlf=false','--no-checkout',REPOSITORY,str(args.checkout)],check=True)
                subprocess.run(['git','-C',str(args.checkout),'checkout','--detach',COMMIT],check=True)
            path=verified_checkout(args.checkout)
            lock=json.loads((ROOT/'mcp/roctup-lock.json').read_text())
            epf=path/lock['epf']['path']
            if epf.is_symlink() or hashlib.sha256(epf.read_bytes()).hexdigest()!=lock['epf']['sha256']:
                raise PolicyError('Upstream EPF hash mismatch')
            skill_resources(path)
            print('Pinned upstream ready. Review docs/onec-runtime.md before opening build/MCP_Toolkit.epf in a test base. No code has been executed in 1C.')
        else:
            if args.registry is None or args.base is None:
                raise PolicyError('--registry and --base are required')
            if args.command=='configure':
                print(configure(args.agent,args.registry,args.base))
            else:
                asyncio.run(serve(load_base(args.registry,args.base), args.registry))
    except PolicyError as exc:
        print('ERROR: '+str(exc),file=sys.stderr)
        return 1
    except (OSError,ValueError,subprocess.SubprocessError):
        # No exception bodies: HTTP errors may include private URLs or credentials.
        print('ERROR: runtime setup failed; check the fixed-base policy, private registry, token, pinned checkout and endpoint. No automatic retry.',file=sys.stderr)
        return 1
    except Exception:
        print('ERROR: MCP transport failed; inspect the local server. No automatic retry.',file=sys.stderr)
        return 1
    return 0

if __name__=='__main__':
    sys.exit(main())
