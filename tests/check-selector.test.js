// The check selector (plugin/scripts/check_selector.py): which of the profile's commands a change needs.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { SCRIPTS, plan } from './guard-helpers.js';

const made = [];
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }); });
const temp = () => { const d = mkdtempSync(join(tmpdir(), 'dovestar-selector-')); made.push(d); return d; };

const PROFILE = [
  '## Checks', '', '- `npm test`: all', '- `npm run lint`: all', '',
  '## Checks by path', '',
  '- `src/**`: `node --test tests/src.test.js`', '- `docs/**`: `npx markdownlint-cli2`', '- `**/*.md`: `npx markdownlint-cli2`, `bash check-links.sh`',
  '- `package.json`: `npm test`', '- `*`: `echo always`', '',
].join('\n');

function select(args, { cwd = temp(), env = {} } = {}) {
  const r = spawnSync('python3', ['-B', join(SCRIPTS, 'check_selector.py'), ...args], { cwd, encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS, CLAUDE_PROJECT_DIR: '', ...env } });
  return { status: r.status, lines: r.stdout.split('\n').filter(Boolean), err: r.stderr, out: r.stdout };
}
const profileFile = (text = PROFILE) => { const p = join(temp(), 'profile.md'); writeFileSync(p, text); return p; };

test('each changed file brings the commands of every rule that matches it, once, in the order of the first rule', () => {
  const r = select(['--profile', profileFile(), '--files', 'src/a/b.js', 'docs/x.md', 'package.json']);
  assert.equal(r.status, 0, r.err);
  assert.deepEqual(r.lines, ['node --test tests/src.test.js', 'npx markdownlint-cli2', 'bash check-links.sh', 'npm test', 'echo always']);
});

test('"*" matches every file; a file no rule covers is unmapped (stderr and json), with exit 0', () => {
  const only = profileFile('## Checks by path\n\n- `src/**`: `npm test`\n');
  const r = select(['--profile', only, '--files', 'src/a.js', 'LICENSE', 'x/y.txt']);
  assert.equal(r.status, 0);
  assert.deepEqual(r.lines, ['npm test']);
  assert.match(r.err, /^unmapped: LICENSE x\/y\.txt$/m);
  const json = JSON.parse(select(['--profile', only, '--files', 'src/a.js', 'LICENSE', '--json']).out);
  assert.deepEqual(json, { commands: ['npm test'], unmapped: ['LICENSE'] });
  assert.deepEqual(select(['--profile', profileFile(), '--files', 'LICENSE']).lines, ['echo always']);
});

test('a change touching nothing the rules cover prints nothing; "**" crosses folders, "*" does not', () => {
  const p = profileFile('## Checks by path\n\n- `src/*.js`: `one`\n- `lib/**/*.py`: `two`\n- `a?.txt`: `three`\n');
  assert.deepEqual(select(['--profile', p, '--files', 'src/a.js']).lines, ['one']);
  assert.deepEqual(select(['--profile', p, '--files', 'src/deep/a.js']).lines, []);
  assert.deepEqual(select(['--profile', p, '--files', 'lib/a.py', 'lib/x/y/b.py']).lines, ['two']);
  assert.deepEqual(select(['--profile', p, '--files', 'ab.txt', 'abc.txt']).lines, ['three']);
});

test('--full prints the profile\'s whole Checks set', () => {
  const r = select(['--profile', profileFile(), '--full']);
  assert.deepEqual(r.lines, ['npm test', 'npm run lint']);
  assert.equal(select(['--profile', profileFile('## Checks by path\n\n- `*`: `x`\n'), '--full']).status, 2);
});

test('there is no map: exit 2 with the reason', () => {
  const r = select(['--profile', profileFile('# Profile\n'), '--files', 'a.js']);
  assert.equal(r.status, 2);
  assert.match(r.err, /no 'Checks by path' map/);
  assert.equal(select(['--files', 'a.js']).status, 2, 'no profile at all');
});

test('the map comes from the plan file\'s snapshot, or from the profile on disk', () => {
  const dir = temp();
  const planFile = join(dir, 'plan.json');
  writeFileSync(planFile, JSON.stringify({ ...plan(), profile: { commandsByPath: [{ paths: ['src/**'], commands: ['from the plan'] }] } }));
  assert.deepEqual(select(['--plan', planFile, '--files', 'src/a.js']).lines, ['from the plan']);
  mkdirSync(join(dir, '.dovestar'));
  writeFileSync(join(dir, '.dovestar', 'profile.md'), '## Checks by path\n\n- `src/**`: `from the disk`\n');
  assert.deepEqual(select(['--files', 'src/a.js'], { cwd: dir }).lines, ['from the disk']);
  assert.deepEqual(select(['--files', 'src/a.js'], { cwd: dir, env: { CLAUDE_PROJECT_DIR: dir } }).lines, ['from the disk']);
});

test('without --files the change is git\'s: the diff against the base, plus untracked files', () => {
  const dir = temp();
  const git = (...args) => spawnSync('git', ['-C', dir, ...args], { encoding: 'utf8' });
  git('init', '-q');
  mkdirSync(join(dir, 'src'));
  mkdirSync(join(dir, 'docs'));
  writeFileSync(join(dir, 'src', 'a.js'), 'one\n');
  writeFileSync(join(dir, 'docs', 'a.txt'), 'one\n');
  git('add', '.');
  git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'base');
  writeFileSync(join(dir, 'src', 'a.js'), 'two\n');
  mkdirSync(dirname(join(dir, 'docs', 'new.md')), { recursive: true });
  writeFileSync(join(dir, 'docs', 'new.md'), 'new\n');
  const profile = profileFile('## Checks by path\n\n- `src/**`: `test src`\n- `docs/**`: `test docs`\n');
  assert.deepEqual(select(['--profile', profile, '--json'], { cwd: dir }).out.trim(), '{"commands": ["test src", "test docs"], "unmapped": []}');
  assert.deepEqual(select(['--profile', profile, '--base', 'HEAD'], { cwd: dir }).lines, ['test src', 'test docs']);
  assert.equal(select(['--profile', profile, '--base', 'nonsense-ref'], { cwd: dir }).status, 2);
  assert.equal(select(['--profile', profile], { cwd: temp() }).status, 2, 'not a repository');
});

test('Dovestar\'s own profile maps every kind of file it holds', () => {
  const own = join(import.meta.dirname, '..', '.dovestar', 'profile.md');
  const r = select(['--profile', own, '--files', 'plugin/scripts/guard_engine.py', 'tests/guards.test.js', 'practices/0001-x.md', 'plugin/agents/developer.md', 'README.md', 'scripts/records.js']);
  assert.equal(r.status, 0, r.err);
  assert.ok(r.lines.some((l) => l.startsWith('node --test tests/guards.test.js')));
  assert.ok(r.lines.includes('bash scripts/check-style.sh'));
  assert.ok(r.lines.includes('node scripts/records.js --check'));
  assert.ok(r.lines.some((l) => l.startsWith('npx markdownlint-cli2')));
});

test('{files} in a rule\'s command becomes the changed files that rule matched, quoted; a command without it is unchanged', () => {
  const p = profileFile('## Checks by path\n\n- `src/**/*.py`: `ruff check {files}`\n- `tests/*.js`: `node --test {files}`, `node scripts/lint.js`\n- `*`: `echo done`\n');
  const r = select(['--profile', p, '--files', 'src/a/b.py', 'src/c d.py', 'tests/x.js', 'notes.txt', "src/it's.py"]);
  assert.deepEqual(r.lines, ["ruff check src/a/b.py 'src/c d.py' 'src/it'\"'\"'s.py'", 'node --test tests/x.js', 'node scripts/lint.js', 'echo done']);
  const two = select(['--profile', p, '--files', 'tests/x.js', 'tests/y.js']);
  assert.deepEqual(two.lines.slice(0, 2), ['node --test tests/x.js tests/y.js', 'node scripts/lint.js']);
  const json = JSON.parse(select(['--profile', p, '--files', 'src/z.py', '--json']).out);
  assert.deepEqual(json.commands, ['ruff check src/z.py', 'echo done']);
  assert.deepEqual(select(['--profile', p, '--files', 'LICENSE']).lines, ['echo done'], 'no matching file: the rule is not used');
});

test('a changed file whose name starts with - is passed as ./name, so a command does not read it as an option', () => {
  const p = profileFile('## Checks by path\n\n- `*.py`: `ruff check {files}`\n');
  const r = select(['--profile', p, '--files', '-x.py', 'ok.py', '-rf.py', 'dir/-y.py']);
  assert.deepEqual(r.lines, ['ruff check ./-x.py ok.py ./-rf.py dir/-y.py']);
});

test('file names with Arabic letters, or spaces, come through git as they are', () => {
  const dir = temp();
  const git = (...args) => spawnSync('git', ['-C', dir, ...args], { encoding: 'utf8' });
  git('init', '-q');
  mkdirSync(join(dir, 'src'));
  writeFileSync(join(dir, 'src', 'a.py'), 'x\n');
  git('add', '.');
  git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'base');
  writeFileSync(join(dir, 'src', 'a.py'), 'changed\n');
  writeFileSync(join(dir, 'src', 'ملف جديد.py'), 'y\n');
  const profile = profileFile('## Checks by path\n\n- `src/*.py`: `ruff check {files}`\n');
  const r = select(['--profile', profile], { cwd: dir });
  assert.equal(r.status, 0, r.err);
  assert.deepEqual(r.lines, ["ruff check src/a.py 'src/ملف جديد.py'"]);
  assert.equal(r.err, '');
});

test('Jest or Vitest alone: a change runs its related tests first, then the whole script; nothing is narrowed', () => {
  const at = (pkg, files, extra = {}) => {
    const root = mkdtempSync(join(tmpdir(), 'dovestar-related-'));
    made.push(root);
    for (const [name, text] of Object.entries({ 'package.json': JSON.stringify(pkg), 'src/a.ts': '', 'README.md': '', ...extra })) {
      mkdirSync(join(root, name, '..'), { recursive: true });
      writeFileSync(join(root, name), text);
    }
    const r = spawnSync('python3', [join(SCRIPTS, 'check_selector.py'), '--files', ...files], { cwd: root, encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS, CLAUDE_PROJECT_DIR: root } });
    assert.equal(r.status, 0, r.stderr);
    return r.stdout.trim().split('\n');
  };
  assert.deepEqual(at({ scripts: { test: 'vitest run' } }, ['src/a.ts', 'README.md']), ['npx vitest related --run --passWithNoTests src/a.ts', 'npm test']);
  assert.deepEqual(at({ scripts: { test: 'jest' } }, ['src/a.ts']), ['npx jest --passWithNoTests --findRelatedTests src/a.ts', 'npm test']);
  assert.deepEqual(at({ scripts: { test: 'jest' } }, ['README.md']), ['npm test'], 'no module changed');
  for (const test of ['jest --ci', 'tsc && vitest run', 'vitest run --config x', 'node --test', 'myjest'])
    assert.deepEqual(at({ scripts: { test } }, ['src/a.ts']), ['npm test'], `${test}: the whole script, as before`);
  assert.ok(!at({ scripts: { test: 'jest' } }, ['src/a.ts'], { 'packages/b/package.json': '{"scripts":{"test":"jest"}}' }).some((c) => /related/i.test(c)), 'nested packages');
});

test('{file} prints the command once per changed file: bash -n checks one script per run', () => {
  const p = profileFile('## Checks by path\n\n- `**/*.sh`: `bash -n {file}`, `shellcheck {files}`\n');
  const r = select(['--profile', p, '--files', 'scripts/a.sh', 'b c.sh', '-x.sh', 'scripts/a.sh', 'readme.md']);
  assert.equal(r.status, 0, r.err);
  assert.deepEqual(r.lines, ['bash -n scripts/a.sh', "bash -n 'b c.sh'", 'bash -n ./-x.sh', "shellcheck scripts/a.sh 'b c.sh' ./-x.sh"]);
  const both = select(['--profile', profileFile('## Checks by path\n\n- `*.sh`: `tool {file} --with {files}`\n'), '--files', 'a.sh', 'b.sh']);
  assert.deepEqual(both.lines, ['tool a.sh --with a.sh b.sh', 'tool b.sh --with a.sh b.sh'], 'both placeholders filled');
});
