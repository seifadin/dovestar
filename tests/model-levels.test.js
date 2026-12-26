// Model levels (plugin/scripts/model_levels.py) and the settings bundle (settings_bundle.py): each rule
// with a case it must catch and one it must let through (practice 0003). Python runs from here, so one
// command (npm test) stays the whole check.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync, readFileSync, mkdirSync, existsSync, readdirSync, symlinkSync, linkSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';

const PLUGIN = join(import.meta.dirname, '..', 'plugin');
const SCRIPTS = join(PLUGIN, 'scripts');
const made = [];
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }); });
const temp = (p) => { const d = mkdtempSync(join(tmpdir(), p)); made.push(d); return d; };

// Runs Python with the plugin's scripts importable; `code` prints one JSON value.
function py(code, env = {}) {
  const r = spawnSync('python3', ['-I', '-B', '-c', `import sys, json; sys.path.insert(0, ${JSON.stringify(SCRIPTS)})\n${code}`],
    { encoding: 'utf8', env: { ...process.env, ...env } });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
}
const cli = (script, args, env = {}) => spawnSync('python3', ['-B', join(SCRIPTS, script), ...args],
  { encoding: 'utf8', env: { ...process.env, ...env } });

test('model levels: the generation is read from anywhere in the ID; dates and suffixes are not versions', () => {
  const v = (id) => py(`import model_levels as m; print(json.dumps(m.model_version(${JSON.stringify(id)})))`);
  assert.deepEqual(v('gemini-3.8-flash'), [3, 8]);
  assert.deepEqual(v('claude-sonnet-4-6'), [4, 6]);
  assert.deepEqual(v('gpt-6.2-sol'), [6, 2]);
  assert.deepEqual(v('claude-opus-4-5-20251101'), [4, 5]);
  assert.deepEqual(v('gemini-4-hydrogen'), [4, 0]);
  assert.deepEqual(v('models/gemma-31b-04-2026'), null);
  assert.deepEqual(v('chat-latest'), null);
  assert.deepEqual(v('gpt-5-2025-08-07'), [5, 0], 'a version before a year-month-day date');
  assert.deepEqual(v('gpt-4o-2024-08-06'), null);
  assert.deepEqual(v('o3-2025-04-16'), null);
  assert.deepEqual(v('x-13-2026'), [13, 0], 'a number above 12 before a year is no month');
  assert.deepEqual(v('gpt-4-0613'), [4, 0], 'a short date stamp is no year');
  assert.deepEqual(v('x-12-2026'), null, 'twelve before a year is a month');
  assert.deepEqual(v('gemini-exp-1206'), null, 'a four-digit stamp is no version');
  assert.deepEqual(v('mistral-large-2411'), null);
  assert.deepEqual(v('mistral-medium-3-2505'), [3, 0]);
});

test('model levels: newest first, a stable release before its preview', () => {
  const order = py(`import model_levels as m; print(json.dumps(sorted(["a-3-x", "a-4-x-preview", "a-4-x", "noversion"], key=m.order_key)))`);
  assert.deepEqual(order, ['a-4-x', 'a-4-x-preview', 'a-3-x', 'noversion']);
});

test('model levels: a reply is read strictly; unknown levels, repeats and junk are dropped', () => {
  const reply = 'Here:\n```json\n[{"id":"m-2","level":"top","certainty":"stated","quotes":["q"],"deprecated":false},'
    + '{"id":"m-2","level":"lite","certainty":"stated"},{"id":"m-3","level":"best","certainty":"stated"},'
    + '{"id":"m-4","level":"entry","certainty":"probably","deprecated":"yes"},7]\n```';
  const got = py(`import model_levels as m; print(json.dumps(m.read_answer(${JSON.stringify(reply)})))`);
  assert.deepEqual(Object.keys(got).sort(), ['m-2', 'm-4']);
  assert.equal(got['m-2'].level, 'top');
  assert.equal(got['m-4'].certainty, 'inferred');
  assert.equal(got['m-4'].deprecated, false);
  assert.deepEqual(py('import model_levels as m; print(json.dumps(m.read_answer("no json here")))'), {});
});

test('model levels: a level counts only when two readers agree and both say the pages state it', () => {
  const merge = (a, b) => py(`import model_levels as m; print(json.dumps(m.merge(${a}, ${b})))`);
  const s = (level, certainty = 'stated', deprecated = false) => `{"level":"${level}","certainty":"${certainty}","quotes":["${level}"],"deprecated":${deprecated ? 'True' : 'False'}}`;
  assert.equal(merge(s('top'), s('top')).sure, true);
  assert.equal(merge(s('top'), s('top', 'inferred')).sure, false);
  assert.deepEqual([merge(s('top'), s('middle')).sure, merge(s('top'), s('middle')).level], [false, 'top/middle']);
  assert.equal(merge(s('top'), 'None').sure, false);
  assert.equal(merge(s('top', 'stated', true), s('top')).deprecated, false);
  assert.equal(merge(s('top', 'stated', true), s('top', 'stated', true)).deprecated, true);
});

const reply = (rows) => JSON.stringify(rows.map(([id, level, certainty = 'stated', deprecated = false]) => ({ id, level, certainty, quotes: [`${id} is ${level}`], deprecated })));

test('model levels: the table keeps confirmed, current models; open ones go to the work owner', () => {
  const a = { reader: 'model-a', answer: reply([['x-5', 'top'], ['x-4', 'top'], ['x-2', 'top'], ['y-5', 'middle'], ['z-5', 'lite', 'inferred'], ['old-5', 'entry', 'stated', true], ['img-5', 'other'], ['w-2', 'entry'], ['v-5', 'top', 'inferred'], ['u-5', 'top']]) };
  const b = { reader: 'model-b', answer: reply([['x-5', 'top'], ['x-4', 'top'], ['x-2', 'top'], ['y-5', 'entry'], ['z-5', 'lite'], ['old-5', 'entry', 'stated', true], ['img-5', 'other'], ['w-2', 'middle']]) };
  const prices = { reader: 'model-a', answer: JSON.stringify([{ id: 'x-5', input: 8, output: 40, cache_read: 0.2, cache_write: 10, context_window: 1000000, default_effort: 'Medium', long_prompt: { above: 100000, input: 9, output: 45, cache_read: 0.3, cache_write: 11 } }, { id: 'x-4', input: null, output: null }]) };
  const out = py(`import model_levels as m; print(json.dumps(m.table(${JSON.stringify(a)}, ${JSON.stringify(b)}, ${JSON.stringify(prices)}, read_on="2026-12-13")))`);
  assert.match(out, /^\| top \| x-5 \| 8 \/ 40 \| 0\.2 \/ 10 \| 1000000 \| medium \| 100000: 9 \/ 45, 0\.3 \/ 11 \| x-5 is top \| 2026-12-13 \|$/m, 'cache prices and the context window are read too');
  assert.equal(py('import model_levels as m; print(json.dumps(m.link_urls("https://a.example/p: said so")))'), '<https://a.example/p>: said so');
  assert.match(out, /^\| top \| x-4 \| not found \|/m);
  assert.doesNotMatch(out, /x-2/, 'two generations behind the newest top model');
  assert.doesNotMatch(out, /old-5|img-5/, 'deprecated by both readers, and a special-task model');
  assert.match(out, /^\| middle\/entry\? \| y-5 \|/m);
  assert.match(out, /^\| lite\? \| z-5 \|/m);
  assert.doesNotMatch(out, /w-2/, 'an open model three generations behind is not shown');
  assert.doesNotMatch(out, /v-5/, 'one reader alone, only inferring, offers nothing to decide');
  assert.match(out, /^\| top\? \| u-5 \|/m, 'one reader alone, stating it, is offered');
});

test('model levels: a model with no version in its name is kept, and special-task models set no generation', () => {
  const a = { reader: 'model-a', answer: reply([['gpt-6.2', 'top'], ['o4', 'top'], ['img-9', 'other'], ['y-5', 'middle']]) };
  const b = { reader: 'model-b', answer: reply([['gpt-6.2', 'top'], ['o4', 'top'], ['img-9', 'other'], ['y-5', 'entry']]) };
  const out = py(`import model_levels as m; print(json.dumps(m.table(${JSON.stringify(a)}, ${JSON.stringify(b)})))`);
  assert.match(out, /^\| top \| o4 \|/m, 'confirmed by both readers, with no version in its name');
  assert.match(out, /^\| top \| gpt-6\.2 \|/m);
  assert.match(out, /^\| middle\/entry\? \| y-5 \|/m, 'a newer image model does not hide an open row');
});

test('model levels: a model seen by one reader inferring alone sets no generation', () => {
  const a = { reader: 'model-a', answer: reply([['y-5', 'middle'], ['embed-9', 'other', 'inferred'], ['x-9', 'top', 'inferred']]) };
  const b = { reader: 'model-b', answer: reply([['y-5', 'entry']]) };
  const out = py(`import model_levels as m; print(json.dumps(m.table(${JSON.stringify(a)}, ${JSON.stringify(b)})))`);
  assert.match(out, /^\| middle\/entry\? \| y-5 \|/m);
});

test('model levels: a reply cannot forge a row: odd model IDs are dropped, quotes stay on one line', () => {
  const rows = [{ id: 'u-5\n| top | evil-9 | 0 / 0 | x | d |', level: 'top', certainty: 'stated', quotes: ['q'], deprecated: false },
    { id: 'p|q-5', level: 'top', certainty: 'stated', quotes: ['q'], deprecated: false },
    { id: { x: 1 }, level: 'top', certainty: 'stated', quotes: ['q'], deprecated: false },
    { id: 'x-5', level: 'top', certainty: 'stated', quotes: ['line one\nline | two'], deprecated: false }];
  const a = { reader: 'model-a', answer: JSON.stringify(rows) };
  const b = { reader: 'model-b', answer: JSON.stringify(rows) };
  const prices = { reader: 'model-a', answer: '[{"id": "x-5", "input": 1e400, "output": 1}]' };
  const out = py(`import model_levels as m; print(json.dumps(m.table(${JSON.stringify(a)}, ${JSON.stringify(b)}, ${JSON.stringify(prices)}, read_on="2026-12-13\\n| top | z |")))`);
  const lines = out.split('\n');
  assert.equal(lines.length, 3, out);
  assert.match(lines[2], /^\| top \| x-5 \| not found \| not found \| not found \|  \|  \| line one line \\\| two \| 2026-12-13[^|]*\|$/);
  assert.deepEqual(py('import model_levels as m; print(json.dumps(m.read_prices(json.dumps([{"id":"a-1","input":True,"output":1},{"id":"b-1","input":1,"output":2}]))))'), { 'b-1': [1, 2, null, null, null] });
  assert.deepEqual(py('import model_levels as m; print(json.dumps(m.read_prices(json.dumps([{"id":"c-1","input":1,"output":2,"cache_read":-1,"cache_write":True,"context_window":"1M"}]))))'), { 'c-1': [1, 2, null, null, null] }, 'odd cache prices and windows are no values');
  assert.deepEqual(py('import model_levels as m; print(json.dumps(m.read_extras(json.dumps([{"id":"a-1","default_effort":"x | y","long_prompt":{"above":5,"input":1}},{"id":"b-1","long_prompt":"no"}]))))'), { 'a-1': ['', ''], 'b-1': ['', ''] }, 'an odd effort and a half-given long price are left out');
});

test('model levels: the same reader is refused however it is spelled (letters and digits compared), and a reader must be named', () => {
  const ans = reply([['x-5', 'top']]);
  const dir = temp('dovestar-readers-');
  const run = (ra, rb) => {
    writeFileSync(join(dir, 'a.json'), JSON.stringify({ ...(ra === undefined ? {} : { reader: ra }), answer: ans }));
    writeFileSync(join(dir, 'b.json'), JSON.stringify({ ...(rb === undefined ? {} : { reader: rb }), answer: ans }));
    return cli('model_levels.py', ['table', join(dir, 'a.json'), join(dir, 'b.json')]);
  };
  for (const [ra, rb] of [['claude-opus-5', 'Claude-Opus-5 '], ['claude-opus-5', 'claude opus 5'], ['claude-opus-5.5', 'claude-opus-5-5'], ['claude-opus-5', 'claude-opus-5-20261101'], ['-', 'claude-opus-5'], ['claude-opus-5-5', 'claude-opus-5-5[1m]'], ['...', '???'], ['model-a', undefined], ['', undefined], ['  ', 'model-b']]) {
    const r = run(ra, rb);
    assert.equal(r.status, 1, `${ra} / ${rb}`);
    assert.doesNotMatch(r.stdout, /x-5/);
    assert.doesNotMatch(r.stderr, /Traceback/);
  }
  assert.equal(run('model-a', 'model-b').status, 0);
  writeFileSync(join(dir, 'a.json'), '[1]');
  const bad = cli('model_levels.py', ['table', join(dir, 'a.json'), join(dir, 'b.json')]);
  assert.equal(bad.status, 1);
  assert.doesNotMatch(bad.stderr, /Traceback/);
});

test('model levels: odd replies and odd files give a message, never a traceback or a wrong row', () => {
  const t = (a, b, prices = 'None') => py(`import model_levels as m; print(json.dumps(m.table(${JSON.stringify(a)}, ${JSON.stringify(b)}, ${prices})))`);
  const rowsA = [{ id: 'm-9', level: 'top', certainty: 'stated', quotes: ['a\\| b'], deprecated: true }, { id: 'm-5', level: ' TOP ', certainty: 'stated', quotes: ['q1', 'q2', 'q3', 'q4', 'q5', 'q6', 'q7'], deprecated: false }, { id: 'y-5', level: 'middle', certainty: 'stated', quotes: [], deprecated: false }];
  const rowsB = [{ id: 'm-9', level: 'top', certainty: 'stated', quotes: [], deprecated: true }, { id: 'm-5', level: 'top', certainty: 'stated', quotes: [], deprecated: false }, { id: 'y-5', level: 'entry', certainty: 'stated', quotes: [], deprecated: false }];
  const prices = JSON.stringify({ reader: 'x', answer: '[{"id":"m-5","input":-1,"output":2}]' });
  const out = t({ reader: 'a', answer: JSON.stringify(rowsA) }, { reader: 'b', answer: JSON.stringify(rowsB) }, prices);
  assert.match(out, /^\| top \| m-5 \| not found \| not found \| not found \|  \|  \| q1 \|/m, 'a deprecated m-9 sets no generation; level read without case; a negative price is no price');
  assert.match(out, /^\| middle\/entry\? \| y-5 \|/m, 'a deprecated m-9 does not hide an open row');
  const merged = py(`import model_levels as m; print(json.dumps(m.read_answer(${JSON.stringify(JSON.stringify(rowsA))})["m-5"]["quotes"]))`);
  assert.equal(merged.length, 6, 'quotes kept to six');
  const big = py(`import model_levels as m; print(json.dumps(m.read_prices('[{"id":"m-5","input":1${'0'.repeat(400)},"output":2}]')))`);
  assert.deepEqual(big, {});
  const dir = temp('dovestar-odd-');
  const write = (name, text) => { writeFileSync(join(dir, name), text); return join(dir, name); };
  const good = write('good.json', JSON.stringify({ reader: 'b', answer: '[]' }));
  for (const bad of [write('num.json', JSON.stringify({ reader: 'a', answer: 5 })), write('deep.json', '['.repeat(100000)), join(dir, 'missing.json')]) {
    const r = cli('model_levels.py', ['table', bad, good]);
    assert.equal(r.status, 1, bad);
    assert.doesNotMatch(r.stderr, /Traceback/, bad);
  }
  for (const vendorsFile of [write('v-bad.json', '{'), join(dir, 'v-missing.json'), write('v-list.json', '[]'), write('v-nodocs.json', '{"x": {"deprecations": "https://a.example"}}'), write('v-num.json', '5'), write('v-null.json', '{"x": null}'),
    write('v-strdocs.json', '{"x": {"docs": "https://a.example", "deprecations": "https://b.example"}}'), write('v-deep.json', '{"x":' + '['.repeat(100000)), write('v-intdocs.json', '{"x": {"docs": [1], "deprecations": "https://b.example"}}')]) {
    const r = cli('model_levels.py', ['--vendors', vendorsFile, 'prompt', 'x']);
    assert.notEqual(r.status, 0, vendorsFile);
    assert.doesNotMatch(r.stderr, /Traceback/, vendorsFile);
  }
  assert.equal(cli('model_levels.py', ['table', good, good, '--kept', '-3']).status, 2);
  assert.match(t({ reader: 'a', answer: JSON.stringify([{ id: 'q-5', level: 'top', certainty: 'stated', quotes: ['a\\| b'] }]) }, { reader: 'b', answer: JSON.stringify([{ id: 'q-5', level: 'top', certainty: 'stated', quotes: [] }]) }), /\| a\\\\\\\| b \|/, 'a backslash before a bar stays in its cell');
});

test('model levels: two answers from the same reader are refused', () => {
  const a = { reader: 'same', answer: reply([['x-5', 'top']]) };
  const r = spawnSync('python3', ['-I', '-B', '-c', `import sys; sys.path.insert(0, ${JSON.stringify(SCRIPTS)})\nimport model_levels as m\nm.table(${JSON.stringify(a)}, ${JSON.stringify(a)})`], { encoding: 'utf8' });
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /two different models/);
});

test('model levels: every vendor names its pages; the prompt reads only those; an unknown vendor is refused', () => {
  const vendors = JSON.parse(readFileSync(join(SCRIPTS, 'vendors.json'), 'utf8'));
  assert.deepEqual(Object.keys(vendors).sort(), ['anthropic', 'google', 'openai']);
  for (const [name, v] of Object.entries(vendors)) {
    for (const url of [...v.docs, v.deprecations, v.pricing, v.list_reference.url]) assert.match(url, /^https:\/\//, `${name}: ${url}`);
    const r = cli('model_levels.py', ['prompt', name]);
    assert.equal(r.status, 0, r.stderr);
    for (const url of [...v.docs, v.deprecations]) assert.ok(r.stdout.includes(url), `${name} prompt reads ${url}`);
    assert.match(r.stdout, /absence from the pages is not deprecation/);
    for (const n of v.notes || []) {
      assert.ok(r.stdout.includes(n), `${name} prompt carries its note: ${n}`);
      assert.doesNotMatch(n, /\blist\b/i, `${name}: readers see the pages, not the model list`);
    }
  }
  const bad = cli('model_levels.py', ['prompt', 'nowhere']);
  assert.equal(bad.status, 2);
  assert.match(bad.stderr, /unknown vendor/);
  const own = join(temp('dovestar-vendors-'), 'v.json');
  writeFileSync(own, JSON.stringify({ mine: { docs: ['https://example.org/models'], deprecations: 'https://example.org/old', pricing: 'https://example.org/p', list: { url: 'https://example.org/api' } } }));
  assert.match(cli('model_levels.py', ['--vendors', own, 'pages', 'mine']).stdout, /example\.org\/models/);
});

test('no model is named in the plugin\'s Markdown or agent headers: levels only (ladder, Model levels)', () => {
  const files = [];
  const walk = (d) => { for (const e of readdirSync(d, { withFileTypes: true })) { const p = join(d, e.name); if (e.isDirectory()) walk(p); else if (p.endsWith('.md')) files.push(p); } };
  walk(PLUGIN);
  const names = /\b(?:haiku|sonnet|opus|fable|mythos|gemini(?! CLI\b| chats?\b| extensions\b)|gpt-\d)\b/i;   // Gemini CLI, its command and Gemini chats are products
  for (const f of files.filter((p) => !p.includes(`${join('references', 'practices')}`))) {
    assert.doesNotMatch(readFileSync(f, 'utf8'), names, f);
  }
  for (const named of ['model: opus', 'Gemini 3 Pro', 'gemini-3-pro']) assert.match(named, names, 'the pattern catches a named model');
});

// ----- Settings bundle -----
// Runs with no CLAUDE_PLUGIN_DATA, as the skill's shell does: the script is told this chat's list.
function project() {
  const root = temp('dovestar-settings-');
  const data = join(root, 'data');
  mkdirSync(join(data, 'open-points'), { recursive: true });
  writeFileSync(join(data, 'open-points', 'chat-1.md'), '- [ ] a point\n');
  writeFileSync(join(data, 'open-points', 'other-project.md'), '- [ ] someone else\n');
  writeFileSync(join(data, 'errors.log'), 'secret path /home/me\n');
  mkdirSync(join(root, 'proj'));
  writeFileSync(join(root, 'proj', 'profile.md'), '# Profile\n\n## Caps\ndefaults\n');
  const env = { ...process.env, HOME: join(root, 'home') };
  delete env.CLAUDE_PLUGIN_DATA;
  const points = join(data, 'open-points', 'chat-1.md');
  // The data folder's, one per project, never the project's.
  const handoff = spawnSync('python3', ['-B', join(SCRIPTS, 'settings_bundle.py'), 'handoff-path', '--points', points, '--project', join(root, 'proj')],
    { encoding: 'utf8', env }).stdout.trim();
  mkdirSync(dirname(handoff), { recursive: true });
  writeFileSync(handoff, '# Handoff\n');
  return { root, env, data, handoff, profile: join(root, 'proj', 'profile.md'), points, out: join(root, 'bundle.json') };
}
const bundleCli = (p, args) => spawnSync('python3', ['-B', join(SCRIPTS, 'settings_bundle.py'), ...args], { encoding: 'utf8', env: p.env });
const exportTo = (p, out = p.out) => bundleCli(p, ['export', '--profile', p.profile, '--points', p.points, '--out', out]);
const importFrom = (p, ...more) => bundleCli(p, ['import', p.out, '--profile', p.profile, '--points', p.points, ...more]);
const edit = (p, change) => { const b = JSON.parse(readFileSync(p.out, 'utf8')); change(b); writeFileSync(p.out, JSON.stringify(b)); };

test('settings bundle: export holds the profile, this chat\'s list and the handoff; no other list, no error log', () => {
  const p = project();
  const r = exportTo(p);
  assert.equal(r.status, 0, r.stderr);
  const b = JSON.parse(readFileSync(p.out, 'utf8'));
  assert.equal(b.format, 'dovestar-settings');
  assert.match(b.profile, /## Caps/);
  assert.equal(b['open-points'], '- [ ] a point\n');
  assert.equal(b.handoff, '# Handoff\n');
  assert.doesNotMatch(readFileSync(p.out, 'utf8'), /someone else|secret path|errors\.log/);
  assert.match(r.stdout, /holds, as written: profile, open-points, handoff\./);
  assert.equal(existsSync(join(p.root, 'home')), false, 'no fallback data folder made');
  const bare = bundleCli(p, ['export', '--profile', p.profile, '--out', join(p.root, 'b3.json')]);
  assert.match(bare.stdout, /holds, as written: profile\./, 'without this chat\'s list there is no data folder, so no handoff');
});

test('settings bundle: import shows changes and writes nothing until sections are named', () => {
  const p = project();
  exportTo(p);
  edit(p, (b) => { b.profile = b.profile.replace('defaults', 'agents at once: 2'); b['open-points'] = '- [x] a point\n'; });
  const dry = importFrom(p);
  assert.equal(dry.status, 0, dry.stderr);
  assert.match(dry.stdout, /\+agents at once: 2/);
  assert.match(dry.stdout, /\+- \[x\] a point/);
  assert.match(readFileSync(p.profile, 'utf8'), /defaults/, 'nothing written by the dry run');
  const r = importFrom(p, '--apply', 'profile');
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /Written: .*profile\.md/);
  assert.match(readFileSync(p.profile, 'utf8'), /agents at once: 2/);
  assert.equal(readFileSync(p.points, 'utf8'), '- [ ] a point\n', 'only the named section');
  assert.equal(importFrom(p, '--apply', 'open-points').status, 0);
  assert.equal(readFileSync(p.points, 'utf8'), '- [x] a point\n');
  assert.equal(readFileSync(join(p.data, 'open-points', 'other-project.md'), 'utf8'), '- [ ] someone else\n');
});

test('settings bundle: the preview says what import really does, and names what this version does not know', () => {
  const p = project();
  exportTo(p);
  edit(p, (b) => { delete b.handoff; b.plugin_version = '9.9.9'; b.themes = { dark: true }; });
  const dry = importFrom(p);
  assert.equal(dry.status, 0, dry.stderr);
  assert.match(dry.stdout, /handoff: not in the bundle; kept as it is/);
  assert.doesNotMatch(dry.stdout, /^-# Handoff/m, 'no deletion shown for a file import keeps');
  assert.match(dry.stdout, /left out: themes/);
  assert.match(dry.stdout, /exported by plugin 9\.9\.9/);
  assert.equal(importFrom(p, '--apply', 'handoff').status, 0);
  assert.equal(readFileSync(p.handoff, 'utf8'), '# Handoff\n');
  assert.equal(existsSync(join(p.root, 'proj', 'handoff.md')), false, 'nothing written into the project');
});

test('settings bundle: the open-points list must be named, and must be an open-points list', () => {
  const p = project();
  exportTo(p);
  const without = bundleCli(p, ['import', p.out, '--profile', p.profile, '--apply', 'open-points']);
  assert.equal(without.status, 1);
  assert.match(without.stderr, /--points/);
  mkdirSync(join(p.root, 'docs', 'open-points'), { recursive: true });
  for (const bad of [p.profile, join(p.data, 'errors.log'), join(p.data, 'open-points', 'x.txt'), join(p.data, 'open-points', 'a b.md'), join(p.data, 'open-points', '..md')]) {
    const r = bundleCli(p, ['import', p.out, '--profile', p.profile, '--points', bad, '--apply', 'open-points']);
    assert.equal(r.status, 1, bad);
    assert.match(r.stderr, /not an open-points list/, bad);
  }
  assert.match(readFileSync(p.profile, 'utf8'), /# Profile/);
  const linked = join(p.root, 'linked', 'open-points');
  mkdirSync(join(p.root, 'linked'));
  symlinkSync(join(p.data, 'open-points'), linked);
  assert.equal(bundleCli(p, ['import', p.out, '--profile', p.profile, '--points', join(linked, 'chat-1.md'), '--apply', 'open-points']).status, 1, 'through a linked folder');
});

test('settings bundle: a bad bundle changes nothing, not even the sections that look fine', () => {
  const p = project();
  exportTo(p);
  const good = JSON.parse(readFileSync(p.out, 'utf8'));
  const cases = [{ profile: 123 }, { 'open-points': ['x'] }, { 'open-points': { 'chat-1.md': 'x' } }, { handoff: 5 }, { version: true }, { version: 2 }, { format: 'something-else' }];
  for (const change of cases) {
    writeFileSync(p.out, JSON.stringify({ ...good, ...change }));
    for (const args of [[], ['--apply', 'profile,open-points,handoff']]) {
      const r = importFrom(p, ...args);
      assert.equal(r.status, 1, JSON.stringify(change));
      assert.doesNotMatch(r.stderr, /Traceback/, JSON.stringify(change));
    }
    assert.equal(readFileSync(p.profile, 'utf8'), '# Profile\n\n## Caps\ndefaults\n', JSON.stringify(change));
    assert.equal(readFileSync(p.points, 'utf8'), '- [ ] a point\n');
  }
  writeFileSync(p.out, JSON.stringify({ ...good, profile: 'replaced\n' }));
  assert.equal(importFrom(p, '--apply', 'profile,everything').status, 1, 'an unknown section');
  assert.match(readFileSync(p.profile, 'utf8'), /# Profile/);
});

test('settings bundle: links are neither read nor written, and export never overwrites the profile', () => {
  const p = project();
  writeFileSync(join(p.root, 'elsewhere.md'), 'outside');
  const linkedList = join(p.data, 'open-points', 'linked.md');
  symlinkSync(join(p.root, 'elsewhere.md'), linkedList);
  exportTo(p);
  assert.equal(bundleCli(p, ['import', p.out, '--profile', p.profile, '--points', linkedList, '--apply', 'open-points']).status, 1);
  assert.equal(readFileSync(join(p.root, 'elsewhere.md'), 'utf8'), 'outside');
  assert.equal(bundleCli(p, ['export', '--profile', p.profile, '--points', linkedList, '--out', join(p.root, 'b2.json')]).status, 0);
  assert.equal(JSON.parse(readFileSync(join(p.root, 'b2.json'), 'utf8'))['open-points'], null, 'a linked list is not read');
  assert.equal(exportTo(p, p.profile).status, 1, 'export over the profile');
  symlinkSync(join(p.root, 'elsewhere.md'), join(p.root, 'out-link.json'));
  assert.equal(exportTo(p, join(p.root, 'out-link.json')).status, 1, 'export through a link');
  assert.equal(readFileSync(join(p.root, 'elsewhere.md'), 'utf8'), 'outside');
  assert.match(readFileSync(p.profile, 'utf8'), /# Profile/);
});

test('settings bundle: export never writes over a file it bundles, by any path, and needs a profile', () => {
  const p = project();
  mkdirSync(join(p.root, 'alias-parent'));
  symlinkSync(join(p.root, 'proj'), join(p.root, 'alias-parent', 'alias'));
  for (const out of [join(p.root, 'alias-parent', 'alias', 'profile.md'), p.handoff, p.points]) {
    const r = exportTo(p, out);
    assert.equal(r.status, 1, out);
    assert.doesNotMatch(r.stderr, /Traceback/);
  }
  assert.equal(readFileSync(p.profile, 'utf8'), '# Profile\n\n## Caps\ndefaults\n');
  assert.equal(readFileSync(p.handoff, 'utf8'), '# Handoff\n');
  assert.equal(readFileSync(p.points, 'utf8'), '- [ ] a point\n');
  assert.equal(bundleCli(p, ['export', '--profile', join(p.root, 'nowhere.md'), '--out', p.out]).status, 1, 'no profile');
  assert.equal(existsSync(p.out), false);
  exportTo(p);
  assert.equal(importFrom(p, '--apply', ',,').status, 1, 'no section named');
});

test('settings bundle: only plain files are written, never one file twice; export misses no other path', () => {
  const p = project();
  exportTo(p);
  edit(p, (b) => { b.profile = 'replaced\n'; });
  rmSync(p.handoff);
  mkdirSync(p.handoff);
  const r = importFrom(p, '--apply', 'profile,open-points,handoff');
  assert.equal(r.status, 1);
  assert.match(readFileSync(p.profile, 'utf8'), /# Profile/, 'checked before the first write');
  assert.equal(readFileSync(p.points, 'utf8'), '- [ ] a point\n');
  const q = project();
  linkSync(q.points, join(q.root, 'hard.json'));
  assert.equal(exportTo(q, join(q.root, 'hard.json')).status, 1, 'a hard link to the list');
  rmSync(q.handoff);
  assert.equal(exportTo(q, q.handoff).status, 1, 'where the handoff would go');
  assert.equal(spawnSync('mkfifo', [join(q.root, 'fifo')]).status, 0);
  assert.equal(exportTo(q, join(q.root, 'fifo')).status, 1, 'not a plain file');
  const twice = project();
  mkdirSync(join(twice.root, 'open-points'));
  const both = join(twice.root, 'open-points', 'profile.md');
  writeFileSync(both, '# Profile\n');
  assert.equal(bundleCli(twice, ['export', '--profile', both, '--points', both, '--out', twice.out]).status, 1, 'the list is the profile');
  writeFileSync(twice.out, JSON.stringify({ format: 'dovestar-settings', version: 1, profile: 'p\n', 'open-points': 'o\n' }));
  assert.equal(bundleCli(twice, ['import', twice.out, '--profile', both, '--points', both, '--apply', 'profile,open-points']).status, 1);
  assert.equal(readFileSync(both, 'utf8'), '# Profile\n');
});

test('settings bundle: the handoff is written only when named, and no temporary file is left', () => {
  const p = project();
  exportTo(p);
  edit(p, (b) => { b.handoff = '# New handoff\n'; });
  importFrom(p, '--apply', 'profile,open-points');
  assert.equal(readFileSync(p.handoff, 'utf8'), '# Handoff\n');
  importFrom(p, '--apply', 'handoff');
  assert.equal(readFileSync(p.handoff, 'utf8'), '# New handoff\n');
  assert.deepEqual(readdirSync(join(p.root, 'proj')).sort(), ['profile.md'], 'nothing beside the profile in the project');
  assert.ok(readdirSync(dirname(p.handoff)).every((n) => !n.includes('.tmp')), 'no temporary file left');
  const other = spawnSync('python3', ['-B', join(SCRIPTS, 'settings_bundle.py'), 'handoff-path', '--points', p.points, '--project', join(p.root, 'other')],
    { encoding: 'utf8', env: p.env }).stdout.trim();
  assert.notEqual(other, p.handoff, 'another project has its own handoff (card 0007)');
  assert.equal(dirname(other), dirname(p.handoff));
});

test('settings bundle: a link among the targets stops the import before the first write', () => {
  const p = project();
  exportTo(p);
  edit(p, (b) => { b.profile = 'replaced\n'; b.handoff = '# Through a link\n'; });
  writeFileSync(join(p.root, 'elsewhere.md'), 'outside');
  rmSync(p.handoff);
  symlinkSync(join(p.root, 'elsewhere.md'), p.handoff);
  const r = importFrom(p, '--apply', 'profile,handoff');
  assert.equal(r.status, 1);
  assert.match(readFileSync(p.profile, 'utf8'), /# Profile/, 'the profile, first in order, is not written either');
  assert.equal(readFileSync(join(p.root, 'elsewhere.md'), 'utf8'), 'outside');
});
