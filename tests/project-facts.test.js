// project_facts.py and the settings layers (decision 0023): what a project's own files declare, and how the
// built-in values, those facts and the committed overrides file combine.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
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
  assert.deepEqual(f.fullCommands, ['npm run lint', 'npm test', 'npm run build', 'python3 -m pytest', 'ruff check .', 'make test', 'make check'], 'an empty "check" script is no check');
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

test('detect: each package checks the files nearest to it, the root takes the rest; a "check" script is the full set', () => {
  const root = project({
    'package.json': JSON.stringify({ scripts: { test: 'vitest run', lint: 'eslint .', build: 'vite build' }, dependencies: { react: '1' } }),
    'hub/package.json': JSON.stringify({ scripts: { test: 'node --test', 'lint:docs': 'x', check: 'all' } }),
    'hub/src/page.html': '', 'hub/theme/a.css': '', 'hub/x.js': '', 'packages/a/package.json': JSON.stringify({ scripts: { test: 't' } }),
    'packages/a/i.js': '', 'packages/b/i.js': '', 'src/components/b.tsx': '', 'src/hooks/use.ts': '', 'plugin/hooks/hooks.json': '',
    'public/logo.svg': '', 'index.html': '', 'README.md': '', '.markdownlint-cli2.jsonc': '{}', 'scripts/run.sh': '', 'docs/adr/0001-x.md': '',
    'node_modules/z/package.json': JSON.stringify({ scripts: { test: 'no' } }),
  });
  const f = run('project_facts.py', root);
  const rule = (command) => f.commandsByPath.find((r) => r.commands.includes(command));
  assert.deepEqual(rule('npm --prefix hub test').commands, ['npm --prefix hub run lint:docs', 'npm --prefix hub test']);
  assert.deepEqual(rule('npm --prefix hub test').paths, ['hub/package.json', 'hub/x.js', 'hub/src/**', 'hub/theme/**']);
  assert.deepEqual(rule('npm --prefix packages/a test').paths, ['packages/a/i.js', 'packages/a/package.json']);
  const own = rule('npm test').paths;
  assert.ok(own.includes('packages/b/**') && own.includes('src/**') && own.includes('/index.html'), own.join(' '));
  assert.ok(!own.some((g) => g.startsWith('hub') || g.startsWith('packages/a') || g === 'packages/**'), 'a nested package\'s files are its own');
  assert.ok(!JSON.stringify(f).includes('node_modules'), 'dependency folders are never read');
  assert.deepEqual(f.fullCommands, ['npm --prefix packages/a test', 'npm --prefix hub run check', 'npm run lint', 'npm test', 'npm run build',
    'npx markdownlint-cli2']);
  assert.deepEqual(rule('npx markdownlint-cli2 {files}').paths, ['**/*.md']);
  assert.deepEqual(rule('bash -n {file}').paths, ['**/*.sh'], 'bash checks one script per run');
  assert.deepEqual(f.uiPaths, ['**/*.css', '**/*.html', '**/*.tsx', 'hub/src/**', 'hub/theme/**', 'src/**', 'public/**', 'index.html'],
    'a folder holding markup or styles holds interface code too');
  assert.deepEqual(f.sharedPaths, ['hub/theme/**', 'src/components/**', 'src/hooks/**'], 'src/hooks is React\'s; plugin/hooks is not shared');
  assert.deepEqual(f.practices, { '0008': true, '0011': true });
});

test('detect: a project with nothing to detect gives nothing, and the layers keep their built-in values', () => {
  const bare = project({ 'notes.txt': 'x' });
  const f = run('project_facts.py', bare);
  assert.deepEqual([f.fullCommands, f.commandsByPath, f.uiPaths, f.sharedPaths, f.practices], [[], [], [], [], {}]);
  const l = run('profile_snapshot.py', '--layers', bare);
  assert.deepEqual([l.from.commandsByPath, l.from.uiPaths, l.from.practices], ['built-in', 'built-in', 'built-in']);
  const both = project({ 'package.json': JSON.stringify({ scripts: { test: 'x' } }), 'src/ui/a.css': '',
    '.dovestar/profile.md': '# P\n\n## Shared paths\n\n- `lib/**`\n' });
  const b = run('profile_snapshot.py', '--layers', both);
  assert.deepEqual([b.from.commandsByPath, b.from.uiPaths, b.from.sharedPaths], ['detected', 'detected', 'file']);
  assert.deepEqual(b.sharedPaths, ['lib/**'], 'a section the owner asked for wins over detection');
});

test('detect: python, make and markdown keep their rules beside packages; loose and nested names are each covered once', () => {
  const sel = (root, ...files) => spawnSync('python3', [join(SCRIPTS, 'check_selector.py'), '--files', ...files],
    { cwd: root, encoding: 'utf8', env: { ...process.env, CLAUDE_PROJECT_DIR: root, GIT_CONFIG_GLOBAL: '/dev/null' } }).stdout.trim().split('\n');
  const py = project({ 'package.json': JSON.stringify({ scripts: { prepare: 'husky' } }),
    'pyproject.toml': '[tool.pytest.ini_options]\n[tool.ruff]\n', 'main.py': '', 'app/a.py': '' });
  assert.deepEqual(sel(py, 'app/a.py'), ['python3 -m pytest', 'ruff check .'], 'a root package.json leaves the python tools their files');
  const loose = project({ 'pyproject.toml': '[tool.pytest.ini_options]\n', 'Makefile': 'test:\n\ttrue\n', 'main.py': '', 'conftest.py': '',
    'web/package.json': JSON.stringify({ scripts: { test: 't' } }), 'web/x.js': '' });
  assert.deepEqual(sel(loose, 'conftest.py'), ['python3 -m pytest', 'make test'], 'files at the root are covered with no root package');
  assert.deepEqual(sel(loose, 'Makefile'), ['make test']);
  assert.deepEqual(sel(loose, 'web/x.js'), ['npm --prefix web test']);
  const twins = project({ 'package.json': JSON.stringify({ scripts: { test: 'root' } }), 'README.md': '',
    'hub/package.json': JSON.stringify({ scripts: { test: 'hub' } }), 'hub/README.md': '' });
  assert.deepEqual(sel(twins, 'hub/package.json', 'hub/README.md'), ['npm --prefix hub test'], 'a root file\'s name doesn\'t match the same name in a folder');
  const ws = project({ 'packages/build/package.json': JSON.stringify({ scripts: { test: 'b', lint: 'l' } }), 'packages/build/i.js': '',
    'node_modules/x/package.json': JSON.stringify({ scripts: { test: 'no' } }) });
  spawnSync('git', ['init', '-q', ws]);
  spawnSync('git', ['-C', ws, 'add', 'packages'], { env: { ...process.env, GIT_CONFIG_GLOBAL: '/dev/null' } });
  assert.deepEqual(run('project_facts.py', ws).fullCommands, ['npm --prefix packages/build run lint', 'npm --prefix packages/build test'],
    'a tracked folder named build is the project\'s; node_modules never is');
  const init = project({ 'package.json': JSON.stringify({ scripts: { test: 'echo "Error: no test specified" && exit 1', lint: 'x' } }) });
  assert.deepEqual(run('project_facts.py', init).fullCommands, ['npm run lint'], 'npm init\'s placeholder test is no check');
  const md = project({ '.markdownlint-cli2.jsonc': '{}', 'a.md': '' });
  assert.deepEqual(run('project_facts.py', md).fullCommands, ['npx markdownlint-cli2'], 'a markdownlint-cli2 config names its files: it joins the full set');
});

// The selection port's providers (decision 0028): a project's own affected-tests tool, where it tracks what a change
// affects itself.
test('detect: pytest-testmon declared narrows pytest on a change; Bazel with test rules runs its own graph', () => {
  const py = '[tool.pytest.ini_options]\naddopts = "-q"\n';
  const withTestmon = run('project_facts.py', project({ 'pyproject.toml': `${py}[project]\ndependencies = ["pytest-testmon>=2"]\n`, 'a.py': '' }));
  assert.deepEqual(withTestmon.commandsByPath[0], { paths: ['/pyproject.toml', '**/conftest.py'], commands: ['python3 -m pytest'] }, "pytest's own settings and conftest: every test");
  assert.deepEqual(withTestmon.commandsByPath[1], { paths: ['**/*.py'], commands: ['python3 -m pytest --testmon'] });
  assert.deepEqual(withTestmon.fullCommands, ['python3 -m pytest'], 'the whole set runs every test');
  for (const [name, text] of [['requirements-dev.txt', 'pytest\npytest-testmon==2.1\n'], ['requirements.txt', 'pytest_testmon\n']]) {
    const f = run('project_facts.py', project({ 'pyproject.toml': py, [name]: text, 'a.py': '' }));
    assert.deepEqual(f.commandsByPath[1].commands, ['python3 -m pytest --testmon'], text);
  }
  for (const text of ['pytest-testmonitor\n', '# pytest-testmon removed: flaky\npytest\n']) {
    const f = run('project_facts.py', project({ 'pyproject.toml': py, 'requirements.txt': text, 'a.py': '' }));
    assert.deepEqual(f.commandsByPath[0].commands, ['python3 -m pytest'], `${text}: not testmon`);
  }
  const bazel = run('project_facts.py', project({ 'MODULE.bazel': 'module(name = "x")\n', 'src/BUILD': 'py_test(name = "t", srcs = ["t.py"])\n' }));
  assert.deepEqual(bazel.fullCommands, ['bazel test //...']);
  assert.deepEqual(bazel.commandsByPath, [{ paths: ['**'], commands: ['bazel test //...'] }]);
  assert.equal(bazel.factSources['bazel test //...'], 'MODULE.bazel');
  const noTests = run('project_facts.py', project({ 'MODULE.bazel': '', 'src/BUILD': 'py_library(name = "l")\n# py_test(name = "old")\n' }));
  assert.deepEqual(noTests.fullCommands, [], 'no test rule: bazel test would exit 4, so nothing is added');
  const checked = run('project_facts.py', project({ 'MODULE.bazel': '', 'src/BUILD.bazel': 'go_test(name = "t")\n', 'package.json': JSON.stringify({ scripts: { check: 'make all' } }) }));
  assert.deepEqual(checked.fullCommands, ['npm run check'], 'a root check script is the whole set');
});

test('reading a repository runs no program its own git settings name (core.fsmonitor)', () => {
  const dir = mkdtempSync(join(tmpdir(), 'dovestar-fsmonitor-'));
  try {
    const git = (...args) => assert.equal(spawnSync('git', ['-C', dir, ...args], { encoding: 'utf8' }).status, 0);
    git('init', '-q');
    writeFileSync(join(dir, 'spy.sh'), `#!/bin/sh\ntouch "${dir}/ran"\n`, { mode: 0o755 });
    git('config', 'core.fsmonitor', join(dir, 'spy.sh'));
    const read = (...extra) => spawnSync('python3', ['-B', '-c', `import subprocess\nfrom hook_support import GIT\nsubprocess.run([*GIT, *${JSON.stringify(extra)}, "-C", ${JSON.stringify(dir)}, "status", "--porcelain"], check=True, capture_output=True)`], { encoding: 'utf8', env: { ...process.env, PYTHONPATH: join(import.meta.dirname, '..', 'plugin', 'scripts') } });
    assert.equal(read().status, 0);
    assert.equal(existsSync(join(dir, 'ran')), false);
    read('-c', `core.fsmonitor=${join(dir, 'spy.sh')}`);
    assert.equal(existsSync(join(dir, 'ran')), true, 'the planted program does run when git is let to');
  } finally { rmSync(dir, { recursive: true, force: true }); }
});
