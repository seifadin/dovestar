// Levels for a model at an effort (decision 0032): the level, the effort a role runs at, the price of a request, and
// what the host adapter reads of a model, an effort, a transcript's usage and an administrator's policy.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { SCRIPTS } from './guard-helpers.js';

const dir = mkdtempSync(join(tmpdir(), 'dovestar-levels-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const py = (code, given = null, env = {}) => {
  const r = spawnSync('python3', ['-B', '-c', `import json,sys\nimport hosts, levels, profile_snapshot\nh=hosts.current()\ngiven=json.load(sys.stdin)\n${code}`], { input: JSON.stringify(given), encoding: 'utf8', env: { ...process.env, CLAUDE_CODE_EFFORT_LEVEL: '', PYTHONPATH: SCRIPTS, ...env } });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};
const SHIPPED = JSON.parse(readFileSync(join(SCRIPTS, 'models.json'), 'utf8')).levels;

test('level_of: an effort moves a model only where its row says so, one step at most, never to top', () => {
  const level = (efforts, effort, model = 'm-l') => py('print(json.dumps(levels.level_of(*given)))', [{ lite: { model: 'm-l', efforts }, middle: { model: 'm-m', efforts } }, model, effort]);
  assert.equal(level({ xhigh: 'entry' }, 'xhigh'), 'entry');
  assert.equal(level({ xhigh: 'entry' }, 'high'), 'lite', 'another effort');
  assert.equal(level({ xhigh: 'middle' }, 'xhigh'), 'lite', 'two steps');
  assert.equal(level({ max: 'top' }, 'max', 'm-m'), 'middle', 'never to top');
  assert.equal(level({ max: 'nonsense' }, 'max'), 'lite');
  assert.equal(level('odd', 'max'), 'lite');
  assert.equal(level({ xhigh: 'entry' }, null), 'lite', 'no effort known');
  assert.equal(level({}, 'high', 'other'), null);
});

test('named: a value names its own row before another that it holds; otherwise as 0.8.0 did, by the alias it holds', () => {
  const named = (models, given, family = true) => py('print(json.dumps(levels.named(*given)))', [models, given, family]);
  const gpt = { middle: { model: 'gpt-5', start: 'gpt-5' }, lite: { model: 'gpt-5-mini-2026-01-01', start: 'gpt-5-mini' } };
  assert.deepEqual([named(gpt, 'gpt-5-mini'), named(gpt, 'gpt-5'), named({ ...gpt, lite: { start: 'gpt-5-mini' } }, 'gpt-5-mini')], [['lite'], ['middle'], ['lite']]);
  for (const row of [{ model: 'claude-opus-5-6', start: 'opus[1m]' }, { model: 'claude-opus-5-6[1m]', start: 'claude-opus-5-6[1m]' }, { model: 'claude-opus-5-6[1m]' }]) assert.deepEqual(named({ middle: row }, row.start ?? row.model), ['middle']);
  const byStart = { middle: { model: 'claude-opus-5-6-20261101', start: 'claude-opus-5-6' }, entry: { model: 'claude-opus-5', start: 'claude-opus-5' } };
  assert.deepEqual([named(byStart, 'claude-opus-5-6-20261201'), named(byStart, 'claude-opus-5-1')], [['middle'], ['entry']], 'a start value that is a whole ID counts as one');
  assert.deepEqual(named({ middle: { model: 'claude-opus-5', start: 'opus' } }, 'opusplan', false), [], 'an alias does not');
  const two = { entry: { model: 'claude-opus-5', start: 'opus' }, middle: { model: 'claude-opus-5-6', start: 'opus' }, odd: 5, none: { start: 7 } };
  assert.deepEqual([named(two, 'claude-opus-5'), named(two, 'claude-opus-5-6-20261201'), named(two, 'OPUS'), named(two, 'claude-opus-4-8')], [['entry'], ['middle'], ['entry', 'middle'], ['entry', 'middle']]);
  assert.deepEqual([named(two, 'claude-opus-4-8', false), named(two, 'opus', false), named(two, ''), named(two, ['opus'])], [[], ['entry', 'middle'], [], []]);
  const agree = py(`ok = []
for value in given:
    for level, row in ${JSON.stringify(SHIPPED).replaceAll('null', 'None')}.items():
        old = value in (row["start"], row["model"]) or row["start"] in value
        ok.append(old == (level in levels.named(${JSON.stringify(SHIPPED)}, value)))
print(json.dumps(all(ok)))`, ['opus', 'sonnet', 'haiku', 'fable', 'claude-opus-5-6', 'claude-opus-4-8', 'claude-haiku-4-5@20251001', 'us.anthropic.claude-sonnet-5-6-v1:0', 'opus[1m]', 'opusplan', 'inherit', 'gpt-5', 'my-opus-deployment-2']);
  assert.equal(agree, true, 'on the built-in rows, the verdict of 0.8.0');
});

test('row_of: the longest whole ID decides, a start value that is one included, as for named', () => {
  const row = (models, model) => py('print(json.dumps(levels.row_of(*given)[0]))', [models, model]);
  const byStart = { middle: { model: 'claude-opus-5-6-20261101', start: 'claude-opus-5-6' }, entry: { model: 'claude-opus-5', start: 'opus' } };
  assert.deepEqual([row(byStart, 'claude-opus-5-6-20261201'), row(byStart, 'claude-opus-5-1'), row(byStart, 'other'), row(byStart, null)], ['middle', 'entry', null, null]);
});

test('runs_row: a row with no model is compared by its start value, and a damaged one is no other', () => {
  const runs = (models, model, level) => py('models, model, level = given\nprint(json.dumps(levels.runs_row(models, model, models[level])))', [models, model, level]);
  const blank = { lite: { start: 'claude-haiku-5-5' }, entry: { model: '', start: 'claude-sonnet-5-6' } };
  assert.deepEqual([runs(blank, 'claude-sonnet-5-6', 'lite'), runs(blank, 'claude-sonnet-5-6', 'entry'), runs(blank, 'claude-haiku-5-5-20261001', 'lite')], [false, true, true]);
});

test('keeping: the effort wanted, else the default, else the nearest below, else the nearest above', () => {
  const keep = (row, wanted, highest = null) => py('from checks import agent_start\nprint(json.dumps(agent_start.keeping("lite", *given)))', [row, wanted, highest]);
  const above = { model: 'm', effort: 'low', efforts: { low: 'entry', medium: 'entry' } };
  assert.equal(keep(above, 'low'), 'high', 'nothing below the wanted one keeps the level: the nearest above');
  assert.equal(keep(above, 'low', 'medium'), null, 'none within the highest allowed');
  assert.equal(keep({ model: 'm', effort: 'high', efforts: { xhigh: 'entry' } }, 'xhigh'), 'high');
  assert.equal(keep({ model: 'm', efforts: { xhigh: 'entry', high: 'entry' } }, 'xhigh'), 'medium');
});

test('the shipped rows: each gives its default effort, and none moves a level by effort', () => {
  for (const [name, row] of Object.entries(SHIPPED)) {
    assert.equal(row.effort, 'medium', name);
    assert.equal(row.efforts, undefined, `${name}: a move needs the vendor's own comparison (decision 0032)`);
  }
});

test('effort_for: high for a checker of high-risk parts, else the default; the project may choose', () => {
  const effort = (role, high, row = { effort: 'medium' }, chosen = null) => py('print(json.dumps(levels.effort_for(*given)))', [role, high, row, chosen]);
  for (const role of ['tester', 'visual-checker', 'reviewer', 'auditor']) assert.deepEqual([effort(role, true), effort(role, false)], ['high', 'medium'], role);
  assert.equal(effort('developer', true), 'medium');
  assert.equal(effort('developer', true, {}), null, 'a row with no default says nothing');
  assert.equal(effort('reviewer', true, { effort: 'medium' }, { reviewer: 'low' }), 'low');
  assert.deepEqual(py('print(json.dumps([levels.capped("high", None, "medium"), levels.capped("low", "high"), levels.capped("max", "odd")]))'), ['medium', 'low', 'max']);
});

test('cost: a request past the length takes the long-prompt prices for all its tokens, cache reads counted in it', () => {
  const cost = (row, usage) => py('print(json.dumps(levels.cost(*given)))', [row, { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, ...usage }]);
  const near = (got, want) => assert.ok(Math.abs(got - want) < 1e-9, `${got} against ${want}`);
  near(cost(SHIPPED.lite, { input: 100_000 }), 0.01);
  near(cost(SHIPPED.lite, { input: 1000, cacheRead: 100_000, output: 1000 }), 0.0005 + 0.005 + 0.0025);
  near(cost(SHIPPED.middle, { input: 1_000_000 }), 4);
  assert.equal(cost({ input: 1 }, { output: 5 }), null, 'a missing price is no price');
  assert.equal(cost({ input: 1 }, { input: 5 }), 0.000005);
});

test('an overrides row: its efforts and long prices are read, and what it leaves out of a shipped model stays', () => {
  const head = '| Level | Model | Price in / out (USD per 1M tokens) | Default effort | Level at effort | Past a prompt length (tokens: in / out, cache read / write) | Start value |\n|---|---|---|---|---|---|---|';
  const rows = (text) => py('print(json.dumps(profile_snapshot.layered(given)["models"]))', `## Models\n\n${head}\n${text}\n`);
  const own = rows('| lite | other-1 | 1 / 2 | High | xhigh: entry, odd: top | 100K: 3 / 4, 0.5 / 6 | o |').lite;
  assert.deepEqual([own.effort, own.efforts, own.longPrompt], ['high', { xhigh: 'entry' }, { above: 100_000, input: 3, output: 4, cacheRead: 0.5, cacheWrite: 6 }]);
  const same = rows(`| lite | ${SHIPPED.lite.model} | 1 / 2 |  |  | 100K: 3 / 4 | haiku |`).lite;
  assert.deepEqual([same.effort, same.longPrompt, same.input], ['medium', SHIPPED.lite.longPrompt, 1], 'a half-given cell is none');
  assert.equal(rows('| lite | other-1 | 1 / 2 |  |  |  | o |').lite.effort, undefined, "another model's defaults aren't taken");
});

test('caps: each line of the settings skill is read; the others are named', () => {
  const caps = (text) => py('print(json.dumps(profile_snapshot.parse(given)["caps"]))', `## Caps\n\n${text}\n`);
  assert.deepEqual(caps('- Level of the reviewer: top\n- Effort of tester: max\n- Levels allowed: middle, entry\n- Highest effort: high\n- Agent runs: 9\n- Budget in tokens: 2M\n- Budget in USD: $5.50\n- Learned limits: off\n- Vulnerability check: off\n- Agents running at once: 2\n- Stall time: 5 minutes'),
    { roleLevels: { reviewer: 'top' }, roleEfforts: { tester: 'max' }, levels: ['middle', 'entry'], effort: 'high', agentRuns: 9, tokens: 2_000_000, usd: 5.5, learned: false, vulnerabilities: false });
  assert.deepEqual(caps('- Levels allowed: best\n- Budget in USD: lots'), { unread: ['Levels allowed: best', 'Budget in USD: lots'] });
  assert.deepEqual([caps('- Vulnerability check: on'), caps('- Vulnerability check: off (for now)'), caps('- Vulnerability check: sometimes')], [{ vulnerabilities: true }, { vulnerabilities: false }, { unread: ['Vulnerability check: sometimes'] }]);
  assert.deepEqual(caps('- Effort of the reviwer: low\n- `Level of tester`: middle'), { unread: ['Effort of the reviwer: low'], roleLevels: { tester: 'middle' } }, 'a role that is none is named');
  assert.deepEqual(caps('none'), {});
});

test('the adapter: the model and effort really used, and the effort a call asks', () => {
  const read = (event) => py('e=h.read(given)\nprint(json.dumps([e.model, e.effort, e.started_effort, e.limited, e.agent_transcript]))', event);
  assert.deepEqual(read({ model: 'm', effort: { level: 'high' }, tool_input: { effort: 'low' }, error: 'rate_limit', agent_transcript_path: '/t' }), ['m', 'high', 'low', true, '/t']);
  assert.deepEqual(read({ model: 5, effort: 'high', tool_input: null, error: 'server_error' }), [null, null, null, false, null]);
  assert.deepEqual(py('print(json.dumps(h.forced_effort()))', null, { CLAUDE_CODE_EFFORT_LEVEL: ' High ' }), 'high');
  assert.equal(py('print(json.dumps(h.forced_effort()))', null, { CLAUDE_CODE_EFFORT_LEVEL: 'auto' }), null);
});

test("usage: the main transcript leaves subagents out, a subagent's own is read whole, and a time bounds both", () => {
  const line = (id, input, extra = {}) => JSON.stringify({ type: 'assistant', timestamp: '2026-12-23T01:00:00.000Z', message: { id, model: 'm', usage: { input_tokens: input, output_tokens: 2, cache_read_input_tokens: true } }, ...extra });
  const f = join(dir, 't.jsonl');
  writeFileSync(f, [line('a', 1), line('a', 3), line('b', 5, { isSidechain: true }), line('c', 7, { timestamp: 'odd' }), '{broken'].join('\n'));
  const usage = (...args) => py('print(json.dumps([u["input"] for u in h.usage(*given)]))', [f, ...args]);
  assert.deepEqual(usage(), [3, 7]);
  assert.deepEqual(usage(0, true), [3, 5, 7]);
  assert.deepEqual(usage(Date.parse('2026-12-23T00:59:00Z') / 1000), [3], 'a line with no time is left out of a bounded sum');
  assert.deepEqual(usage(Date.parse('2026-12-23T01:01:00Z') / 1000), []);
  assert.deepEqual(py('print(json.dumps(h.usage(given)[0]))', f), { model: 'm', at: Date.parse('2026-12-23T01:00:00Z') / 1000, input: 3, cacheRead: 0, cacheWrite: 0, output: 2 });
  assert.equal(py('print(json.dumps(h.usage(given)))', join(dir, 'none')), null);
  const once = py('import builtins\nreal, opened = builtins.open, []\nbuiltins.open = lambda p, *a, **k: (opened.append(p), real(p, *a, **k))[1]\nh.turns(given); h.usage(given); h.turns(given)\nprint(json.dumps(len([p for p in opened if p == given])))', f);
  assert.equal(once, 1, 'one hook reads a transcript once');
  const huge = join(dir, 'huge.jsonl');
  writeFileSync(huge, `{"type":"assistant","message":{"id":"x","model":"m","usage":{"input_tokens":1${'0'.repeat(400)},"output_tokens":4}}}`);
  assert.deepEqual(py('print(json.dumps([[u["input"], u["output"]] for u in h.usage(given)]))', huge), [[0, 4]], 'damage counts as none');
});

test("policy: an administrator's files are combined as the host combines them; none, or a broken one, says nothing", () => {
  const policy = (folder) => py('print(json.dumps(h.policy(given)))', folder);
  assert.deepEqual(policy(join(dir, 'none')), { models: null, denied: null, effort: null });
  const at = join(dir, 'policy[1]');
  mkdirSync(join(at, 'managed-settings.d'), { recursive: true });
  writeFileSync(join(at, 'managed-settings.json'), JSON.stringify({ availableModels: ['sonnet'], maxEffortLevel: 'max' }));
  writeFileSync(join(at, 'managed-settings.d', '10-a.json'), JSON.stringify({ availableModels: ['haiku', 5], maxEffortLevel: 'high', deniedModels: ['claude-opus-5-5'] }));
  writeFileSync(join(at, 'managed-settings.d', '20-b.json'), '{broken');
  writeFileSync(join(at, 'managed-settings.d', '.hidden.json'), JSON.stringify({ maxEffortLevel: 'low' }));
  assert.deepEqual(policy(at), { models: ['sonnet', 'haiku'], denied: ['claude-opus-5-5'], effort: 'high' });
});
