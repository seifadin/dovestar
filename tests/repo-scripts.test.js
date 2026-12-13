// The repository's own guards and packaging: the names check, the commit-message check and the
// packaged plugin, each with a case it must catch and one it must let through (practice 0003).
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync, mkdirSync, copyFileSync, readFileSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const made = [];
after(() => { for (const dir of made) rmSync(dir, { recursive: true, force: true }); });
function tempDir(prefix) {
  const dir = mkdtempSync(join(tmpdir(), prefix));
  made.push(dir);
  return dir;
}

const REPO = join(import.meta.dirname, '..');
const sh = (cwd, ...args) => spawnSync('bash', args, { cwd, encoding: 'utf8' });

function namesRepo(list) {
  const dir = tempDir('dovestar-names-');
  spawnSync('git', ['init', '-q'], { cwd: dir });
  mkdirSync(join(dir, 'scripts'));
  for (const file of ['check-names.sh', 'common.sh']) copyFileSync(join(REPO, 'scripts', file), join(dir, 'scripts', file));
  if (list !== undefined) writeFileSync(join(dir, '.git', 'info', 'dovestar-blocked-names'), list);
  const stage = (file, text) => {
    writeFileSync(join(dir, file), text);
    spawnSync('git', ['add', file], { cwd: dir });
  };
  return { dir, stage };
}

test('names check: a staged line naming a listed project stops the commit, in any case', () => {
  const { dir, stage } = namesRepo('# my other projects\nAcmeApp\n');
  stage('a.md', 'Built for the ACMEAPP team.\n');
  const r = sh(dir, 'scripts/check-names.sh');
  assert.equal(r.status, 1, r.stdout);
  assert.match(r.stdout, /names another project/);
});

test('names check: a listed name in a file path is caught too', () => {
  const { dir, stage } = namesRepo('acmeapp\n');
  stage('acmeapp-notes.md', 'plain\n');
  assert.equal(sh(dir, 'scripts/check-names.sh').status, 1);
});

test('names check: clean lines pass, and so does a missing or empty list', () => {
  const clean = namesRepo('acmeapp\n');
  clean.stage('a.md', 'Nothing to see.\n');
  assert.equal(sh(clean.dir, 'scripts/check-names.sh').status, 0);
  const none = namesRepo();
  none.stage('a.md', 'acmeapp\n');
  assert.equal(sh(none.dir, 'scripts/check-names.sh').status, 0);
  const empty = namesRepo('\n# only a comment\n');
  empty.stage('a.md', 'acmeapp\n');
  assert.equal(sh(empty.dir, 'scripts/check-names.sh').status, 0);
});

test('names check --all: finds a name in a committed file', () => {
  const { dir, stage } = namesRepo('acmeapp\n');
  stage('a.md', 'acmeapp\n');
  spawnSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'x'], { cwd: dir });
  assert.equal(sh(dir, 'scripts/check-names.sh', '--all').status, 1);
});

test('commit message: a valid header passes; an unknown scope or a long header fails', () => {
  const dir = tempDir('dovestar-msg-');
  const message = (text) => {
    const file = join(dir, 'MSG');
    writeFileSync(file, `${text}\n`);
    return sh(REPO, 'scripts/commit-msg-hook.sh', file).status;
  };
  assert.equal(message('feat(plugin): add a rule'), 0);
  assert.notEqual(message('feat(nowhere): add a rule'), 0);
  assert.notEqual(message('added a rule'), 0);
  assert.notEqual(message(`fix(docs): ${'x'.repeat(100)}`), 0);
});

test('packaging: the plugin, the license and the accepted Core cards only', () => {
  const out = tempDir('dovestar-pkg-');
  const r = sh(REPO, 'scripts/package-plugin.sh', out);
  assert.equal(r.status, 0, r.stdout + r.stderr);
  const list = spawnSync('python3', ['-c', 'import sys,zipfile;print("\\n".join(zipfile.ZipFile(sys.argv[1]).namelist()))', join(out, 'dovestar.plugin')], { encoding: 'utf8' }).stdout.split('\n');
  assert.ok(list.includes('.claude-plugin/plugin.json'), 'manifest at the top level');
  assert.ok(list.includes('LICENSE'));
  const cards = list.filter((f) => f.startsWith('skills/plan/references/practices/')).map((f) => f.split('/').pop()).sort();
  const core = readdirSync(join(REPO, 'practices')).filter((f) => /^\d{4}-/.test(f)).filter((f) => {
    const text = readFileSync(join(REPO, 'practices', f), 'utf8');
    return /^- \*\*Priority:\*\* Core$/m.test(text) && /^- \*\*Status:\*\* Accepted$/m.test(text);
  }).sort();
  assert.ok(core.length > 0);
  assert.deepEqual(cards, core);
});

const CLEAN = ['Validating plugin manifest: x', 'Hosts: raw.githubusercontent.com (declared)', 'Hosts not read for: hooks (1), skills (5)',
  '√ These checks found nothing to report', 'i Advice (does not change the verdict):', '  > README.md: This README has no line that installs "dovestar" from a marketplace.', '√ Validation passed'].join('\n');
function judge(text) {
  const file = join(tempDir('dovestar-validate-'), 'out.txt');
  writeFileSync(file, `${text}\n`);
  return sh(REPO, 'scripts/check-plugin.sh', '--output', file).status;
}

test('plugin validation: a clean pass with only advice passes', () => {
  assert.equal(judge(CLEAN), 0);
});

test('plugin validation: a pass with a warning, undeclared hosts or a failure stops the push', () => {
  assert.equal(judge(CLEAN.replace('√ These checks', '‼ Found 1 plugin directory warning:\n  > icon: ICON_INVALID\n√ These checks')), 1);
  assert.equal(judge(CLEAN.replace('Hosts: raw.githubusercontent.com (declared)', 'Hosts not declared: list what these parts reach')), 1);
  assert.equal(judge(CLEAN.replace('√ Validation passed', '✘ Validation failed')), 1);
  assert.equal(judge(CLEAN.replace('√ These checks', '‼ Found 1 warning:\n  > plugin.json: unknown field\n√ These checks').replace('√ Validation passed', '√ Validation passed with warnings')), 1);
  assert.equal(judge(CLEAN.replace('√ These checks', '× Found 1 problem the plugin directory refuses:\n√ These checks')), 1);
  assert.equal(judge(CLEAN.replace('√ Validation passed', '')), 1);
});

test('plugin validation: with two outputs (plugin and marketplace), every verdict must be clean', () => {
  assert.equal(judge(`${CLEAN}\n${CLEAN}`), 0);
  assert.equal(judge(`${CLEAN}\n✘ Validation failed`), 1);
  assert.equal(judge(`${CLEAN}\n√ Validation passed with warnings`), 1);
});

test('plugin validation: the verdict mark may differ by terminal, and advice may say "error"', () => {
  assert.equal(judge(CLEAN.replace('√ Validation passed', '✔ Validation passed')), 0);
  assert.equal(judge(CLEAN.replace('from a marketplace.', 'from a marketplace; an error-free install.')), 0);
});

test('style check: a planted long line fails it; without the tools it fails and says how to install them', () => {
  const dir = tempDir('dovestar-style-');
  spawnSync('git', ['init', '-q'], { cwd: dir });
  mkdirSync(join(dir, 'scripts'));
  mkdirSync(join(dir, 'plugin', 'scripts'), { recursive: true });
  copyFileSync(join(REPO, 'scripts', 'check-style.sh'), join(dir, 'scripts', 'check-style.sh'));
  copyFileSync(join(REPO, 'ruff.toml'), join(dir, 'ruff.toml'));
  writeFileSync(join(dir, 'plugin', 'scripts', 'planted.py'), `X = "${'x'.repeat(130)}"\n`);
  spawnSync('git', ['add', '-A'], { cwd: dir });
  const bare = spawnSync('bash', ['scripts/check-style.sh'], { cwd: dir, encoding: 'utf8', env: { PATH: '/usr/bin:/bin' } });
  const tools = spawnSync('bash', ['-c', 'command -v ruff && command -v shellcheck'], { encoding: 'utf8' }).status === 0;
  if (tools) {
    const r = spawnSync('bash', ['scripts/check-style.sh'], { cwd: dir, encoding: 'utf8' });
    assert.equal(r.status, 1, r.stdout);
    assert.match(r.stdout, /E501/);
  } else {
    assert.equal(bare.status, 1);
  }
  if (bare.stdout.includes('Missing')) assert.match(bare.stdout, /pip install -r requirements-dev\.txt/);
});
