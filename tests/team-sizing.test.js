// Team sizing (decision 0033): the ladder's team for a piece of work, and the best one within a budget. Levels only.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { SCRIPTS, plan } from './guard-helpers.js';

const dir = mkdtempSync(join(tmpdir(), 'dovestar-team-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const env = { ...process.env, PYTHONPATH: SCRIPTS, CLAUDE_PLUGIN_DATA: join(dir, 'data'), CLAUDE_PROJECT_DIR: dir };
const py = (code, given) => {
  const r = spawnSync('python3', ['-B', '-c', `import json,sys\nimport team_sizing as t\ngiven=json.load(sys.stdin)\n${code}`], { input: JSON.stringify(given), encoding: 'utf8', env });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};
const MODELS = { top: { model: 'claude-t-1', start: 't', effort: 'medium' }, middle: { model: 'claude-m-1', start: 'm', effort: 'medium' }, entry: { model: 'claude-e-1', start: 'e', effort: 'medium' }, lite: { model: 'claude-l-1', start: 'l', effort: 'low' } };
const sized = (size, risk = 'normal', visible = false) => plan({ size, parts: [{ ...plan().parts[0], risk }], scores: { ...plan().scores, visible } });
const need = (p, profile = {}, ...rest) => py('print(json.dumps([[m["role"], m["level"], m["effort"], m["runs"]] for m in t.need(*given)]))', [p, { models: MODELS, ...profile }, ...rest]);
const ALL = ['lite', 'entry', 'middle', 'top'];
const COSTS = { lite: { tokens: 10, usd: 1 }, entry: { tokens: 10, usd: 2 }, middle: { tokens: 10, usd: 4 }, top: { tokens: 10, usd: 8 } };
const member = (role, level, runs = 1, extra = {}) => ({ role, level, effort: 'medium', runs, set: [], ...extra });
const TEAM = [member('developer', 'entry'), member('tester', 'entry', 2), member('reviewer', 'middle', 2)];
const best = ({ team = TEAM, budget = {}, costs = COSTS, allowed = ALL, high = false }) => py('b=given["budget"]\nprint(json.dumps(t.best(given["team"], t.Rules({"runs": b.get("runs"), "tokens": b.get("tokens"), "usd": b.get("usd")}, given["costs"], given["allowed"], given["high"], given["models"], (None, None)))))', { team, budget, costs, allowed, high, models: MODELS });
const levelsOf = (found) => found.team.map((m) => m.level);

test('need: the roles of each size, by the ladder', () => {
  assert.deepEqual(need(sized('XS')), []);
  assert.deepEqual(need(sized('S')), [['reviewer', 'middle', 'medium', 2]]);
  assert.deepEqual(need(sized('M')), [['tester', 'entry', 'medium', 2], ['reviewer', 'middle', 'medium', 2]]);
  assert.deepEqual(need(sized('M', 'high')), [['tester', 'middle', 'high', 2], ['reviewer', 'middle', 'high', 2]]);
  assert.deepEqual(need(sized('L', 'normal', true), {}, 2, 1).map((m) => [m[0], m[3]]), [['explorer', 1], ['researcher', 1], ['orchestrator', 1], ['developer', 2], ['tester', 2], ['visual-checker', 2], ['reviewer', 2], ['auditor', 2]]);
  assert.ok(!need(sized('L'), {}, 0, 0, true).some((m) => ['explorer', 'visual-checker', 'developer'].includes(m[0])));
  assert.deepEqual(need(sized('S'), { caps: { roleLevels: { reviewer: 'top' }, roleEfforts: { reviewer: 'max' } } }), [['reviewer', 'top', 'max', 2]]);
  assert.deepEqual(need(sized('M', 'high'), { caps: { effort: 'medium' } }).map((m) => m[2]), ['medium', 'medium'], 'no agent above the highest effort');
});

test("the roles and levels here are the ladder's own", () => {
  const ladder = readFileSync(join(SCRIPTS, '..', 'skills', 'plan', 'references', 'ladder.md'), 'utf8');
  const row = (level) => ladder.match(new RegExp(`^\\| \\*\\*${level}\\*\\* \\|.*$`, 'm'))[0];
  for (const [role, level] of Object.entries(py('print(json.dumps(t.ROLE_LEVELS))', null))) assert.ok(row(level).includes(`\`${role}\``), `${role} on ${level}`);
});

test('best: within the budget nothing changes; past it, the roles that check go last and independent checks never below middle', () => {
  assert.deepEqual([best({ budget: { usd: 14 } }).fits, best({ budget: { usd: 14 } }).changes], [true, []]);
  const less = best({ budget: { usd: 13 } });
  assert.deepEqual([less.fits, levelsOf(less), less.total.usd], [true, ['lite', 'entry', 'middle'], 13]);
  assert.equal(less.team[0].effort, 'low', "the new level's own default effort");
  assert.deepEqual(levelsOf(best({ budget: { usd: 11 } })), ['lite', 'lite', 'middle']);
  const never = best({ budget: { usd: 5 } });
  assert.deepEqual([never.fits, levelsOf(never)], [false, ['lite', 'lite', 'middle']]);
  assert.match(never.over[0], /^USD at list price 11 against 5$/);
  assert.deepEqual(levelsOf(best({ team: [member('tester', 'middle', 2, { effort: 'high' })], budget: { usd: 1 }, high: true })), ['middle'], 'a high-risk check stays');
});

test('best: a level not allowed is replaced, never by top; a role no level can fill is named', () => {
  const up = best({ allowed: ['middle', 'top'] });
  assert.deepEqual([levelsOf(up), up.fits], [['middle', 'middle', 'middle'], null], 'nothing to compare: no verdict');
  assert.deepEqual(levelsOf(best({ allowed: ['lite', 'middle'] })), ['lite', 'lite', 'middle']);
  assert.deepEqual(best({ allowed: ['entry', 'top'] }).missing, ['reviewer']);
  const top = best({ team: [member('reviewer', 'top')] });
  assert.deepEqual([levelsOf(top), top.changes], [['top'], []], "the owner's own choice of top stays while it fits");
});

test('best: a change is made only when it is known to help', () => {
  const runs = best({ budget: { runs: 4 } });
  assert.deepEqual([runs.fits, runs.changes], [false, []], 'a lower level makes no fewer runs');
  const unknown = best({ budget: { usd: 13, runs: 99 }, costs: { entry: COSTS.entry, middle: COSTS.middle } });
  assert.deepEqual([unknown.fits, unknown.changes], [false, []], 'what lite costs is not known: it is not taken for free');
  assert.deepEqual(best({ budget: { tokens: 40 } }).changes, [], 'lite takes as many tokens');
  assert.equal(best({ budget: { usd: 99, tokens: 99 }, costs: { entry: { usd: 2 }, middle: { usd: 4 } } }).fits, null, 'one measure unknown: it can not be told');
});

test("best: what the owner set stays, and a plan's own lower choice is not raised", () => {
  const own = best({ team: [member('reviewer', 'entry', 2, { set: ['level'] }), member('developer', 'middle', 1, { set: ['level', 'effort'], effort: 'max' })], budget: { usd: 1 } });
  assert.deepEqual([levelsOf(own), own.changes], [['entry', 'middle'], []]);
  assert.deepEqual(best({ team: [member('reviewer', 'entry', 2)] }).changes, []);
  const barred = best({ team: [member('reviewer', 'top', 2, { set: ['level'] })], allowed: ['lite', 'entry', 'middle'] });
  assert.deepEqual([levelsOf(barred), barred.missing], [['middle'], []], 'his choice may not be used: the nearest that may');
  assert.deepEqual(levelsOf(best({ team: [member('developer', 'top', 1, { set: ['level'] })], allowed: ['lite', 'entry', 'middle'], budget: { usd: 1 } })), ['lite'], 'replaced, it may go down further');
  const kept = best({ team: [member('developer', 'entry', 1, { set: ['effort'], effort: 'max' })], budget: { usd: 1 } });
  assert.deepEqual([kept.team[0].level, kept.team[0].effort], ['lite', 'max']);
});

test('over: large and nearly equal numbers can be told apart', () => {
  const over = (taken, most) => py('print(json.dumps(t.over({"runs": None, "tokens": given[0], "usd": None}, {"tokens": given[1]})))', [taken, most]);
  assert.deepEqual(over(2_512_345, 1_500_000), ['tokens 2,512,345 against 1,500,000']);
  assert.deepEqual(over(1.001, 1), ['tokens 1.001 against 1']);
  assert.deepEqual(over(100, 20.5), ['tokens 100 against 20.5']);
});

test('judge: only money left of a learned window is called rough', () => {
  const judge = (caps, left) => py('print(json.dumps(t.judge(*given)["problems"]))', [plan({ team: [{ role: 'reviewer', level: 'middle' }], estimate: { turns: 1, agentRuns: 2 } }), { models: MODELS, caps }, { runs: COSTS, left, learned: true, notOffered: [] }, {}]);
  assert.match(judge({}, 1)[0], /8 against 1 \(what is left was learned/);
  assert.doesNotMatch(judge({ agentRuns: 1 }, 100)[0], /learned/);
  assert.doesNotMatch(judge({ usd: 1 }, 5)[0], /learned/);
});

test('judge: what it advises is true: a mend that fits, or that none does', () => {
  const judge = (team, caps, runs = COSTS, extra = {}) => py('print(json.dumps(t.judge(*given)))', [plan({ team, estimate: { turns: 1 }, ...extra }), { models: MODELS, caps }, { runs, left: null, learned: false, notOffered: [] }, { models: null, denied: null, effort: null }]);
  const team = [{ role: 'dovestar:developer', level: 'entry' }, { role: 'reviewer', level: 'middle' }];
  assert.deepEqual(judge(team, { usd: 6 }), { problems: [], advice: '' });
  assert.deepEqual(judge(team, { usd: 5 }), { problems: ['it goes past the budget: USD at list price 6 against 5'], advice: 'this would mend it: the developer on lite instead of entry' });
  assert.match(judge(team, { usd: 1 }).advice, /^no choice of levels is known to fit it/);
  assert.match(judge(team, { agentRuns: 1 }).advice, /^no choice of levels is known to fit it/);
  assert.match(judge(team, { usd: 5 }, { entry: COSTS.entry, middle: COSTS.middle }).advice, /^no choice of levels is known to fit it/);
  assert.deepEqual(judge(team, { levels: ['lite', 'middle'] }), { problems: ['it uses a level that is not allowed, or not offered: entry'], advice: 'this would mend it: the developer on lite instead of entry (entry is not allowed, or not offered)' });
  assert.equal(judge(team, { levels: ['lite', 'entry'] }).advice, 'no allowed level can do the work of: reviewer');
  const unknown = judge([{ role: 'developer', level: 'middle' }], { usd: 3, levels: ['entry'] }, { middle: COSTS.middle });
  assert.match(unknown.advice, /^it can't be told yet whether this would fit/);
  const owner = judge([{ role: 'developer', level: 'middle' }], { usd: 3, roleLevels: { developer: 'middle' } });
  assert.match(owner.advice, /^no choice of levels is known to fit it/, 'the level the owner set is not advised away');
  assert.deepEqual(judge([1, 3, 3].map((count) => ({ role: 'developer', level: 'entry', count })), { agentRuns: 9 }, COSTS, { estimate: { agentRuns: 9 } }).problems, [], 'nine against nine');
  for (const estimate of ['x', { agentRuns: 'x' }, null]) assert.deepEqual(judge([...team, { role: 5, level: 'entry', count: 10 ** 40 }], {}, COSTS, { estimate }).problems, []);
});

test('best: what a run takes is unknown: the measure is not judged, the count of runs is', () => {
  assert.equal(best({ costs: {}, budget: { usd: 1 } }).fits, null);
  assert.deepEqual([best({ costs: {}, budget: { runs: 4, usd: 1 } }).fits, best({ costs: {}, budget: { runs: 5 } }).fits, best({ costs: {}, budget: { runs: 5, usd: 1 } }).fits], [false, true, null]);
});

test("allowed_levels: the settings, the administrator's list by family, version or ID, and what use has shown", () => {
  const allowed = (policy, { notOffered = [], caps } = {}) => py('print(json.dumps(t.allowed_levels(*given)))', [{ models: MODELS, caps }, { notOffered }, policy]);
  assert.deepEqual(allowed({}), ALL);
  assert.deepEqual(allowed({ models: ['e', 'claude-m', 'claude-l-1'] }), ['lite', 'entry', 'middle']);
  assert.deepEqual(allowed({ models: [] }), []);
  assert.deepEqual(allowed({ denied: ['claude-m-1'] }), ['lite', 'entry', 'top']);
  assert.deepEqual(allowed({}, { notOffered: ['top'], caps: { levels: ['entry', 'top'] } }), ['entry']);
});

test('the command line prints a team, and says what is wrong with a plan', () => {
  const file = join(dir, 'plan.json');
  const cli = (...args) => spawnSync('python3', ['-B', join(SCRIPTS, 'guard_state.py'), 'team', args[0], '--file', join(dir, 'data', 'state', 's.json'), ...args.slice(1)], { encoding: 'utf8', env });
  writeFileSync(file, JSON.stringify(sized('M', 'high')));
  const found = cli('best', '--plan', file, '--project', dir);
  assert.equal(found.status, 0, found.stderr);
  assert.deepEqual(JSON.parse(found.stdout).team.map((m) => m.role), ['tester', 'reviewer']);
  assert.equal(JSON.parse(found.stdout).fits, null, 'nothing learned, no budget set');
  assert.equal(JSON.parse(cli('need', '--plan', file, '--project', dir, '--developers', '2').stdout).team[0].runs, 2);
  writeFileSync(file, JSON.stringify({ ...sized('S'), scores: [1] }));
  assert.equal(cli('need', '--plan', file, '--project', dir).status, 0, 'odd scores');
  for (const text of ['[]', '{}', '{broken', '{"size":"XL"}', '['.repeat(100_000)]) {
    writeFileSync(file, text);
    const r = cli('need', '--plan', file, '--project', dir);
    assert.equal(r.status, 2, text);
    assert.doesNotMatch(r.stderr, /Traceback/);
  }
});
