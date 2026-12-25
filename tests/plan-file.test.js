// The plan file and the state file's command lines (plugin/scripts/plan_file.py, guard_state.py,
// profile_snapshot.py): what they accept, what they refuse, and that "confirmed" can never be set by
// the command line (only the prompt hook sets it, from the owner's own message).
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync, existsSync } from 'node:fs';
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

test('write: a file in a form no gate matches is refused with how to write it; a pinned root file and globs pass', () => {
  const file = fresh('paths.json');
  const write = (path, extra = {}) => cli('plan_file.py', 'write', '--file', file, '--from', input('paths-in.json', plan({ parts: plan().parts.map((p, i) => (i ? p : { ...p, files: [path] })), ...extra })));
  for (const path of ['/home/me/app/src/a.py', '/src/a.py', './src/a.py', './a.py', '../a.py', 'src/../a.py', 'src/./a.py', 'C:/app/a.py', 'C:\\app\\a.py', 'src\\a.py', '~/app/a.py', ' /home/me/a.py', '', 'src/', 'src//a.py', '//a.py']) {
    const r = write(path);
    assert.equal(r.status, 2, path);
    assert.match(r.err, /parts\[0\]\.files lists .*: write it from the project's root, with no \/ or \.\/ before it, as src\/a\.py/, path);
  }
  for (const path of ['src/a.py', '/package.json', 'package.json', 'src/**', '**/*.py', '.github/a.yml', '.env', 'a..b/c', 'src/...', '~tmp/x', 'app/[id].js']) assert.equal(write(path).status, 0, path);
  const ahead = (path) => write('src/a.py', { then: [{ name: 'next', maxSize: 'S', worst: { agentRuns: 1, checkRuns: 1, rounds: 1, minutes: 1 }, paths: [path] }] });
  assert.match(ahead('/home/me/app/b.py').err, /then\[0\]\.paths lists/);
  assert.equal(ahead('src/b.py').status, 0);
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
  assert.deepEqual(p.models.entry, { model: 'claude-x', start: 'sonnet', input: null, output: null, cacheRead: null, cacheWrite: null, window: null }, 'the file\'s row replaces the built-in entry level; the other levels stay built in');
  assert.ok(p.models.middle);
  assert.match(p.acceptedWarnings[0], /^`lint`: "a warning \(N\)"/);
  cli('plan_file.py', 'write', '--file', file, '--from', input('in9.json', plan({ size: 'S' })));
  assert.equal(read(file).profile.uiPaths[0], 'src/ui/**', 'a rewrite keeps the snapshot');
  const direct = JSON.parse(cli('profile_snapshot.py', fresh('prof1.md')).out);
  for (const key of direct.present.filter((k) => k !== 'models')) {
    assert.deepEqual(p[key], direct[key], `${key}: the snapshot reads the file as the parser does`);
    assert.equal(p.from[key], 'file', key);
  }
  for (const key of Object.keys(p.from).filter((k) => !direct.present.includes(k))) {
    assert.notEqual(p.from[key], 'file', `${key}: a section the file lacks comes from the layers below`);
  }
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

test('score: the estimate against the top of the range for the size, the built-in row with too few past sprints', () => {
  const file = fresh('p6.json');
  // Scores that fit each size, so the plan is written (no size is assumed: a plan whose scores don't give its size is refused).
  const fitting = { XS: { files: 1, lines: 5, surfaces: 1, visible: false, unknowns: 0 }, S: { files: 3, lines: 100, surfaces: 1, visible: false, unknowns: 0 }, M: { files: 8, lines: 300, surfaces: 1, visible: false, unknowns: 0 }, L: { files: 20, lines: 900, surfaces: 3, visible: true, unknowns: 1 } };
  const low = plan().parts.map((p) => ({ ...p, risk: 'low' }));
  const score = (extra) => {
    const written = cli('plan_file.py', 'write', '--file', file, '--from', input('in10.json', plan({ parts: low, scores: fitting[extra.size], ...(extra.size === 'L' ? { map: 'm', team: ['developer', 'orchestrator', 'tester', 'visual-checker', 'reviewer', 'auditor'].map((role) => ({ role, level: 'entry' })) } : {}), ...extra, estimate: { turns: 5, ...extra.estimate } })));
    assert.equal(written.status, 0, written.err);
    return cli('plan_file.py', 'score', '--file', file).out.trim();
  };
  const builtIn = /; built-in row \(0 past size-\w+ sprints, fewer than the 5 a range needs\)$/;
  assert.match(score({ size: 'M', estimate: { agentRuns: 4, checkRuns: 8, rounds: 2 } }), /^within; built-in row/);
  assert.match(score({ size: 'M', estimate: { agentRuns: 13, checkRuns: 8, rounds: 5 } }), /^over: agent runs \(13 against 4\), rounds \(5 against 2\); /);
  assert.match(score({ size: 'L', estimate: { agentRuns: 13, checkRuns: 6, rounds: 2 } }), builtIn);
  assert.match(score({ size: 'XS', estimate: { agentRuns: 1 } }), /^over: agent runs/);
  assert.match(score({ size: 'S', estimate: { agentRuns: null } }), /^within/);
  const three = score({ size: 'M', estimate: { agentRuns: [2, 3, 4], checkRuns: [4, 6, 10] } });
  assert.match(three, /^over: check runs \(10 against 8\); agent runs 2-4, expected 3\.0 \(PERT, spread 0\.3\); check runs 4-10, expected 6\.3 \(PERT, spread 1\.0\)/, 'the worst case is held to the top');
  const high = plan().parts.map((p) => ({ ...p, risk: 'high' }));
  assert.match(score({ size: 'M', parts: high, estimate: { rounds: 0 } }), /^over: rounds \(a high-risk part's find, fix and re-check loop needs at least 1\)/);
});

test('write: the housekeeping review is required, each finding complete, tidying only in the plan\'s files', () => {
  const file = fresh('p6h.json');
  const write = (extra) => cli('plan_file.py', 'write', '--file', file, '--from', input('in6h.json', { ...plan(), ...extra }));
  const none = { ...plan() };
  delete none.housekeeping;
  assert.match(cli('plan_file.py', 'write', '--file', file, '--from', input('in6n.json', none)).err, /housekeeping must be a list of the review's findings/);
  assert.equal(write({ housekeeping: [] }).status, 0, 'an empty list: the review found nothing');
  const finding = { kind: 'repetition', where: 'src/a/x.js', finding: 'two copies of one helper', source: 'card 0009', reason: 'one source', route: 'tidy-first' };
  assert.equal(write({ housekeeping: [finding] }).status, 0, write({ housekeeping: [finding] }).err);
  const outside = write({ housekeeping: [{ ...finding, where: 'lib/other.js' }] });
  assert.equal(outside.status, 2);
  assert.match(outside.err, /housekeeping\[0\] is routed tidy-first, but lib\/other\.js is in no part of the plan/);
  assert.equal(write({ housekeeping: [{ ...finding, where: 'lib/other.js', route: 'backlog' }] }).status, 0, 'outside the plan: the backlog');
  const bad = write({ housekeeping: [{ kind: 'tidy', where: ' ', route: 'later' }, 'x'] });
  for (const reason of [/housekeeping\[0\]\.where must be a non-empty text/, /housekeeping\[0\]\.source must be/, /housekeeping\[0\]\.kind must be one of repetition, unused/, /housekeeping\[0\]\.route must be one of tidy-first, in-plan, backlog, decision/, /housekeeping\[1\] is not an object/]) assert.match(bad.err, reason);
  assert.match(write({ estimate: { turns: 5, agentRuns: [4, 2, 6] } }).err, /estimate\.agentRuns must be a whole number or \[best, likely, worst\]/);
});

test('write: the assumptions are required, each with its place, and either how it was checked or the risk', () => {
  const file = fresh('p6s.json');
  const write = (assumptions) => cli('plan_file.py', 'write', '--file', file, '--from', input('in6s.json', plan({ assumptions })));
  assert.match(write(undefined).err, /assumptions must be a list of what the plan relies on outside its own code/);
  assert.equal(write([]).status, 0, 'an empty list: it relies on nothing outside');
  const good = { assumed: 'the host runs hooks in order', where: 'the host', checked: 'tried in it' };
  assert.equal(write([good, { assumed: 'x', where: 'y', risk: 'z' }]).status, 0);
  assert.deepEqual(read(file).assumptions[0], good, 'kept in the plan');
  const bad = write([{ ...good, risk: 'both' }, { assumed: ' ', checked: 'z' }, { ...good, checked: 5 }, 'x', { assumed: 'a', where: 'b' }, { ...good, risks: 'z' }, { ...good, risk: ' ' }]);
  assert.equal(bad.status, 2);
  for (const reason of [/assumptions\[0\] must be \{assumed, where, checked: .* \| risk: .*\}, with exactly one of/, /assumptions\[1\]\.assumed must be/, /assumptions\[1\]\.where must be/, /assumptions\[2\]\.checked must be a non-empty text/, /assumptions\[3\] is not an object of \{assumed/, /assumptions\[4\] must be/, /assumptions\[5\] must be/, /assumptions\[6\]\.risk must be/]) assert.match(bad.err, reason);
});

test('snapshot: the plan\'s range is read from the project\'s own sprint trailers', () => {
  const repo = fresh('repo-range');
  spawnSync('git', ['init', '-q', repo]);
  for (const [i, runs] of [1, 2, 2, 3, 6].entries()) {
    writeFileSync(join(repo, 'f.txt'), String(i));
    spawnSync('git', ['-C', repo, 'add', 'f.txt']);
    const r = spawnSync('git', ['-C', repo, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', 'commit', '-q', '-m', `feat: r${i}\n\nDovestar-Sprint: size=M runs=${runs} checks=${5 + i} rounds=1 minutes=${40 + i}`], { encoding: 'utf8' });
    assert.equal(r.status, 0, r.stderr);
  }
  const file = fresh('p6r.json');
  assert.equal(cli('plan_file.py', 'write', '--file', file, '--from', input('in6r.json', plan({ estimate: { turns: 5, agentRuns: 5, checkRuns: 9 } }))).status, 0);
  assert.equal(cli('plan_file.py', 'snapshot', '--file', file, '--project', repo).status, 0);
  assert.deepEqual(read(file).allowance, { source: 'history', size: 'M', sprints: 5, p50: { agents: 2, checkRuns: 7, rounds: 1, minutes: 42 }, p90: { agents: 6, checkRuns: 9, rounds: 1, minutes: 44 } });
  assert.equal(cli('plan_file.py', 'score', '--file', file).out.trim(), 'within; range from 5 past size-M sprints: P50 agents 2, checkRuns 7, rounds 1, minutes 42; P90 agents 6, checkRuns 9, rounds 1, minutes 44');
  assert.equal(cli('plan_file.py', 'write', '--file', file, '--from', input('in6s.json', plan({ estimate: { turns: 6 } }))).status, 0);
  assert.equal(read(file).allowance.source, 'history', 'a rewrite keeps the range until the next snapshot');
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

test('write: every plan carries the ladder\'s scores and a turns estimate, and its size is the smallest row that holds them', () => {
  const file = fresh('p9.json');
  const w = (extra) => cli('plan_file.py', 'write', '--file', file, '--from', input('in20.json', plan(extra)));
  const missing = w({ scores: undefined, estimate: {} });
  assert.equal(missing.status, 2);
  assert.match(missing.err, /scores must be an object/);
  assert.match(missing.err, /estimate\.turns must be a whole number, 1 or more/);
  for (const [scores, re] of [[{ files: -1, lines: 1, surfaces: 1, visible: false, unknowns: 0 }, /scores\.files/], [{ files: 1, lines: 1.5, surfaces: 1, visible: false, unknowns: 0 }, /scores\.lines/], [{ files: 1, lines: 1, surfaces: 1, visible: 'no', unknowns: 0 }, /scores\.visible/], [{ files: true, lines: 1, surfaces: 1, visible: false, unknowns: 0 }, /scores\.files/]]) {
    assert.match(w({ scores }).err, re, JSON.stringify(scores));
  }
  assert.match(w({ estimate: { turns: 0 } }).err, /estimate\.turns/);
  const small = { files: 2, lines: 40, surfaces: 1, visible: false, unknowns: 0 };
  const wrong = w({ size: 'L', scores: small });
  assert.equal(wrong.status, 2, 'a size larger than the scores give is refused too: no size is assumed');
  assert.match(wrong.err, /size L isn't the ladder's size for these scores \(highest risk normal\): they fit S/);
  assert.match(w({ size: 'S', scores: { ...small, unknowns: 1 } }).err, /they fit L/, 'an unknown makes it L');
  assert.match(w({ size: 'S', scores: { ...small, visible: true } }).err, /they fit M/, 'a visible change makes it M');
  assert.match(w({ size: 'S', scores: { ...small, lines: 401 } }).err, /they fit L/, 'past 400 lines is L');
  assert.match(w({ size: 'S', parts: [{ ...plan().parts[0], risk: 'high' }] , scores: small }).err, /highest risk high\): they fit M/);
  assert.equal(w({ size: 'S', scores: small }).status, 0);
  assert.equal(cli('plan_file.py', 'fit', '--file', file).out.trim(), 'S');
  const xs = w({ size: 'XS', scores: { files: 1, lines: 10, surfaces: 1, visible: false, unknowns: 0 }, parts: plan().parts.map((p) => ({ ...p, risk: 'low' })) });
  assert.equal(xs.status, 0, xs.err);
});

test('state: a plan ends at delivery; a delivered plan confirms nothing and moves nowhere', () => {
  const file = fresh('p10.json');
  cli('plan_file.py', 'write', '--file', file, '--from', input('in21.json', plan()));
  writeFileSync(file, JSON.stringify({ ...read(file), state: 'building', confirmedBy: { promptId: 'p', at: 'now' } }));
  assert.equal(cli('plan_file.py', 'state', '--file', file, '--to', 'delivering').status, 0);
  const byHand = cli('plan_file.py', 'state', '--file', file, '--to', 'delivered');
  assert.equal(byHand.status, 2, 'only the delivery hook ends a plan, at a hand-over: never by hand (a count reset could be forged)');
  assert.match(byHand.err, /--to must be one of building, checking, delivering/);
  writeFileSync(file, JSON.stringify({ ...read(file), state: 'delivered' }));   // what the delivery hook does
  for (const target of ['building', 'checking', 'delivering']) {
    const r = cli('plan_file.py', 'state', '--file', file, '--to', target);
    assert.equal(r.status, 2, target);
    assert.match(r.err, /the plan has been delivered; new work needs a new plan/);
  }
  const back = spawnSync('python3', ['-B', '-c', `import json, plan_file; print(plan_file.is_confirmed(json.load(open(${JSON.stringify(file)}))))`], { encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS } });
  assert.equal(back.stdout.trim(), 'False');
});

test('write: scores never claim fewer files than the parts name; a plan after a delivered one is marked to start its own counts', () => {
  const file = fresh('p11.json');
  const parts = [{ name: 'a', owner: 'main', role: 'developer', risk: 'low', files: ['a.py', 'b.py', 'c.py', 'src/**'] }];
  const lie = cli('plan_file.py', 'write', '--file', file, '--from', input('in30.json', plan({ size: 'XS', parts, scores: { files: 1, lines: 3, surfaces: 1, visible: false, unknowns: 0 } })));
  assert.equal(lie.status, 2);
  assert.match(lie.err, /scores\.files \(1\) is fewer than the 3 files the parts name/);
  assert.match(cli('plan_file.py', 'write', '--file', file, '--from', input('in31.json', plan({ scores: { files: 8, lines: 300, surfaces: 0, visible: false, unknowns: 0 } }))).err, /scores\.surfaces must be 1 or more/);
  assert.equal(cli('plan_file.py', 'write', '--file', file, '--from', input('in32.json', plan({ size: 'S', parts, scores: { files: 3, lines: 30, surfaces: 1, visible: false, unknowns: 0 } }))).status, 0);
  assert.equal(read(file).follows, undefined, 'the first plan follows nothing');
  writeFileSync(file, JSON.stringify({ ...read(file), state: 'delivered' }));
  cli('plan_file.py', 'write', '--file', file, '--from', input('in33.json', plan()));
  assert.equal(read(file).follows, 'delivered');
  cli('plan_file.py', 'write', '--file', file, '--from', input('in34.json', plan()));
  assert.equal(read(file).follows, 'delivered', 'rewritten before its yes, it still follows the delivered plan');
  writeFileSync(file, JSON.stringify({ ...read(file), state: 'building' }));
  cli('plan_file.py', 'write', '--file', file, '--from', input('in35.json', plan()));
  assert.equal(read(file).follows, undefined, 'a rewrite of work in hand follows nothing');
  const fresh2 = fresh('p12.json');
  cli('plan_file.py', 'write', '--file', fresh2, '--from', input('in36.json', plan()));
  cli('plan_file.py', 'write', '--file', fresh2, '--from', input('in37.json', plan()));
  assert.equal(read(fresh2).follows, 'planned', 'a plan over one never confirmed (handed over by an older Dovestar, say) starts its own counts too');
});

test('write: warns when no Dovestar hook has run in the chat; snapshot takes the settings in layers from the project', () => {
  const file = fresh('p20.json');
  const silent = cli('plan_file.py', 'write', '--file', file, '--from', input('in40.json', plan()));
  assert.equal(silent.status, 0);
  assert.match(silent.err, /no Dovestar hook has run in this chat/);
  mkdirSync(join(dir, 'state'), { recursive: true });
  writeFileSync(join(dir, 'state', 'p20.json'), JSON.stringify({ timings: { prompt: { runs: 3 } } }));
  mkdirSync(join(dir, 'plans2'), { recursive: true });
  const heard = join(dir, 'plans2', 'p20.json');
  mkdirSync(join(dir, 'plans2', '..', 'state'), { recursive: true });
  const r = cli('plan_file.py', 'write', '--file', heard, '--from', input('in41.json', plan()));
  assert.doesNotMatch(r.err, /no Dovestar hook/, 'the chat\'s state records the prompt hook');
  assert.match(cli('plan_file.py', 'write', '--file', file, '--from', input('in42.json', plan({ mainModel: 5 }))).err, /mainModel must be the main session's model ID/);
  const project = mkdtempSync(join(tmpdir(), 'dovestar-layers-'));
  made.push(project);
  writeFileSync(join(project, 'package.json'), JSON.stringify({ scripts: { test: 'node --test', lint: 'eslint .' } }));
  assert.equal(cli('plan_file.py', 'snapshot', '--file', file, '--project', project).status, 0);
  const p = read(file).profile;
  assert.deepEqual(p.fullCommands, ['npm run lint', 'npm test'], 'lint first, then the tests');
  assert.equal(p.from.fullCommands, 'detected');
  assert.deepEqual(p.commandsByPath, [{ paths: ['/package.json'], commands: ['npm run lint', 'npm test'] }], 'the checks for each path are detected too');
  assert.equal(p.from.models, 'built-in');
  assert.ok(p.models.middle.model);
  mkdirSync(join(project, '.dovestar'));
  writeFileSync(join(project, '.dovestar', 'profile.md'), '# P\n\n## Checks\n\n- `make all`: everything\n');
  cli('plan_file.py', 'snapshot', '--file', file, '--project', project);
  assert.deepEqual(read(file).profile.fullCommands, ['make all'], 'a section the overrides file has wins');
  assert.equal(read(file).profile.from.guardModes, 'built-in', 'a section it lacks comes from below');
  assert.equal(cli('plan_file.py', 'snapshot', '--file', file).status, 2, 'neither --project nor --from');
});

test('write: a plan confirmed once stays work in hand through rewrites and snapshots, so its counts never reset', () => {
  const file = fresh('p30.json');
  cli('plan_file.py', 'write', '--file', file, '--from', input('in50.json', plan()));
  writeFileSync(file, JSON.stringify({ ...read(file), state: 'building', inHand: true, follows: undefined }));   // as the prompt hook leaves it
  cli('plan_file.py', 'write', '--file', file, '--from', input('in51.json', plan()));
  cli('plan_file.py', 'write', '--file', file, '--from', input('in52.json', plan()));
  assert.equal(read(file).follows, undefined, 'two rewrites in a row');
  assert.equal(read(file).inHand, true);
  writeFileSync(file, JSON.stringify({ ...read(file), state: 'delivered' }));
  cli('plan_file.py', 'write', '--file', file, '--from', input('in53.json', plan()));
  assert.equal(read(file).follows, 'delivered', 'after delivery, new work');
  assert.equal(read(file).inHand, undefined);
});

test('write: a plan whose lists are something else is refused with its reasons, never a crash', () => {
  const write = (extra) => cli('plan_file.py', 'write', '--file', fresh('p41.json'), '--from', input('in61.json', plan(extra)));
  const r = write({ parts: 5, reuse: 5, team: 5 });
  assert.equal(r.status, 2);
  assert.match(r.err, /parts must be a non-empty list; reuse must be a list; team must be a list/);
  assert.doesNotMatch(r.err, /Traceback/);
  assert.match(write({ parts: [{ files: 5 }, { files: [5, null] }], housekeeping: [{ where: 'a', finding: 'b', source: 'c', reason: 'd', kind: 'unused', route: 'in-plan' }] }).err, /parts\[1\]\.files must be a list of globs/);
});

test('hooks_silent: a state file of the wrong shape is read as no hook run, never a crash', () => {
  mkdirSync(join(dir, 'odd', 'plans'), { recursive: true });
  mkdirSync(join(dir, 'odd', 'state'), { recursive: true });
  for (const shape of [{ timings: { prompt: [1] } }, { timings: [] }, [], { timings: { prompt: { runs: 'x' } } }]) {
    writeFileSync(join(dir, 'odd', 'state', 'p40.json'), JSON.stringify(shape));
    const r = cli('plan_file.py', 'write', '--file', join(dir, 'odd', 'plans', 'p40.json'), '--from', input('in60.json', plan()));
    assert.equal(r.status, 0, JSON.stringify(shape));
    assert.match(r.err, /no Dovestar hook has run/);
  }
});

test('write: a plan\'s own allowance is dropped (the snapshot reads the range); score survives a damaged one', () => {
  const file = fresh('p6a.json');
  const forged = plan({ allowance: { source: 'history', size: 'M', sprints: 40, p50: {}, p90: { agents: 99, checkRuns: 999, rounds: 9 } } });
  assert.equal(cli('plan_file.py', 'write', '--file', file, '--from', input('in6a.json', forged)).status, 0);
  assert.equal(read(file).allowance, undefined, 'only the snapshot writes the range');
  for (const damaged of [{ source: 'history', size: 'M' }, { source: 'history', size: 'M', p90: 'x' }, { size: 'M', p90: {} }]) {
    const p = read(file);
    writeFileSync(file, JSON.stringify({ ...p, allowance: damaged }));
    const r = cli('plan_file.py', 'score', '--file', file);
    assert.equal(r.status, 0, r.err);
    assert.match(r.out, /built-in row/, JSON.stringify(damaged));
  }
});

test('score: a high-risk part with no rounds in the estimate is flagged; a housekeeping finding may name a folder or a line', () => {
  const file = fresh('p6b.json');
  const high = plan().parts.map((p) => ({ ...p, risk: 'high' }));
  assert.equal(cli('plan_file.py', 'write', '--file', file, '--from', input('in6b.json', plan({ parts: high, estimate: { turns: 5, agentRuns: 2 } }))).status, 0);
  assert.match(cli('plan_file.py', 'score', '--file', file).out, /^over: rounds \(a high-risk part's find, fix and re-check loop needs at least 1\)/);
  const finding = { kind: 'unused', finding: 'dead', source: 's', reason: 'r', route: 'in-plan' };
  for (const where of ['src/a', 'src/a/', './src/a/x.js', 'src/a/x.js:12', 'src/a/x.js:12:3']) {
    const r = cli('plan_file.py', 'write', '--file', file, '--from', input('in6c.json', plan({ housekeeping: [{ ...finding, where }] })));
    assert.equal(r.status, 0, `${where}: ${r.err}`);
  }
  assert.equal(cli('plan_file.py', 'write', '--file', file, '--from', input('in6d.json', plan({ housekeeping: [{ ...finding, where: 'src/c' }] }))).status, 2);
  const listed = plan({ parts: [{ name: 'a', owner: 'D1', role: 'developer', risk: 'normal', files: ['lib/one.py', 'lib/two.py'] }], housekeeping: [{ ...finding, where: 'lib' }] });
  assert.equal(cli('plan_file.py', 'write', '--file', file, '--from', input('in6e.json', listed)).status, 0, 'a folder of files the plan lists one by one');
});

test('snapshot: a repository that is the project folder\'s only child is read for the range', () => {
  const outer = fresh('outer-range');
  const repo = join(outer, 'repo');
  spawnSync('git', ['init', '-q', repo]);
  for (let i = 0; i < 5; i += 1) {
    writeFileSync(join(repo, 'f.txt'), String(i));
    spawnSync('git', ['-C', repo, 'add', 'f.txt']);
    spawnSync('git', ['-C', repo, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', 'commit', '-q', '-m', `r${i}\n\nDovestar-Sprint: size=M runs=2 checks=7 rounds=1 minutes=40`]);
  }
  const file = fresh('p6o.json');
  assert.equal(cli('plan_file.py', 'write', '--file', file, '--from', input('in6o.json', plan())).status, 0);
  assert.equal(cli('plan_file.py', 'snapshot', '--file', file, '--project', outer).status, 0);
  assert.equal(read(file).allowance.source, 'history');
  assert.equal(read(file).allowance.sprints, 5);
});
