// project_facts.py and the settings layers (decision 0023): what a project's own files declare, and how the
// built-in values, those facts and the committed overrides file combine.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { SCRIPTS } from './guard-helpers.js';

const made = [];
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }); });
const project = (files = {}) => {
  const root = mkdtempSync(join(tmpdir(), 'dovestar-facts-'));
  made.push(root);
  for (const [name, text] of Object.entries(files)) {
    mkdirSync(join(root, name, '..'), { recursive: true });
    writeFileSync(join(root, name), text);
  }
  return root;
};
const run = (script, ...args) => {
  const r = spawnSync('python3', ['-B', join(SCRIPTS, script), ...args], { encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS, GIT_CONFIG_GLOBAL: '/dev/null' } });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};

test('detect: npm scripts, pytest and ruff in pyproject, make targets, installed hooks', () => {
  const root = project({
    'package.json': JSON.stringify({ scripts: { test: 'node --test', lint: 'eslint .', check: '', build: 'tsc' } }),
    'pyproject.toml': '[tool.pytest.ini_options]\naddopts = "-q"\n[tool.ruff]\nline-length = 100\n',
    Makefile: 'all: build\ntest check: deps\n\tpytest\nlint := x\nlint ::= y\n',
  });
  spawnSync('git', ['init', '-q', root]);
  writeFileSync(join(root, '.git', 'hooks', 'pre-commit'), '#!/bin/sh\n', { mode: 0o755 });
  const f = run('project_facts.py', root);
  assert.deepEqual(f.fullCommands, ['npm test', 'npm run lint', 'python3 -m pytest', 'ruff check .', 'make test', 'make check']);
  assert.equal(f.factSources['npm test'], 'package.json');
  assert.equal(f.factSources['make check'], 'Makefile');
  assert.equal(f.hooksInstalled, true);
});

test('detect: nothing from broken, linked or missing files; samples are no hooks', () => {
  const root = project({ 'package.json': '{oops' });
  spawnSync('git', ['init', '-q', root]);   // a new repository holds only sample hooks
  const elsewhere = project({ 'Makefile': 'test:\n\techo\n' });
  symlinkSync(join(elsewhere, 'Makefile'), join(root, 'Makefile'));
  const f = run('project_facts.py', root);
  assert.deepEqual(f.fullCommands, []);
  assert.equal(f.hooksInstalled, false);
  assert.deepEqual(run('project_facts.py', join(root, 'missing')).fullCommands, []);
});

test('layers: built-in, then detected, then the overrides file, key by key; a section the file has wins however short', () => {
  const bare = project({ 'package.json': JSON.stringify({ scripts: { test: 'x' } }) });
  const a = run('profile_snapshot.py', '--layers', bare);
  assert.deepEqual(a.fullCommands, ['npm test']);
  assert.deepEqual([a.from.fullCommands, a.from.models, a.from.guardModes], ['detected', 'built-in', 'built-in']);
  assert.ok(Object.keys(a.models).includes('middle'), 'the model levels are built in');
  const own = project({ 'package.json': JSON.stringify({ scripts: { test: 'x' } }), '.dovestar/profile.md': '# P\n\n## Checks\n\nnone\n\n## Guard modes\n\n- ready_gate: block\n' });
  const b = run('profile_snapshot.py', '--layers', own);
  assert.deepEqual(b.fullCommands, [], 'the file says none, and wins over the detected npm test');
  assert.deepEqual(b.guardModes, { ready_gate: { mode: 'block' } });
  assert.equal(b.from.models, 'built-in');
});

test('layers: model rows replace only the levels they name; an empty Models section keeps the built-in ones; a named folder is read, not the environment\'s', () => {
  const one = project({ '.dovestar/profile.md': '# P\n\n## Models\n\n| Level | Model | Start value |\n|---|---|---|\n| top | x-top | x |\n' });
  const a = run('profile_snapshot.py', '--layers', one);
  assert.equal(a.models.top.model, 'x-top');
  assert.ok(a.models.middle && a.models.entry && a.models.lite, 'the other levels stay built in');
  const empty = project({ '.dovestar/profile.md': '# P\n\n## Models\n\n```\n## Models\n```\n' });
  assert.ok(run('profile_snapshot.py', '--layers', empty).models.middle, 'a Models section with no rows changes nothing');
  const off = run('profile_snapshot.py', '--layers', project({ '.dovestar/profile.md': '# P\n\n## Models\n\nnone\n' }));
  assert.deepEqual([off.models, off.from.models], [{}, 'file'], 'a Models section of "none" means no levels');
  const other = project({ Makefile: 'lint:\n\techo\n' });
  const here = project({ 'package.json': JSON.stringify({ scripts: { test: 'x' } }) });
  const r = spawnSync('python3', ['-B', join(SCRIPTS, 'profile_snapshot.py'), '--layers', other], { encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS, CLAUDE_PROJECT_DIR: here } });
  assert.deepEqual(JSON.parse(r.stdout).fullCommands, ['make lint']);
  const crlf = project({ '.dovestar/profile.md': '# P\r\n\r\n## Checks\r\n\r\n- `make all`: everything\r\n' });
  assert.deepEqual(run('profile_snapshot.py', '--layers', crlf).fullCommands, ['make all'], 'a CRLF file is read too');
});
