// Runtime CLI policy guard for web-test (deny by default for unregistered targets).
// Installed by 1C Agent Toolkit. Policy checks are defense in depth; the real
// boundary is OS ACLs, network segmentation and 1C role permissions.
import fs from 'node:fs';
import path from 'node:path';

function fail(reason) {
  const error = new Error('CLI policy denied: ' + reason);
  error.code = 'ETOOLKITPOLICY';
  throw error;
}

function normalizeUrl(value) {
  try {
    const url = new URL(String(value));
    if (url.protocol !== 'http:' && url.protocol !== 'https:') return null;
    if (url.username || url.password || url.search || url.hash) return null;
    const p = url.pathname.replace(/\/+$/, '') || '/';
    return (url.protocol + '//' + url.host + p);
  } catch { return null; }
}

function findProject(cwd) {
  let dir = path.resolve(cwd || process.cwd());
  for (let i = 0; i < 30; i += 1) {
    const candidate = path.join(dir, '.v8-project.json');
    if (fs.existsSync(candidate)) return { root: dir, file: candidate };
    const parent = path.dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  return null;
}

export function checkWebPolicy(argv, cwd = process.cwd()) {
  const args = argv.slice(2);
  if (args.some(a => /^--?(password|pwd|token)(=|$)/i.test(a))) fail('no CLI secrets');
  const command = (args[0] || '').toLowerCase();
  if (!['run', 'start', 'test'].includes(command)) return { allowed: true, command };
  const main = args.includes('--') ? args.slice(0,args.indexOf('--')) : args;
  const positional = main.slice(1).filter(x => !x.startsWith('--'));
  const urls = command === 'test' ? main.filter(x=>x.startsWith('--url=')).map(x=>x.slice(6)) : main.filter(x=>/^https?:\/\//i.test(x));
  if (command !== 'test' && positional[0] !== urls[0]) fail('first argument must be URL');
  if (urls.length !== 1 || args.includes('--web')) fail('single registered 1C target required');
  const urlArg = urls[0];
  if (!urlArg) fail('target URL is required for web policy check');
  const found = findProject(cwd);
  if (!found) fail('no .v8-project.json registry found; web-test targets are denied by default');
  let data;
  try { data = JSON.parse(fs.readFileSync(found.file, 'utf8').replace(/^\uFEFF/, '')); }
  catch (e) { fail('cannot read .v8-project.json policy registry: ' + e.message); }
  if (!data || !Array.isArray(data.databases)) fail('.v8-project.json must contain a databases list');
  const wanted = normalizeUrl(urlArg);
  if (!wanted) fail('invalid target URL');
  const matches = data.databases.filter((entry) => entry && entry.webUrl && normalizeUrl(entry.webUrl) === wanted);
  if (matches.length !== 1) {
    if (matches.length === 0) fail('web target is not registered in .v8-project.json (webUrl)');
    fail('web target matches multiple registry entries');
  }
  const entry = matches[0];
  if (String(entry.environment || '').toLowerCase() !== 'test') {
    fail(`database '${entry.id}' is '${entry.environment}'; web-test is allowed only for confirmed test copies`);
  }
  if (entry.confirmed_test_copy !== true) fail(`database '${entry.id}' requires confirmed_test_copy=true`);
  for (const k of ['allowed_capabilities','allowed_operations']) {
    if (k in entry && !Array.isArray(entry[k])) fail('invalid permission list');
  }
  for (const k of ['allow_write','read_only','read_only_identity']) {
    if (k in entry && typeof entry[k] !== 'boolean') fail('invalid access flag');
  }
  if (entry.allow_write === false || entry.allow_code !== true) fail('web-test requires explicit execution access');
  if (entry.read_only === true || entry.read_only_identity === true) {
    fail(`database '${entry.id}' is read-only; interactive web-test is denied`);
  }
  if (entry.read_only !== false && entry.allow_write !== true) {
    fail(`database '${entry.id}' must explicitly set read_only=false for interactive web-test`);
  }
  if (Array.isArray(entry.allowed_capabilities) &&
      !entry.allowed_capabilities.map((x) => String(x).toLowerCase()).includes('web-testing')) {
    fail(`capability 'web-testing' is not allowed for database '${entry.id}'`);
  }
  if (Array.isArray(entry.allowed_operations) &&
      !entry.allowed_operations.map((x) => String(x).toLowerCase()).includes('exec')) {
    fail(`operation 'exec' is not allowed for database '${entry.id}'`);
  }
  return { allowed: true, command, base: entry.id };
}

export function enforceCliPolicy(argv = process.argv, cwd = process.cwd()) {
  try {
    checkWebPolicy(argv, cwd);
  } catch (error) {
    process.stderr.write(String(error.message || error) + '\n');
    process.exit(1);
  }
}
