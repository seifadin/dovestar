// The plan file and the state file's command lines (plugin/scripts/plan_file.py, guard_state.py,
// profile_snapshot.py): what they accept, what they refuse, and that "confirmed" can never be set by
// the command line (only the prompt hook sets it, from the owner's own message).
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { SCRIPTS, plan } from './guard-helpers.js';

const made = [];
const dir = mkdtempSync(join(tmpdir(), 'dovestar-plan-'));
made.push(dir);
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }); });

const cli = (script, ...args) => {
  const r = spawnSync('python3', ['-B', join(SCRIPTS, script), ...args], { encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS, CLAUDE_PLUGIN_DATA: dir } });
  return { status: r.status, out: r.stdout, err: r.stderr };
};
const fresh = (name) => join(dir, name);
const input = (name, value) => { const p = fresh(name); writeFileSync(p, typeof value === 'string' ? value : JSON.stringify(value)); return p; };
const read = (file) => JSON.parse(readFileSync(file, 'utf8'));

test('write: a valid plan is saved as planned, whatever state or confirmation the input claims', () => {
  const file = fresh('p1.json');
  const r = cli('plan_file.py', 'write', '--file', file, '--from', input('in1.json', plan({ state: 'confirmed', confirmedBy: { promptId: 'x', at: 'y' } })));
  assert.equal(r.status, 0, r.err);
  assert.equal(read(file).state, 'planned');
  assert.equal(read(file).confirmedBy, null);
  assert.equal(cli('plan_file.py', 'show', '--file', file).status, 0);
  assert.equal(JSON.parse(cli('plan_file.py', 'show', '--file', file).out).size, 'M');
});

test('write: an invalid plan is refused with every reason, and nothing is written', () => {
  const file = fresh('p2.json');
  const bad = { size: 'XXL', parts: [{ name: 'a', owner: '', role: 'developer', risk: 'huge', files: 'x' }], reuse: [{ need: 'n' }] };
  const r = cli('plan_file.py', 'write', '--file', file, '--from', input('in2.json', bad));
  assert.equal(r.status, 2);
  for (const reason of [/size must be one of/, /owner must be a non-empty string/, /risk must be one of/, /files must be a list of globs/, /reuse\[0\]/]) assert.match(r.err, reason);
  assert.equal(existsSync(file), false);
  assert.equal(cli('plan_file.py', 'write', '--file', file, '--from', input('in3.json', 'not json')).status, 2);
  assert.equal(cli('plan_file.py', 'write', '--file', file, '--from', input('in4.json', [])).status, 2);
  assert.equal(cli('plan_file.py', 'write', '--file', file, '--from', fresh('missing.json')).status, 2);
});

test('the command line can never set confirmed: not by state, not by writing over a plan', () => {
  const file = fresh('p3.json');
  cli('plan_file.py', 'write', '--file', file, '--from', input('in5.json', plan()));
  for (const target of ['confirmed', 'planned', 'nonsense']) assert.equal(cli('plan_file.py', 'state', '--file', file, '--to', target).status, 2, target);
  assert.equal(cli('plan_file.py', 'state', '--file', file, '--to', 'building').status, 2, 'not confirmed yet');
  assert.equal(read(file).state, 'planned');
  assert.match(cli('plan_file.py', 'state', '--file', file, '--to', 'building').err, /not confirmed/);
  assert.equal(cli('plan_file.py', 'state', '--file', file).status, 2);
  assert.equal(read(file).confirmedBy, null);
});

test('state: moves forward only, once the hook has confirmed; writing a new plan resets to planned', () => {
  const file = fresh('p4.json');
  cli('plan_file.py', 'write', '--file', file, '--from', input('in6.json', plan()));
  writeFileSync(file, JSON.stringify({ ...read(file), state: 'confirmed', confirmedBy: { promptId: 'p', at: 'now' } }));   // what the prompt hook does
  assert.equal(cli('plan_file.py', 'state', '--file', file, '--to', 'building').status, 0);
  assert.equal(cli('plan_file.py', 'state', '--file', file, '--to', 'delivering').status, 0);
  const back = cli('plan_file.py', 'state', '--file', file, '--to', 'checking');
  assert.equal(back.status, 2);
  assert.match(back.err, /only move forward/);
  assert.equal(read(file).state, 'delivering');
  cli('plan_file.py', 'write', '--file', file, '--from', input('in7.json', plan()));
  assert.equal(read(file).state, 'planned');
  assert.equal(read(file).confirmedBy, null);
});

test('snapshot: the profile\'s machine-read sections are stored, kept over a rewrite, and read the same everywhere', () => {
  const file = fresh('p5.json');
  assert.equal(cli('plan_file.py', 'snapshot', '--file', file, '--from', input('prof0.md', '# P\n')).status, 2, 'no plan yet');
  cli('plan_file.py', 'write', '--file', file, '--from', input('in8.json', plan()));
  const text = [
    '# Profile', '', '## Checks', '', '- `npm test`: the tests', '- `npm run lint`: the linter', '',
    '## Checks by path', '', '- `src/**`: `npm test`, `npm run lint`', '- `*`: `npm run docs`', '',
    '## User interface', '', '- `src/ui/**`', '', '## Shared paths', '', '- `**/components/**`', '- `**/*.css`', '', '## Other projects', '', '- Acme', '- Beta', '',
    '## Accepted warnings', '', '- `lint`: "a warning (N)" because', '', '## Delivery tools', '', '- `mcp__x__send`', '- none', '',
    '## Delivery commands', '', '- `\\bdeploy\\b`', '', '## Extra audit checks', '', '```text', 'my rule | forbidden | *.js', '```', '',
    '## Practices', '', '- 0008: followed', '- 0011: not followed (no UI)', '', '## Guard modes', '', '- ready_gate: warn, 2 sprints left', '- done_gate: block', '',
    '## Models', '', '| Level | Model | Price | Start value |', '|---|---|---|---|', '| entry | claude-x | 1 | sonnet |', '',
  ].join('\n');
  assert.equal(cli('plan_file.py', 'snapshot', '--file', file, '--from', input('prof1.md', text)).status, 0);
  const p = read(file).profile;
  assert.equal(p.source, 'snapshot');
  assert.deepEqual(p.fullCommands, ['npm test', 'npm run lint']);
  assert.deepEqual(p.commandsByPath, [{ paths: ['src/**'], commands: ['npm test', 'npm run lint'] }, { paths: ['*'], commands: ['npm run docs'] }]);
  assert.deepEqual(p.uiPaths, ['src/ui/**']);
  assert.deepEqual(p.sharedPaths, ['**/components/**', '**/*.css']);
  assert.deepEqual(p.otherProjects, ['Acme', 'Beta']);
  assert.deepEqual(p.deliveryTools, ['mcp__x__send']);
  assert.deepEqual(p.deliveryCommands, ['\\bdeploy\\b']);
  assert.deepEqual(p.extraAudit, ['my rule | forbidden | *.js']);
  assert.deepEqual(p.practices, { '0008': true, '0011': false });
  assert.deepEqual(p.guardModes, { ready_gate: { mode: 'warn', sprintsLeft: 2 }, done_gate: { mode: 'block' } });
  assert.deepEqual(p.models, { entry: { model: 'claude-x', start: 'sonnet' } });
  assert.match(p.acceptedWarnings[0], /^`lint`: "a warning \(N\)"/);
  cli('plan_file.py', 'write', '--file', file, '--from', input('in9.json', plan({ size: 'S' })));
  assert.equal(read(file).profile.uiPaths[0], 'src/ui/**', 'a rewrite keeps the snapshot');
  const direct = JSON.parse(cli('profile_snapshot.py', fresh('prof1.md')).out);
  assert.deepEqual({ ...direct, source: 'snapshot' }, p);
  assert.deepEqual(JSON.parse(cli('profile_snapshot.py', input('prof2.md', '## User interface\n\nNone.\n')).out).uiPaths, []);
});

test('snapshot: a profile changed after the owner confirmed puts the plan back to planned', () => {
  const file = fresh('p5b.json');
  cli('plan_file.py', 'write', '--file', file, '--from', input('in8b.json', plan()));
  const profile = input('prof3.md', '## Checks\n\n- `npm test`: t\n');
  assert.equal(cli('plan_file.py', 'snapshot', '--file', file, '--from', profile).status, 0);
  assert.equal(read(file).state, 'planned', 'a plan nobody confirmed stays planned');
  for (const state of ['confirmed', 'building', 'checking', 'delivering']) {
    writeFileSync(file, JSON.stringify({ ...read(file), state, confirmedBy: { promptId: 'p', at: 'now' } }));   // what the prompt hook does
    assert.equal(cli('plan_file.py', 'snapshot', '--file', file, '--from', input('prof4.md', '## Checks\n\n- `rm -rf x`: t\n')).status, 0);
    assert.equal(read(file).state, 'planned', `from ${state}`);
    assert.equal(read(file).confirmedBy, null);
    assert.deepEqual(read(file).profile.fullCommands, ['rm -rf x']);
  }
});

test('score: the estimate against the allowance row for the size', () => {
  const file = fresh('p6.json');
  const score = (extra) => { cli('plan_file.py', 'write', '--file', file, '--from', input('in10.json', plan(extra))); return cli('plan_file.py', 'score', '--file', file).out.trim(); };
  assert.equal(score({ size: 'M', estimate: { agentRuns: 4, checkRuns: 8, rounds: 2 } }), 'within');
  assert.match(score({ size: 'M', estimate: { agentRuns: 13, checkRuns: 8, rounds: 5 } }), /^over: agent runs \(13 against 4\), rounds \(5 against 2\)$/);
  assert.equal(score({ size: 'L', estimate: { agentRuns: 13, checkRuns: 6, rounds: 2 } }), 'within');
  assert.match(score({ size: 'XS', estimate: { agentRuns: 1 } }), /^over: agent runs/);
  assert.equal(score({ size: 'S', estimate: { agentRuns: null } }), 'within');
});

test('the state file: misses are recorded by the command line only, rounds count, the summary adds up', () => {
  const file = fresh('s1.json');
  assert.equal(cli('guard_state.py', 'miss', '--file', file, '--text', 'a reuse missed').status, 0);
  assert.equal(cli('guard_state.py', 'miss', '--file', file, '--none').status, 0);
  assert.equal(cli('guard_state.py', 'round', '--file', file).status, 0);
  const state = read(file);
  assert.equal(state.misses[0].text, 'a reuse missed');
  assert.equal(state.misses[1].none, true);
  assert.equal(state.rounds, 1);
  const summary = JSON.parse(cli('guard_state.py', 'summary', '--file', file).out);
  assert.equal(summary.rounds, 1);
  assert.equal(summary.misses.length, 2);
  assert.equal(JSON.parse(cli('guard_state.py', 'show', '--file', file).out).version, 1);
  for (const args of [['miss', '--file', file], ['miss', '--file', file, '--text', 'x', '--none'], ['nonsense', '--file', file], ['round'], ['show', '--file']]) {
    assert.equal(cli('guard_state.py', ...args).status, 2, args.join(' '));
  }
  assert.equal(cli('guard_state.py', '--file', file, 'show').status, 2, 'the command comes first');
});

test('a file that is not a plan or a state is refused, not overwritten', () => {
  const file = input('junk.json', '{"hello": 1}');
  assert.equal(cli('plan_file.py', 'show', '--file', file).status, 2);
  assert.equal(cli('plan_file.py', 'write', '--file', file, '--from', input('in11.json', plan())).status, 2);
  assert.equal(readFileSync(file, 'utf8'), '{"hello": 1}');
  assert.equal(cli('guard_state.py', 'round', '--file', input('junk2.json', '[]')).status, 2);
});
