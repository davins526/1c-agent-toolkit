#!/usr/bin/env python3
"""ROCTUP integration: official MCP SDK transports, fixed-base fail-closed policy.

No server or processing is launched by configure/prepare. Serve opens one fixed
upstream endpoint and exposes only reviewed tools from its actual tools/list.
"""
import argparse
import asyncio
import hashlib
import ipaddress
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
        url = urlsplit(base.get('url', ''))
        if url.scheme not in ('https', 'http') or not url.hostname or url.username or url.password or url.query or url.fragment or url.path != '/mcp':
            raise PolicyError('Use a fixed /mcp endpoint without credentials, channels or redirects')
        if url.scheme == 'http':
            try:
                local = ipaddress.ip_address(url.hostname).is_loopback
            except ValueError:
                local = url.hostname == 'localhost'
            if not local:
                raise PolicyError('Remote endpoints require HTTPS')
        origin = (url.scheme, url.hostname.lower(), url.port or (443 if url.scheme == 'https' else 80))
        if origin in origins:
            raise PolicyError('Each base requires a dedicated endpoint; channels are not an access boundary')
        origins.add(origin)
        token = base.get('token_env', '')
        if not re.fullmatch(r'[A-Z][A-Z0-9_]+', token) or token in tokens:
            raise PolicyError('Use a distinct token environment variable for each base')
        tokens.add(token)
        if base.get('environment') == 'production' and base.get('read_only_identity') is not True:
            raise PolicyError('Production discovery requires a verified read-only 1C identity')
        for flag in ('confirmed_test_copy','allow_query','allow_code'):
            if flag in base and not isinstance(base[flag], bool):
                raise PolicyError('Policy flags must be booleans')
    selected = dict(bases[identifier])
    selected['id'] = identifier
    return selected


def allowed_tools(base):
    tools = set(DISCOVERY)
    if base['environment'] == 'test' and base.get('confirmed_test_copy') is True:
        if base.get('allow_query') is True:
            tools.add('execute_query')
        if base.get('allow_code') is True:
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
        if hashlib.sha256(data).hexdigest() != expected:
            raise PolicyError('Upstream resource hash mismatch')
        destination = relative.removeprefix('skills/') if relative != 'LICENSE' else 'UPSTREAM-LICENSE'
        result['references/roctup/'+destination] = data
    return result


def configure(agent, registry, identifier):
    base = load_base(registry, identifier)
    command = [sys.executable, str(Path(__file__).resolve()), 'serve', '--registry', str(Path(registry).resolve()), '--base', identifier]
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


async def serve(base):
    load_sdk()
    # Official SDK owns both MCP protocols. No hand-written JSON-RPC or REST shim.
    import httpx
    from mcp import ClientSession, types
    from mcp.client.streamable_http import streamablehttp_client
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    token = os.environ.get(base['token_env'])
    if not token or any(c in token for c in '\r\n'):
        raise PolicyError('Configured upstream token is missing or invalid')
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
            allowed = {tool.name:tool for tool in listed if tool.name in allowed_tools(base)}
            server = Server('1c-toolkit-roctup-'+base['id'])
            @server.list_tools()
            async def list_tools():
                return list(allowed.values())
            @server.call_tool()
            async def call_tool(name, arguments):
                try:
                    authorize(base,name,arguments)
                    if name not in allowed:
                        raise PolicyError('Tool not advertised by this upstream')
                except PolicyError:
                    return types.CallToolResult(isError=True,content=[types.TextContent(type='text',text='Access denied by fixed-base policy')])
                # No retry: an upstream timeout must never duplicate BSL writes.
                try:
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
                subprocess.run(['git','clone','--no-checkout',REPOSITORY,str(args.checkout)],check=True)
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
                asyncio.run(serve(load_base(args.registry,args.base)))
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
