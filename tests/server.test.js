// The browser server (decision 0031): what build.sh gathers runs on its own, the protocol answers both kinds of
// client, the tools say what the plugin's scripts say, and the Worker's entry hands requests through.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { plan } from './guard-helpers.js';

const ROOT = join(import.meta.dirname, '..');
const DIR = mkdtempSync(join(tmpdir(), 'dovestar-server-'));
const DIST = join(DIR, 'dist');
after(() => rmSync(DIR, { recursive: true, force: true }));
const built = spawnSync('bash', [join(ROOT, 'server', 'build.sh'), DIST], { encoding: 'utf8' });

// Runs in a folder of its own, with nothing of the repository on Python's path (-I): only what was gathered.
const py = (code, given = null) => {
  const r = spawnSync('python3', ['-I', '-B', '-c', `import json,sys\nsys.path.insert(0, ${JSON.stringify(DIST)})\ngiven=json.load(sys.stdin)\nimport protocol\n${code}`], { cwd: DIR, input: JSON.stringify(given), encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};
const send = (body, headers = {}) => {
  const [status, sent, text] = py('print(json.dumps(protocol.handle(given[0], given[1])))', [headers, typeof body === 'string' ? body : JSON.stringify(body)]);
  return { status, headers: sent, body: text ? JSON.parse(text) : null };
};
const rpc = (method, params, id = 1) => ({ jsonrpc: '2.0', id, method, params });
const META = 'io.modelcontextprotocol/';
const modern = (method, params = {}, { version = '2026-07-28', headers = {} } = {}) => send(
  rpc(method, { ...params, _meta: { [`${META}protocolVersion`]: version, [`${META}clientCapabilities`]: {} } }),
  { 'mcp-protocol-version': version, 'mcp-method': method, ...(params.name ? { 'mcp-name': params.name } : {}), ...headers });
const call = (name, args) => { const r = send(rpc('tools/call', { name, arguments: args })); return { text: r.body.result?.content[0].text, failed: r.body.result?.isError, error: r.body.error }; };
const SCORES = { files: 3, lines: 80, surfaces: 1, highest_risk: 'normal', visible: false, unknowns: 0 };

test('build.sh gathers all the server needs, each file as the plugin has it', () => {
  assert.equal(built.status, 0, built.stderr);
  for (const f of ['plan_file.py', 'estimates.py', 'hook_support.py', 'defaults.json']) assert.equal(readFileSync(join(DIST, f), 'utf8'), readFileSync(join(ROOT, 'plugin', 'scripts', f), 'utf8'), f);
  assert.equal(readdirSync(join(DIST, 'practices')).length, readdirSync(join(ROOT, 'plugin', 'skills', 'plan', 'references', 'practices')).length);
  assert.equal(py('print(json.dumps(protocol.INFO["version"]))'), JSON.parse(readFileSync(join(ROOT, 'plugin', '.claude-plugin', 'plugin.json'), 'utf8')).version);
});

test('an older client: initialize agrees on a version, then lists and calls with no session', () => {
  const init = (v) => send(rpc('initialize', { protocolVersion: v, capabilities: {}, clientInfo: { name: 'x', version: '1' } }));
  assert.equal(init('2025-06-18').body.result.protocolVersion, '2025-06-18');
  assert.equal(init('2025-03-26').body.result.protocolVersion, '2025-11-25', 'the revision with batches is not spoken');
  assert.equal(init('1999-01-01').body.result.protocolVersion, '2025-11-25', 'an unknown version is answered with the newest one spoken');
  assert.equal(init('2025-11-25').headers['mcp-session-id'], undefined);
  assert.deepEqual(send({ jsonrpc: '2.0', method: 'notifications/initialized' }), { status: 202, headers: { 'cache-control': 'no-store' }, body: null });
  assert.deepEqual(send(rpc('ping')).body.result, {});
  const list = send(rpc('tools/list', {}), { 'mcp-protocol-version': '2025-06-18' }).body.result;
  assert.deepEqual(list.tools.map((t) => t.name), ['size_work', 'check_plan', 'read_rules']);
  assert.equal(list.resultType, undefined);
});

test('a current client: discover, list and call carry what the revision requires', () => {
  const found = modern('server/discover');
  assert.equal(found.status, 200);
  assert.equal(found.body.result.resultType, 'complete');
  assert.ok(found.body.result.supportedVersions.includes('2026-07-28') && found.body.result.ttlMs > 0 && found.body.result.cacheScope === 'public');
  assert.equal(found.body.result._meta[`${META}serverInfo`].name, 'dovestar');
  assert.ok(modern('tools/list').body.result.ttlMs > 0);
  assert.equal(modern('tools/call', { name: 'size_work', arguments: SCORES }).body.result.isError, false);
  assert.equal(modern('tools/call', { name: 'size_work', arguments: SCORES }, { headers: { 'mcp-name': `=?base64?${Buffer.from('size_work').toString('base64')}?=` } }).status, 200);
});

test('a current client whose headers and body differ, or that asks for another version or method, is refused as specified', () => {
  const refused = (r, status, code) => { assert.equal(r.status, status); assert.equal(r.body.error.code, code); };
  refused(modern('tools/list', {}, { headers: { 'mcp-method': 'tools/call' } }), 400, -32020);
  refused(modern('tools/call', { name: 'size_work' }, { headers: { 'mcp-name': 'read_rules' } }), 400, -32020);
  refused(modern('tools/call', { name: 'size_work' }, { headers: { 'mcp-name': '=?base64?%%?=' } }), 400, -32020);
  refused(modern('tools/list', {}, { headers: { 'mcp-protocol-version': '2025-11-25' } }), 400, -32020);
  refused(modern('tools/list', {}, { version: '1900-01-01' }), 400, -32022);
  assert.deepEqual(modern('tools/list', {}, { version: '1900-01-01' }).body.error.data.requested, '1900-01-01');
  refused(modern('initialize'), 404, -32601);
  refused(modern('resources/list'), 404, -32601);
  refused(send(rpc('tools/list', {}), { 'mcp-protocol-version': '2026-07-28' }), 400, -32020);
});

test('a malformed request is an error, never a crash', () => {
  for (const [body, status] of [['', 400], ['nope', 400], ['[]', 400], ['5', 400], ['{}', 400], [{ jsonrpc: '1.0', id: 1, method: 'ping' }, 400], [rpc('ping', {}, null), 400], [rpc('ping', {}, true), 400],
    [rpc('ping', {}, [1]), 400], [rpc(5, {}), 400], [rpc('ping', [1]), 400], ['['.repeat(60000), 400], [`{"jsonrpc":"2.0","id":1,"method":"ping","params":{"a":"${'x'.repeat(70000)}"}}`, 413], ['"\\ud800"', 400]]) {
    assert.equal(send(body).status, status, JSON.stringify(body).slice(0, 60));
  }
  for (const params of [{}, { name: 5 }, { name: 'nope' }, { name: 'size_work', arguments: [1] }]) assert.equal(send(rpc('tools/call', params)).body.error.code, -32602);
  assert.equal(send(rpc('nope')).body.error.code, -32601);
  assert.equal(send('{"jsonrpc":"2.0","id":"\\ud800","method":"ping"}').status, 200, 'half a character goes back as it came');
});

test('what a request could cost is bounded before it is read, and no odd number or header stops the server', () => {
  const check = (extra) => JSON.stringify(rpc('tools/call', { name: 'check_plan', arguments: { plan: { ...plan(), ...extra } } }));
  const nested = check({ size: 'DEEP' }).replace('"DEEP"', '['.repeat(8000) + ']'.repeat(8000));
  for (const body of [nested, check({ parts: Array(15500).fill({}) }), check({ parts: Array(15500).fill(0) })]) {
    const r = send(body);
    assert.equal(r.status, 400);
    assert.match(r.body.error.message, /too many lists or items/);
  }
  const huge = check({ estimate: { turns: 1, minutes: 'HUGE' } }).replace('"HUGE"', `[1,2,1${'0'.repeat(400)}]`);
  assert.match(send(huge).body.result.content[0].text, /estimate\.minutes must be/);
  assert.equal(call('size_work', { ...SCORES, past_sprints: `Dovestar-Sprint: size=S runs=${'9'.repeat(5000)}` }).failed, false);
  assert.equal(modern('tools/call', { name: 'size_work' }, { headers: { 'mcp-name': '=?base64?é?=' } }).status, 400);
  assert.equal(py('print(json.dumps(protocol.before_body(*given)))', ['POST', '/mcp', { 'content-length': '9'.repeat(5000) }])[0], 413);
});

test('the address, method, origin and size are judged before the body is read', () => {
  const at = (method, path, headers = {}) => py('print(json.dumps(protocol.before_body(*given)))', [method, path, headers])?.[0] ?? null;
  assert.equal(at('POST', '/mcp'), null);
  assert.equal(at('POST', '/mcp', { origin: 'https://claude.ai', 'content-length': '20' }), null);
  assert.equal(at('POST', '/'), 404);
  assert.equal(at('GET', '/mcp'), 405);
  assert.equal(at('DELETE', '/mcp'), 405);
  assert.equal(at('POST', '/mcp', { origin: 'https://evil.example' }), 403);
  assert.equal(at('POST', '/mcp', { 'content-length': '70000' }), 413);
  for (const odd of ['-1', '²', '1e3']) assert.equal(at('POST', '/mcp', { 'content-length': odd }), 413, odd);
});

test('size_work gives the ladder\'s size, its team and its range; past sprints set the range', () => {
  const small = call('size_work', SCORES);
  assert.match(small.text, /^Guidance only: .*\n\nSize S,.*\nSessions: 2\nStaffing: .*reviewer.*\nRange: built in/s);
  assert.match(call('size_work', { ...SCORES, highest_risk: 'high' }).text, /Size M/);
  assert.match(call('size_work', { ...SCORES, files: 40, unknowns: 2 }).text, /Size L/);
  const past = [3, 4, 5, 6, 7].map((n) => `Dovestar-Sprint: size=S runs=${n} checks=${n} rounds=1 minutes=9`).join('\n');
  assert.match(call('size_work', { ...SCORES, past_sprints: past }).text, /from 5 past sprints of this size: usually agents 5/);
  for (const wrong of [{}, { ...SCORES, files: -1 }, { ...SCORES, files: '3' }, { ...SCORES, visible: 1 }, { ...SCORES, highest_risk: 'huge' }, { ...SCORES, extra: 1 }, { ...SCORES, past_sprints: 5 }, { ...SCORES, past_sprints: 'x'.repeat(20001) }]) {
    assert.equal(call('size_work', wrong).failed, true, JSON.stringify(wrong).slice(0, 80));
  }
});

test('check_plan says what a plan lacks, whether its size fits, and never confirms it', () => {
  const good = call('check_plan', { plan: plan() });
  assert.match(good.text, /The plan is complete, and size M fits its scores\.\nIts estimate: within/);
  assert.match(call('check_plan', { plan: plan({ size: 'S' }) }).text, /says size S, but its scores fit M/);
  assert.match(call('check_plan', { plan: plan({ housekeeping: undefined }) }).text, /housekeeping must be a list/);
  assert.match(call('check_plan', { plan: {} }).text, /needs these fixed/);
  assert.doesNotMatch(good.text, /\bconfirmed\b/);
  for (const odd of [null, 5, [1]]) assert.equal(call('check_plan', { plan: odd }).failed, true);
  for (const odd of [{ parts: 5 }, { parts: [5, { files: 5 }] }, { parts: [{ files: [5, null] }] }, { housekeeping: [5] }, { estimate: 5, scores: 5, team: 5, reuse: [5], then: [5] }]) assert.equal(call('check_plan', { plan: { ...plan(), ...odd } }).failed, false, JSON.stringify(odd));
  const files = (n, f = 'src/f') => plan({ parts: [{ ...plan().parts[0], files: Array.from({ length: n }, (_, i) => `${f}${i}`) }] });
  assert.match(call('check_plan', { plan: files(121) }).text, /too large to check here/);
  assert.match(call('check_plan', { plan: files(1, 'x'.repeat(201)) }).text, /longer than 200/);
  // a glob whose stars could each end anywhere is refused before it is matched, not left to run
  const hostile = (glob, where) => plan({ parts: [{ ...plan().parts[0], files: [glob] }], housekeeping: [{ where, finding: 'x', source: 'x', reason: 'x', kind: 'unused', route: 'in-plan' }] });
  for (const [glob, size] of [['*a'.repeat(6), 120], ['**/a'.repeat(6), 120], ['*a'.repeat(4), 120], ['*a'.repeat(22), 24], ['*a'.repeat(26), 28], [`x/${'*'.repeat(10)}`, 150]]) {
    assert.match(call('check_plan', { plan: hostile(`${glob}b`, `${glob.startsWith('x/') ? 'x/' : ''}${'a'.repeat(size)}`) }).text, /too many wildcards/, glob);
  }
  const many = (files, where) => ({ ...hostile('a', where), parts: [{ name: 'a', owner: 'a', role: 'developer', risk: 'low', files }] });
  const distinct = (tail) => Array.from({ length: 120 }, (_, i) => `d${i}/${tail}`);
  assert.match(call('check_plan', { plan: many(distinct('?'.repeat(40)), 'a') }).text, /globs are too many or too long/);
  assert.match(call('check_plan', { plan: many(distinct('**/'.repeat(60)), 'a') }).text, /globs are too many or too long/);
  assert.match(call('check_plan', { plan: many(distinct('a'), 'a\nb') }).text, /control character/);
  assert.match(call('check_plan', { plan: hostile('x/**a*b*c*d', `./x/${'a'.repeat(150)}:12`) }).text, /too many wildcards/);
  assert.match(call('check_plan', { plan: hostile('src/**', 'a'.repeat(201)) }).text, /finding's place is longer/);
  assert.match(call('check_plan', { plan: hostile('src/**/*.test.js', `${'src/a/b'}.test.js`) }).text, /The plan is complete/);
});

test('read_rules gives one section or one card as the plugin has it', () => {
  assert.match(call('read_rules', {}).text, /The ladder's sections: The nine roles; .*0021\./s);
  const ladder = readFileSync(join(ROOT, 'plugin', 'skills', 'plan', 'references', 'ladder.md'), 'utf8');
  const rules = ladder.split('## The four rules\n')[1].split('\n## ')[0].trim();
  assert.ok(call('read_rules', { name: 'the four rules' }).text.endsWith(rules));
  assert.match(call('read_rules', { name: 'card 0021' }).text, /# 0021\. A guard ships without a known gap/);
  for (const wrong of ['0099', '../plan_file.py', 5, 'x'.repeat(5000)]) assert.equal(call('read_rules', { name: wrong }).failed, true);
});

// Cloudflare's own modules, as far as the entry uses them.
test("the Worker's entry hands a request through, asks the limiter, and answers when it says no", () => {
  const fakes = join(DIR, 'fakes');
  mkdirSync(join(fakes, 'pyodide'), { recursive: true });
  writeFileSync(join(fakes, 'js.py'), 'class Object:\n    fromEntries = dict\n');
  writeFileSync(join(fakes, 'pyodide', '__init__.py'), '');
  writeFileSync(join(fakes, 'pyodide', 'ffi.py'), 'def to_js(v, dict_converter=None):\n    return v\n');
  writeFileSync(join(fakes, 'workers.py'), 'class WorkerEntrypoint: pass\nclass Response:\n    def __init__(self, body, status=200, headers=None): self.found = [status, body, headers]\n');
  const run = (method, url, headers, body, allowed = true) => py(`
import asyncio, types
sys.path.insert(0, ${JSON.stringify(fakes)})
import worker
method, url, headers, body, allowed = given
asked = []
async def limit(key): asked.append(key); return types.SimpleNamespace(success=allowed)
async def text(): return body
w = worker.Default(); w.env = types.SimpleNamespace(LIMITER=types.SimpleNamespace(limit=limit))
r = asyncio.run(w.fetch(types.SimpleNamespace(method=method, url=url, headers=headers, text=text)))
print(json.dumps([*r.found, asked]))`, [method, url, headers, body, allowed]);
  const ok = run('POST', 'https://mcp.example.workers.dev/mcp?x=1', {}, JSON.stringify(rpc('ping')));
  assert.equal(ok[0], 200);
  assert.deepEqual(ok[3], [{ key: 'all' }]);
  assert.equal(run('POST', 'https://mcp.example.workers.dev/mcp', {}, JSON.stringify(rpc('ping')), false)[0], 429);
  assert.deepEqual(run('GET', 'https://mcp.example.workers.dev/', {}, '').slice(0, 2), [404, null]);
});

test("the plugin names the server's address once in its skills, and the Worker's name matches it", () => {
  const ladder = readFileSync(join(ROOT, 'plugin', 'skills', 'plan', 'references', 'ladder.md'), 'utf8');
  const address = ladder.match(/https:\/\/([a-z0-9-]+)\.[a-z0-9-]+\.workers\.dev(\/\w+)/);
  const config = readFileSync(join(ROOT, 'server', 'wrangler.jsonc'), 'utf8');
  assert.equal(config.match(/"name": "([^"]+)"/)[1], address[1]);
  assert.equal(py('print(json.dumps(protocol.PATH))'), address[2]);
  assert.doesNotMatch(config, /kv_namespaces|d1_databases|r2_buckets|durable_objects/, 'no storage is bound');
});

test('the Worker is set to start: `workers` comes from the runtime, since nothing here bundles it', () => {
  const config = readFileSync(join(ROOT, 'server', 'wrangler.jsonc'), 'utf8');
  const { compatibility_flags: flags, main } = JSON.parse(config.replace(/^\s*\/\/.*$/gm, ''));
  assert.equal(main, 'dist/worker.py');
  assert.match(readFileSync(join(ROOT, 'server', 'worker.py'), 'utf8'), /^from workers import /m);
  assert.deepEqual(flags, ['python_workers', 'disable_python_external_sdk']);
});
