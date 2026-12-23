// Learned limits (decision 0033): what is known from use, and that nothing is said before enough was seen. How the hooks
// record it is in guards.test.js.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { SCRIPTS } from './guard-helpers.js';

const dir = mkdtempSync(join(tmpdir(), 'dovestar-limits-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const FILE = join(dir, 'limits.json');
const T0 = 1_800_000_000;
const env = { ...process.env, PYTHONPATH: SCRIPTS, CLAUDE_PLUGIN_DATA: dir, DOVESTAR_NOW: String(T0) };
const py = (code, given = null) => {
  const r = spawnSync('python3', ['-B', '-c', `import json,sys\nimport limits as l\ngiven=json.load(sys.stdin)\n${code}`], { input: JSON.stringify(given), encoding: 'utf8', env });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};
const MODELS = { entry: { model: 'claude-e', input: 1, output: 1, cacheRead: 1, cacheWrite: 1 } };
const run = (n, extra = {}) => ({ at: T0 - 100_000, agent: `a${n}`, role: 'tester', level: 'entry', tokens: n * 100, usd: n, recent: n, ...extra });
const main = join(dir, 'main.jsonl');
writeFileSync(main, `${JSON.stringify({ type: 'assistant', timestamp: new Date((T0 - 60) * 1000).toISOString(), message: { id: 'x', model: 'claude-e', usage: { input_tokens: 2_000_000 } } })}\n`);
const known = (stored, { caps, transcript = main } = {}) => {
  if (stored !== undefined) writeFileSync(FILE, typeof stored === 'string' ? stored : JSON.stringify(stored));
  return py('print(json.dumps(l.known(given[0], {"referenceClass": {"minimum": 5}}, given[1])))', [{ models: MODELS, caps }, transcript]);
};
const NOTHING = { learned: false, runs: {}, notOffered: [], left: null, window: null, seen: { runs: 0, hits: 0 } };

test('nothing is known from no file, an unreadable one, or too few observations', () => {
  rmSync(FILE, { force: true });
  assert.deepEqual(known(undefined), NOTHING);
  for (const odd of ['{broken', '[]', '5', '{"runs": 5, "hits": [null, {"at": "x"}]}']) assert.deepEqual(known(odd), NOTHING, odd);
  assert.deepEqual(known(`${'['.repeat(100_000)}`), NOTHING, 'nested past reading');
  assert.deepEqual(known({ runs: [1, 2, 3, 4].map((n) => run(n)), hits: [] }), { ...NOTHING, seen: { runs: 4, hits: 0 } });
  const odd = [run(1, { at: T0 + 5 }), run(1, { at: T0 - 31 * 86_400 }), run(1, { at: true })];
  assert.equal(known({ runs: odd, hits: [] }).seen.runs, 0, 'in the future, too old, no time');
  writeFileSync(FILE, `{"runs": [${Array(5).fill(`{"at": ${T0 - 9}, "level": "entry", "tokens": 1${'0'.repeat(400)}}`).join()}]}`);
  assert.deepEqual(known(undefined).runs, {}, 'a number past any count is damage');
});

test('five runs of a level give its median; a price missing from some is no price', () => {
  const runs = [5, 1, 3, 2, 4].map((n) => run(n));
  assert.deepEqual(known({ runs, hits: [] }).runs, { entry: { tokens: 300, usd: 3, seen: 5 } });
  assert.deepEqual(known({ runs: [...runs.slice(1), run(9, { usd: null })], hits: [] }).runs, { entry: { tokens: 300, usd: null, seen: 5 } });
});

test('a level asked for five times running and never given is taken as not offered, until it is given', () => {
  const start = (n, given) => ({ at: T0 - 100 + n, level: 'top', given });
  const never = [1, 2, 3, 4, 5].map((n) => start(n, false));
  assert.deepEqual(known({ starts: never }).notOffered, ['top']);
  assert.deepEqual(known({ starts: [...never, start(6, true)] }).notOffered, []);
  assert.deepEqual(known({ starts: never.slice(1) }).notOffered, []);
  assert.deepEqual(known({ starts: never.map((s) => ({ ...s, at: s.at - 31 * 86_400 })) }).notOffered, [], 'forgotten after 30 days');
});

test('note_start: a model no row names says nothing, since an alias may have moved to a newer one', () => {
  const starts = (asked, given, models = { entry: { model: 'claude-e' }, middle: { model: 'claude-m' }, own: {} }) => { rmSync(FILE, { force: true }); return py('l.note_start(*given)\nprint(json.dumps([[s["level"], s["given"]] for s in l.load()["starts"]]))', [asked, given, models]); };
  assert.deepEqual(starts(['middle'], 'claude-m-1'), [['middle', true]]);
  assert.deepEqual(starts(['middle'], 'claude-e-1'), [['middle', false]]);
  assert.deepEqual(starts(['middle'], 'claude-new'), []);
  assert.deepEqual(starts([], 'claude-e'), []);
  assert.deepEqual(starts(['own'], 'claude-e'), []);
  assert.deepEqual(starts(['entry', 'middle'], 'claude-l', { entry: { model: 'claude-e' }, middle: { model: 'claude-m' }, lite: { model: 'claude-l' } }), [], 'which of two models an alias asked for is not known');
  assert.deepEqual(starts(['top', 'middle'], 'claude-e', { entry: { model: 'claude-e' }, top: { start: 'm' }, middle: { model: 'claude-m', start: 'm' } }), [], 'a row with no model: which was asked for is not known');
  assert.deepEqual(starts(['middle'], 'claude-opus-5-7', { entry: { model: 'claude-opus-5', start: 'opus' }, middle: { model: 'claude-opus-5-6', start: 'opus' } }), [], 'a newer model of the family');
  assert.deepEqual(starts(['top', 'middle'], 'claude-m', { top: { model: 'claude-m[1m]' }, middle: { model: 'claude-m' } }), [['top', true], ['middle', true]], 'one model, a context size aside');
  const family = { entry: { model: 'claude-o-5' }, middle: { model: 'claude-o-5-6' } };
  assert.deepEqual(starts(['entry'], 'claude-o-5-6', family), [['entry', false]], 'the longest ID names the row');
  assert.deepEqual(starts(['entry', 'middle'], 'claude-o-5-6', family), [['middle', true]], 'one of the rows an alias names was given: nothing of the other');
});

test("five windows that ran out give a window's budget, and what is left of the present one", () => {
  const hits = [30, 10, 20, 50, 40].map((usd, i) => ({ at: T0 - (i + 2) * 86_400, usd }));
  const found = known({ runs: [run(7, { at: T0 - 60 }), run(9)], hits });
  assert.deepEqual([found.window, found.left, found.learned, found.seen.hits], [30, 30 - 7 - 2, true, 5], "the session's 2 and the recent agent's 7");
  const reopened = [...hits.slice(1), { at: T0 - 90, usd: 30 }];
  assert.equal(known({ runs: [run(7, { at: T0 - 3600 })], hits: reopened }).left, 30 - 2, 'counted from the last limit: the work before it is not');
  assert.equal(known({ runs: [run(7, { at: T0 - 60, usd: 7, recent: 1 })], hits }).left, 30 - 1 - 2, "a resumed agent's older work is not in the window");
  assert.equal(known({ runs: [run(90, { at: T0 - 60 })], hits }).left, 0, 'never below nothing');
  assert.equal(known({ runs: [run(1, { at: T0 - 60, recent: null })], hits }).left, null, 'an agent with no price: what is left is unknown');
  assert.equal(known({ runs: [], hits }, { transcript: join(dir, 'gone') }).left, null);
  assert.deepEqual(known({ runs: [], hits }, { caps: { learned: false } }), NOTHING, 'turned off');
});

test("an agent's work before the last limit isn't counted after it", () => {
  writeFileSync(FILE, JSON.stringify({ hits: [{ at: T0 - 1800, usd: 5 }] }));
  const use = (at, input) => ({ model: 'claude-e', at, input, output: 0, cacheRead: 0, cacheWrite: 0 });
  assert.equal(py('l.note_run("a", given[0], given[1], {"role": "tester", "effort": None}, {})\nprint(json.dumps(l.load()["runs"][0]["recent"]))', [[use(T0 - 3600, 9_000_000), use(T0 - 60, 1_000_000)], MODELS]), 1);
});

test("the file keeps the newest observations, and no name the user gave", () => {
  rmSync(FILE, { force: true });
  assert.equal(py('l.note_run("a", [{"model": "claude-e", "input": 1, "output": 0, "cacheRead": 0, "cacheWrite": 0, "at": None}], given, {"role": "my own agent", "effort": None}, {})\nprint(json.dumps(l.load()["runs"][0]["role"]))', MODELS), 'other');
  rmSync(FILE, { force: true });
  py('for i in range(l.KEPT + 5):\n  l.note_run(f"a{i}", [{"model": "claude-e", "input": i, "output": 0, "cacheRead": 0, "cacheWrite": 0, "at": None}], given, {"role": "tester" if i else "my own agent", "effort": None}, {})\nl.note_run("empty", [], given, {}, {})\nprint("0")', MODELS);
  const { runs } = JSON.parse(readFileSync(FILE, 'utf8'));
  assert.deepEqual([runs.length, runs[0].agent, runs.at(-1).agent], [300, 'a5', 'a304']);
  assert.deepEqual(Object.keys(runs[0]).sort(), ['agent', 'at', 'effort', 'level', 'recent', 'role', 'tokens', 'usd']);
});

test('the command line reads beside the state file, with no data folder in its environment', () => {
  const project = join(dir, 'project');
  const data = join(dir, 'real-data');
  for (const d of [project, join(data, 'state')]) mkdirSync(d, { recursive: true });
  const priced = join(dir, 'priced.jsonl');
  writeFileSync(priced, readFileSync(main, 'utf8').replace('claude-e', 'claude-sonnet-5-6'));
  writeFileSync(join(data, 'limits.json'), JSON.stringify({ hits: [1, 2, 3, 4, 5].map((n) => ({ at: T0 - n * 86_400, usd: 5 })) }));
  const state = join(data, 'state', 's.json');
  writeFileSync(state, JSON.stringify({ transcript: priced }));
  const { CLAUDE_PLUGIN_DATA: _, ...bare } = env;
  const cli = (...args) => spawnSync('python3', ['-B', join(SCRIPTS, 'guard_state.py'), 'limits', ...args], { encoding: 'utf8', env: bare });
  const shown = cli('--file', state, '--project', project);
  assert.equal(shown.status, 0, shown.stderr);
  assert.deepEqual([JSON.parse(shown.stdout).left, JSON.parse(shown.stdout).seen.hits], [1, 5]);
  assert.equal(JSON.parse(cli('--file', join(data, 'state', 'none.json'), '--project', project).stdout).left, null, 'a chat with no state: what is left is not known');
  for (const args of [[], ['--file'], ['--other', 'x'], [`--file=${state}`]]) assert.equal(cli(...args).status, 2, args.join(' '));
});
