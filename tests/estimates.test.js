// estimates.py: the allowance as a range from the project's own past sprints (decision 0026), and PERT.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { SCRIPTS } from './guard-helpers.js';

const dir = mkdtempSync(join(tmpdir(), 'dovestar-estimates-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const env = { ...process.env, PYTHONPATH: SCRIPTS, PYTHONDONTWRITEBYTECODE: '1' };
const py = (code) => {
  const r = spawnSync('python3', ['-B', '-c', `import json, estimates as e\n${code}`], { encoding: 'utf8', env });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};
const git = (repo, ...args) => {
  const r = spawnSync('git', ['-C', repo, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', ...args], { encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
};
const row = (size, runs, checks, rounds, minutes) => ({ size, runs, checks, rounds, minutes });

test('parse: each Dovestar-Sprint line, counts as whole numbers, "unknown" as null; other lines ignored', () => {
  const text = 'feat: x\n\nbody mentions Dovestar-Sprint: size=L runs=1\nDovestar-Sprint: size=L runs=6 checks=25 rounds=2 minutes=580\nCo-authored-by: a\n\nDovestar-Sprint: size=S runs=1 checks=3 rounds=0 minutes=unknown\n';
  assert.deepEqual(py(`print(json.dumps(e.parse(${JSON.stringify(text)})))`), [row('L', 6, 25, 2, 580), row('S', 1, 3, 0, null)]);
});

test('percentile: nearest rank, so each value is one a past sprint had', () => {
  assert.deepEqual(py('print(json.dumps([e.percentile([5, 1, 3, 2, 4], 0.5), e.percentile([5, 1, 3, 2, 4], 0.9), e.percentile(list(range(1, 11)), 0.9), e.percentile([7], 0.9)]))'), [3, 5, 9, 7]);
});

test('allowance_range: P50 and P90 from five or more same-size sprints; fewer keep the built-in row', () => {
  const past = [row('M', 2, 6, 1, 60), row('M', 3, 9, 1, 90), row('M', 2, 7, 2, 50), row('M', 5, 12, 2, null), row('M', 4, 10, 1, 120), row('L', 9, 30, 3, 500)];
  const got = py(`print(json.dumps(e.allowance_range(None, "M", None, ${JSON.stringify(past).replaceAll('null', 'None')})))`);
  assert.equal(got.source, 'history');
  assert.equal(got.sprints, 5);
  assert.deepEqual(got.p50, { agents: 3, checkRuns: 9, rounds: 1, minutes: null }, 'minutes known for only 4 sprints: no range for them');
  assert.deepEqual(got.p90, { agents: 5, checkRuns: 12, rounds: 2, minutes: null });
  const few = py(`print(json.dumps(e.allowance_range(None, "L", None, ${JSON.stringify(past).replaceAll('null', 'None')})))`);
  assert.deepEqual(few, { source: 'built-in', size: 'L', sprints: 1, p50: null, p90: { agents: 13, checkRuns: 16, rounds: 3, minutes: null } });
  assert.equal(py('print(json.dumps(e.allowance_range(None, "XL", None, [])))'), null);
});

test('the range is read from the project\'s commits; the CLI prints it', () => {
  const repo = join(dir, 'repo');
  spawnSync('git', ['init', '-q', repo]);
  for (const [i, checks] of [4, 5, 6, 7, 20].entries()) {
    writeFileSync(join(repo, 'f.txt'), String(i));
    git(repo, 'add', 'f.txt');
    git(repo, 'commit', '-q', '-m', `feat: release ${i}\n\nDovestar-Sprint: size=S runs=1 checks=${checks} rounds=1 minutes=${30 + i}\nCo-authored-by: x <x@x>`);
  }
  git(repo, 'commit', '-q', '--allow-empty', '-m', 'docs: no trailer here');
  const r = spawnSync('python3', ['-B', join(SCRIPTS, 'estimates.py'), 'range', '--project', repo, '--size', 'S'], { encoding: 'utf8', env });
  assert.equal(r.status, 0, r.stderr);
  const got = JSON.parse(r.stdout);
  assert.equal(got.source, 'history');
  assert.deepEqual(got.p90, { agents: 1, checkRuns: 20, rounds: 1, minutes: 34 });
  assert.deepEqual(got.p50, { agents: 1, checkRuns: 6, rounds: 1, minutes: 32 });
  const none = spawnSync('python3', ['-B', join(SCRIPTS, 'estimates.py'), 'range', '--project', join(dir, 'absent'), '--size', 'S'], { encoding: 'utf8', env });
  assert.equal(JSON.parse(none.stdout).source, 'built-in', 'no repository: the built-in row');
  assert.equal(spawnSync('python3', ['-B', join(SCRIPTS, 'estimates.py'), 'range', '--size', 'S'], { encoding: 'utf8', env }).status, 2);
});

test('three points and PERT: a number is all three; a list must be best <= likely <= worst', () => {
  assert.deepEqual(py('print(json.dumps([e.three_points(4), e.three_points([2, 4, 9]), e.three_points([5, 4, 9]), e.three_points(True), e.three_points([1, 2])]))'), [[4, 4, 4], [2, 4, 9], null, null, null]);
  assert.deepEqual(py('print(json.dumps(e.pert(2, 4, 8)))'), [4.333333333333333, 1]);
});

test('only real trailers count: an example quoted in a body is not one, a commit\'s last trailer wins; ASCII digits only', () => {
  const repo = join(dir, 'repo2');
  spawnSync('git', ['init', '-q', repo]);
  const commit = (msg) => { writeFileSync(join(repo, 'f.txt'), msg); git(repo, 'add', 'f.txt'); git(repo, 'commit', '-q', '-m', msg); };
  commit('docs: how to\n\nA trailer reads like\nDovestar-Sprint: size=S runs=1 checks=999 rounds=0 minutes=1\nin the middle of a body.');
  commit('feat: squash\n\nDovestar-Sprint: size=S runs=1 checks=50 rounds=0 minutes=1\nDovestar-Sprint: size=S runs=1 checks=5 rounds=0 minutes=10');
  assert.deepEqual(py(`print(json.dumps(e.sprints(${JSON.stringify(repo)})))`), [row('S', 1, 5, 0, 10)]);
  assert.deepEqual(py('print(json.dumps(e.parse("Dovestar-Sprint: size=S runs=\u00b2 checks=\u0663 rounds=1")))'), [row('S', null, null, 1, null)]);
});

test('a count too few sprints recorded keeps the built-in top; a minimum below 1 is taken as 1', () => {
  const past = [row('M', 2, 6, 1, 60), row('M', 3, null, 1, 90), row('M', 2, 7, 2, 50), row('M', 5, 12, 2, 70), row('M', 4, 10, 1, 120)];
  const got = py(`print(json.dumps(e.allowance_range(None, "M", None, ${JSON.stringify(past).replaceAll('null', 'None')})))`);
  assert.equal(got.p90.checkRuns, 8, 'four sprints recorded check runs: the built-in M top');
  assert.equal(got.p50.checkRuns, null);
  assert.equal(got.p90.agents, 5);
  const zero = py('import copy\ns = copy.deepcopy(e.defaults()); s["referenceClass"]["minimum"] = 0\nprint(json.dumps(e.allowance_range(None, "S", s, [])))');
  assert.equal(zero.source, 'built-in');
});
