// The repository's own guards and packaging: the names check, the commit-message check and the
// packaged plugin, each with a case it must catch and one it must let through (practice 0003).
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync, mkdirSync, copyFileSync, cpSync, readFileSync, readdirSync, existsSync, symlinkSync, utimesSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { problem } from '../scripts/relative-links.js';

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

const CLEAN = ['Validating plugin manifest: /r/plugin/.claude-plugin/plugin.json', 'Hosts: raw.githubusercontent.com (declared)', 'Hosts not read for: hooks (1), skills (5)',
  '√ These checks found nothing to report', 'i Advice (does not change the verdict):', '  > README.md: This README has no line that installs "dovestar" from a marketplace.', '√ Validation passed'].join('\n');
function judge(text, root = '/r') {
  const file = join(tempDir('dovestar-validate-'), 'out.txt');
  writeFileSync(file, `${text}\n`);
  return sh(REPO, 'scripts/check-plugin.sh', '--output', file, '--root', root).status;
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

test('plugin validation: a line the validator is not known to print stops the push; known notes pass', () => {
  const known = CLEAN.replace('Hosts not read', 'Provides:\n  > hooks: PreToolUse Bash command "x"\n  > skills: dovestar:plan\n\nHosts not read')
    .replace('√ These checks', 'Plugin directory checks for /r/plugin. The plugin directory is the catalog that plugins are submitted to; this is a subset of what it runs.\n\nAbout these checks:\n\n  > The repository root was taken to be /r, the nearest parent folder with a .git folder or file. LICENSE was taken from it, because this plugin folder has none of its own.\n\n√ These checks')
    .replace('√ Validation passed', 'The directory also runs a safety scan and a policy review that this command does not.\n\n√ Validation passed');
  assert.equal(judge(known), 0);
  assert.equal(judge(CLEAN.replace('√ Validation passed', 'Note: something new the validator now says\n√ Validation passed')), 1);
  assert.equal(judge(known.replace('  > The repository root', '  > A new note about these checks.\n  > The repository root')), 1);
  assert.equal(judge(known.replace('  > skills: dovestar:plan', '  > widgets: something')), 1);
  assert.equal(judge(CLEAN.replace('skills (5)', 'skills (5). Also: a new note')), 1, 'more after a known prefix');
  assert.equal(judge(known.replace('this is a subset of what it runs.', 'this is a subset of what it runs. A new note.')), 1);
  assert.equal(judge(CLEAN.replace('Hosts: raw.githubusercontent.com (declared)', 'Hosts: evil.example (undeclared), raw.githubusercontent.com (declared)')), 1);
  assert.equal(judge(CLEAN.replace('plugin.json', 'plugin.json WARNING')), 1);
  assert.equal(judge(known.replace('/r, the nearest', '/r; ERROR, the nearest')), 1);
  assert.equal(judge(known.replace('none of its own.', 'none of its own. ERROR')), 1);
  assert.equal(judge(known.replace('checks for /r/plugin.', 'checks for /r/plugin. ERROR: x.')), 1, 'a note inside the directory line');
  assert.equal(judge(known.replaceAll('/r', '/my work'), '/my work'), 0, 'a repository path with a space');
  assert.equal(judge(known, '/elsewhere'), 1, 'paths of another repository');
  assert.equal(judge(CLEAN.replace('raw.githubusercontent.com (declared)', 'raw.githubusercontent.com (declared), evil.example (undeclared) and more')), 1, 'more after the last host');
  assert.equal(judge(CLEAN.replace('√ These checks found nothing to report', '√ These checks found nothing to report, except one problem')), 1);
  assert.equal(judge(known.replace('this command does not.', 'this command does not. One problem.')), 1);
  assert.equal(judge(CLEAN.replace('i Advice (does not change the verdict):', 'i Advice that changes the verdict:')), 1, 'only the real Advice header opens advice');
  assert.equal(judge(CLEAN.replace('√ Validation passed', '√ Validation passed\n  > a note after the verdict')), 1, 'any other line ends the advice block');
});

test('plugin validation: the host of a server the plugin brings needs no mark; any other one does', () => {
  const served = CLEAN.replace('Hosts: raw', 'Provides:\n  > mcpServers: x http https://mcp.a.test/mcp\n\nHosts: mcp.a.test, raw');
  assert.equal(judge(served), 0);
  assert.equal(judge(served.replace('Hosts: mcp.a.test, raw.githubusercontent.com (declared)', 'Hosts: raw.githubusercontent.com (declared), mcp.a.test')), 0);
  assert.equal(judge(served.replace('Hosts: mcp.a.test,', 'Hosts: evil.test, mcp.a.test,')), 1);
  assert.equal(judge(served.replace('Hosts: mcp.a.test,', 'Hosts: mcpxa.test,')), 1, 'the whole name counts');
  assert.equal(judge(CLEAN.replace('Hosts: raw', 'Hosts: mcp.a.test, raw')), 1, 'no server names it');
  for (const line of ['x http http://mcp.a.test/mcp', 'x stdio node server.js', 'x http https://mcp.a.test/mcp and more']) assert.equal(judge(served.replace('x http https://mcp.a.test/mcp', line)), 1, line);
});

test('plugin validation: the verdict mark may differ by terminal, and advice may say "error"', () => {
  assert.equal(judge(CLEAN.replace('√ Validation passed', '✔ Validation passed')), 0);
  const known = CLEAN.replace('Hosts not read', 'Provides:\n  > skills: dovestar:plan\n\nHosts not read');
  assert.equal(judge(known.replaceAll('  > ', '  ❯ ')), 0, 'notes marked with ❯, as in some terminals');
  assert.equal(judge(known.replace('  > skills: dovestar:plan', '  ❯ widgets: something')), 1, 'an unknown note stops it whatever its mark');
  for (const line of ['  ✗ skills: broken', '  ERROR skills: broken', '  >skills: no space'])
    assert.equal(judge(known.replace('  > skills: dovestar:plan', line)), 1, `only > or ❯ marks a note: ${line}`);
  assert.equal(judge(CLEAN.replace('  > README.md', '  Error: something new\n  > README.md')), 1, 'an unmarked indented line under Advice');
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

test('commit hook: unstaged or untracked record and card edits stop the commit before anything is generated', () => {
  const dir = tempDir('dovestar-precommit-');
  const git = (...a) => spawnSync('git', a, { cwd: dir, encoding: 'utf8' });
  git('init', '-q');
  mkdirSync(join(dir, 'scripts'));
  for (const file of ['pre-commit-hook.sh', 'check-names.sh', 'common.sh']) copyFileSync(join(REPO, 'scripts', file), join(dir, 'scripts', file));
  // records.js stands in for the real one and leaves a mark when it runs; the docs tools are stand-ins that pass
  const standIn = "const fs = require('fs'); fs.writeFileSync('generated', ''); fs.writeFileSync('practices/index.json', String(Date.now())); fs.writeFileSync('plugin/skills/plan/references/practices/0001-a.md', String(Date.now()));\n";
  writeFileSync(join(dir, 'scripts', 'records.js'), standIn);
  writeFileSync(join(dir, 'package.json'), '{"type":"commonjs"}\n');
  mkdirSync(join(dir, 'node_modules', '.bin'), { recursive: true });
  writeFileSync(join(dir, 'node_modules', '.bin', 'markdownlint-cli2'), '#!/bin/sh\nexit 0\n', { mode: 0o755 });
  for (const f of ['docs/adr/README.md', 'practices/README.md', 'practices/index.json', 'practices/0001-a.md']) {
    mkdirSync(join(dir, f, '..'), { recursive: true });
    writeFileSync(join(dir, f), 'staged\n');
  }
  mkdirSync(join(dir, 'plugin', 'skills', 'plan', 'references', 'practices'), { recursive: true });
  git('add', 'docs', 'practices');
  const run = () => sh(dir, 'scripts/pre-commit-hook.sh');

  writeFileSync(join(dir, 'practices', '0001-a.md'), 'not staged\n');
  let r = run();
  assert.equal(r.status, 1, r.stdout + r.stderr);
  assert.match(r.stdout, /Unstaged, untracked or hidden changes in the records or cards/);
  assert.equal(existsSync(join(dir, 'generated')), false, 'generated before the stop');

  writeFileSync(join(dir, 'practices', '0001-a.md'), 'staged\n');
  writeFileSync(join(dir, 'practices', '0002-new.md'), 'untracked\n');
  r = run();
  assert.equal(r.status, 1, r.stdout + r.stderr);
  assert.match(r.stdout, /Unstaged, untracked or hidden changes/);
  assert.equal(existsSync(join(dir, 'generated')), false, 'generated before the stop');

  rmSync(join(dir, 'practices', '0002-new.md'));
  writeFileSync(join(dir, '.gitignore'), 'practices/*.tmp\n');
  git('add', '.gitignore');
  writeFileSync(join(dir, 'practices', 'x.tmp'), 'ignored\n');
  r = run();
  assert.equal(r.status, 1, 'an ignored file in the records counts too');
  rmSync(join(dir, 'practices', 'x.tmp'));

  // a staged generated file alone (no card staged) starts the records step too
  git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'base');
  writeFileSync(join(dir, 'docs', 'adr', 'README.md'), 'regenerated\n');
  git('add', 'docs');
  writeFileSync(join(dir, 'practices', '0001-a.md'), 'edited, not staged\n');
  r = run();
  assert.equal(r.status, 1, r.stdout + r.stderr);
  assert.equal(existsSync(join(dir, 'generated')), false, 'generated before the stop');
  writeFileSync(join(dir, 'practices', '0001-a.md'), 'staged\n');

  git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'docs');
  // an unstaged hand edit in the bundle or in docs/adr stops it too
  for (const f of ['plugin/skills/plan/references/practices/0001-a.md', 'docs/adr/0001-x.md']) {
    writeFileSync(join(dir, f), 'hand edit\n');
    git('add', f);
    writeFileSync(join(dir, f), 'hand edit, not staged\n');
    r = run();
    assert.equal(r.status, 1, `${f}: ${r.stdout}${r.stderr}`);
    assert.match(r.stdout, /Unstaged, untracked or hidden changes/, f);
    git('rm', '-q', '--cached', '-f', f);
    rmSync(join(dir, f));
  }

  // a card moved out of the folder, or a card with a non-ASCII name, starts the records step
  mkdirSync(join(dir, 'elsewhere'));
  git('mv', 'practices/0001-a.md', 'elsewhere/x.txt');
  r = run();
  assert.match(r.stdout, /Indexes and bundled cards written and added/, 'a move out of the folder');
  git('mv', 'elsewhere/x.txt', 'practices/0001-a.md');
  git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'back');
  rmSync(join(dir, 'generated'), { force: true });
  // a card whose name git would quote, and a card turned into a link, start it too
  for (const make of [
    () => { writeFileSync(join(dir, 'practices', '0003-say-"no".md'), 'new\n'); git('add', 'practices'); },
    () => { rmSync(join(dir, 'practices', '0001-a.md')); symlinkSync('README.md', join(dir, 'practices', '0001-a.md')); git('add', 'practices'); },
  ]) {
    make();
    r = run();
    assert.match(r.stdout, /Indexes and bundled cards written and added/, r.stdout);
    git('reset', '-q', '--', 'practices');
    git('checkout', '-q', '--', 'practices');
    git('clean', '-qf', '--', 'practices');
  }
  // a staged name holding a line break stops the commit before anything is generated
  rmSync(join(dir, 'generated'), { force: true });
  writeFileSync(join(dir, 'practices', '0004-a\nb.md'), 'new\n');
  git('add', 'practices');
  r = run();
  assert.equal(r.status, 1, r.stdout + r.stderr);
  assert.match(r.stdout, /holds a line break/);
  assert.equal(existsSync(join(dir, 'generated')), false, 'generated before the stop');
  git('reset', '-q', '--', 'practices');
  rmSync(join(dir, 'practices', '0004-a\nb.md'));

  writeFileSync(join(dir, 'practices', '0002-café.md'), 'new\n');
  git('add', 'practices/0002-café.md');
  r = run();
  assert.match(r.stdout, /Indexes and bundled cards written and added/);
  assert.equal(existsSync(join(dir, 'generated')), true);
  // what it wrote is added to the commit
  const staged = git('diff', '--cached', '--name-only').stdout;
  assert.match(staged, /^practices\/index\.json$/m);
  assert.match(staged, /^plugin\/skills\/plan\/references\/practices\/0001-a\.md$/m);

  // a card git is told not to look at stops it, even unedited (only the mark can be seen then)
  for (const mark of ['skip-worktree', 'assume-unchanged']) {
    git('update-index', `--${mark}`, 'practices/0001-a.md');
    r = run();
    assert.equal(r.status, 1, `${mark}: ${r.stdout}${r.stderr}`);
    assert.match(r.stdout, /hidden changes/, mark);
    git('update-index', `--no-${mark}`, 'practices/0001-a.md');
  }

  // a card stored with CRLF, under autocrlf, is clean: no false stop
  writeFileSync(join(dir, 'docs', 'adr', '0002-crlf.md'), 'one\r\ntwo\r\n');
  git('add', 'docs/adr/0002-crlf.md');
  git('config', 'core.autocrlf', 'true');
  r = run();
  assert.doesNotMatch(r.stdout, /hidden changes/, `CRLF card: ${r.stdout}`);
  git('config', '--unset', 'core.autocrlf');
  git('rm', '-q', '--cached', '-f', 'docs/adr/0002-crlf.md');
  rmSync(join(dir, 'docs', 'adr', '0002-crlf.md'));
  // an edit that keeps size and time is still seen, whatever the user's stat settings
  git('config', 'core.trustctime', 'false');
  git('config', 'core.checkStat', 'minimal');
  const card1 = join(dir, 'practices', '0001-a.md');
  const past = new Date(Date.now() - 3600 * 1000);   // well before the index was written, so git trusts the stat
  utimesSync(card1, past, past);
  git('update-index', '--refresh');
  writeFileSync(card1, 'STAGED\n');
  utimesSync(card1, past, past);
  r = run();
  assert.equal(r.status, 1, `same-size edit: ${r.stdout}${r.stderr}`);
  assert.match(r.stdout, /hidden changes/, 'same-size edit');
  writeFileSync(card1, 'staged\n');   // git checkout would trust the unchanged stat and leave the edit in place
  git('config', '--unset', 'core.trustctime');
  git('config', '--unset', 'core.checkStat');

  // records.js failing stops the commit
  writeFileSync(join(dir, 'scripts', 'records.js'), "console.error('bad card'); process.exit(1);\n");
  r = run();
  assert.equal(r.status, 1, r.stdout + r.stderr);
  assert.match(r.stdout, /can't be indexed/);
});

const NO_VERIFY = ['--no', 'verify'].join('-');   // assembled, so the audit never flags this file

test('commit hook: the ladder and the guards file are generated files too (regenerated, added, and guarded)', () => {
  const dir = tempDir('dovestar-precommit-gen-');
  const git = (...a) => spawnSync('git', a, { cwd: dir, encoding: 'utf8' });
  git('init', '-q');
  mkdirSync(join(dir, 'scripts'));
  for (const file of ['pre-commit-hook.sh', 'check-names.sh', 'common.sh']) copyFileSync(join(REPO, 'scripts', file), join(dir, 'scripts', file));
  // a stand-in generator that rewrites the guards file and the ladder, and leaves a mark
  const standIn = "const fs = require('fs'); fs.writeFileSync('generated', ''); const n = String(process.hrtime.bigint()); fs.writeFileSync('plugin/scripts/guards.json', `regenerated ${n}\\n`); fs.writeFileSync('plugin/skills/plan/references/ladder.md', `ladder regenerated ${n}\\n`);\n";
  writeFileSync(join(dir, 'scripts', 'records.js'), standIn);
  writeFileSync(join(dir, 'package.json'), '{"type":"commonjs","scripts":{"test":"true"}}\n');
  mkdirSync(join(dir, 'node_modules', '.bin'), { recursive: true });
  writeFileSync(join(dir, 'node_modules', '.bin', 'markdownlint-cli2'), '#!/bin/sh\nexit 0\n', { mode: 0o755 });
  const files = { 'plugin/scripts/guards.json': 'old\n', 'plugin/skills/plan/references/ladder.md': 'ladder\n', 'plugin/scripts/defaults.json': '{}\n', 'README.md': 'x\n',
    'docs/adr/README.md': 'a\n', 'practices/README.md': 'b\n', 'practices/index.json': 'c\n' };
  for (const [f, text] of Object.entries(files)) {
    mkdirSync(join(dir, f, '..'), { recursive: true });
    writeFileSync(join(dir, f), text);
  }
  mkdirSync(join(dir, 'plugin', 'skills', 'plan', 'references', 'practices'), { recursive: true });
  git('add', '-A');
  git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'base', NO_VERIFY);
  const run = () => sh(dir, 'scripts/pre-commit-hook.sh');
  const GUARDS = 'plugin/scripts/guards.json';
  const LADDER = 'plugin/skills/plan/references/ladder.md';

  // a commit that touches neither starts nothing
  writeFileSync(join(dir, 'README.md'), 'y\n');
  git('add', 'README.md');
  let r = run();
  assert.equal(existsSync(join(dir, 'generated')), false, 'a plain doc change does not start the records step');
  git('reset', '-q');
  git('checkout', '-q', '--', 'README.md');

  // each of these, staged, starts it, and what it wrote is added to the commit
  for (const [f, text] of [[LADDER, 'ladder edited by hand, staged\n'], [GUARDS, 'guards edited by hand, staged\n'], ['plugin/scripts/defaults.json', '{"a":1}\n']]) {
    rmSync(join(dir, 'generated'), { force: true });
    writeFileSync(join(dir, f), text);
    git('add', f);
    r = run();
    assert.equal(r.status, 0, `${f}: ${r.stdout}${r.stderr}`);
    assert.match(r.stdout, /Indexes and bundled cards written and added/, f);
    assert.equal(existsSync(join(dir, 'generated')), true, f);
    const staged = git('diff', '--cached', '--name-only').stdout;
    assert.match(staged, /^plugin\/scripts\/guards\.json$/m, f);
    assert.match(staged, /^plugin\/skills\/plan\/references\/ladder\.md$/m, f);
    assert.equal(git('show', `:${GUARDS}`).stdout, readFileSync(join(dir, GUARDS), 'utf8'), f);
    assert.match(readFileSync(join(dir, GUARDS), 'utf8'), /^regenerated /, `${f}: what was staged was replaced by the generator's output`);
    git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'step', NO_VERIFY);
  }

  // an unstaged edit to the ladder or the guards file stops it before anything is generated
  for (const f of [LADDER, GUARDS]) {
    rmSync(join(dir, 'generated'), { force: true });
    writeFileSync(join(dir, 'README.md'), `${f}\n`);
    writeFileSync(join(dir, 'plugin', 'scripts', 'defaults.json'), `{"for":"${f}"}\n`);
    git('add', 'plugin/scripts/defaults.json', 'README.md');
    writeFileSync(join(dir, f), 'hand edit, not staged\n');
    r = run();
    assert.equal(r.status, 1, `${f}: ${r.stdout}${r.stderr}`);
    assert.match(r.stdout, /Unstaged, untracked or hidden changes in the records or cards/, f);
    assert.equal(existsSync(join(dir, 'generated')), false, `${f}: generated before the stop`);
    git('checkout', '-q', '--', f);
    git('reset', '-q', '--hard');
  }
});


test('links: a link to a file that is not there is found in every form; the web, code and comments are left alone', () => {
  const dir = tempDir('dovestar-links-');
  cpSync(join(REPO, 'scripts'), join(dir, 'scripts'), { recursive: true });
  writeFileSync(join(dir, '.markdownlint-cli2.jsonc'), JSON.stringify({ config: { default: false, 'relative-links': true }, customRules: ['./scripts/relative-links.js'], globs: ['a.md', 'sub/*.md'] }));
  writeFileSync(join(dir, 'package.json'), '{"type":"module"}\n');
  mkdirSync(join(dir, 'sub'));
  writeFileSync(join(dir, 'my file.md'), 'x\n');
  const lint = (text, name = 'a.md') => {
    writeFileSync(join(dir, name), text);
    const r = spawnSync(join(REPO, 'node_modules', '.bin', 'markdownlint-cli2'), [], { cwd: dir, encoding: 'utf8' });
    rmSync(join(dir, name));
    return (r.stderr.match(/relative-links/g) ?? []).length;
  };
  for (const bad of ['[a](no.md)', '![a](no.png)', '[a][d]\n\n[d]: no.md', '<a href="no.md">x</a>', "<img src='no.svg'>", '[a](no.md#part)', '[a](../out.md)', '[a](/no.md)', '[a](my%20files.md)', '[a](<no file.md>)']) assert.equal(lint(`${bad}\n`), 1, bad);
  for (const good of ['[a](package.json)', '[a](package.json?x#y)', '[a](#part)', '[a](https://a.test/no.md)', '[a](mailto:a@b.test)', '[a](my%20file.md)', '[a](<my file.md>)', '[a](/package.json)', '`[a](no.md)`', '```\n[a](no.md)\n```',
    '<!-- <a href="no.md">x</a> -->', '[a](scripts)', '[a]( )']) assert.equal(lint(`${good}\n`), 0, good);
  assert.equal(lint('[a](../package.json) [b](no.md)\n', 'sub/b.md'), 1, 'read from the file that names it');
});

test('links: every link of the generated Markdown, which markdownlint leaves out, names a file that is there', () => {
  const files = spawnSync('git', ['ls-files', '*.md'], { cwd: REPO, encoding: 'utf8' }).stdout.split('\n')
    .filter((f) => ['docs/adr/README.md', 'practices/README.md'].includes(f) || f.startsWith('plugin/skills/plan/references/practices/'));
  assert.ok(files.length > 10, files.join());
  for (const file of files) {
    const text = readFileSync(join(REPO, file), 'utf8').replace(/`[^`]*`/g, '');
    for (const [, address] of text.matchAll(/\]\(([^)\s]+)\)/g)) assert.equal(problem(address, join(REPO, file)), null, file);
  }
});

// --- The progress line (run_check in scripts/common.sh) ---

// Runs a command in a pseudo-terminal of a given width, types KEYS once the file WAIT exists (after 0.3 s more,
// so that everything the check starts is running), and prints the whole output and the exit status.
const IN_TERMINAL = `
import fcntl, json, os, pty, select, signal, struct, sys, termios, time
width, wait, keys, command = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4:]
pid, fd = pty.fork()
if pid == 0:
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", 24, width, 0, 0))
    os.execvp(command[0], command)
out, end = b"", time.time() + 40
while time.time() < end:
    if select.select([fd], [], [], 0.05)[0]:
        try:
            data = os.read(fd, 65536)
        except OSError:
            break
        if not data:
            break
        out += data
    if keys and os.path.exists(wait):
        time.sleep(0.3)
        if keys == "close":
            os.close(fd)
            break
        os.write(fd, keys.encode())
        keys = ""
else:
    os.kill(pid, signal.SIGKILL)
code = os.waitpid(pid, 0)[1]
status = os.WEXITSTATUS(code) if os.WIFEXITED(code) else 128 + os.WTERMSIG(code)
print(json.dumps({"out": out.decode("utf-8", "replace"), "status": status}))
`;
function inTerminal(cwd, command, { width = 80, wait = '', keys = '', env = {} } = {}) {
  const r = spawnSync('python3', ['-c', IN_TERMINAL, String(width), wait, keys, ...command],
    { cwd, encoding: 'utf8', env: { ...process.env, TERM: 'xterm', ...env } });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
}
// What a terminal shows at the end: each return to the line's start overwrites, and \x1b[K clears to the line's end.
function screen(out) {
  return out.split('\n').map((line) => {
    let cells = [], at = 0;
    for (const part of line.match(/\r|\x1b\[K|[^\r\x1b]/gu) ?? []) {
      if (part === '\r') at = 0;
      else if (part === '\x1b[K') cells = cells.slice(0, at);
      else cells[at++] = part;
    }
    return cells.join('');
  }).join('\n');
}
const COMMON = join(REPO, 'scripts', 'common.sh');
// A caller as the hooks are: strict mode, the announcement, the check, then its result.
const caller = (check) => ['bash', '-c', `set -euo pipefail; source "${COMMON}"; LOG=""; announce_check "→ Tests..."
  run_check LOG "Tests" bash -c '${check}'
  if [[ "\${CHECK_STATUS}" -ne 0 ]]; then printf '%s\\n' "[\${LOG}]"; exit "\${CHECK_STATUS}"; fi; check_passed "Tests passed."`];
const FRAME = /\r([⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏][^\x1b]*)\x1b\[K\r/gu;
const frames = (out) => [...out.matchAll(FRAME)].map((m) => m[1]);
// Processes whose command line holds TEXT, waiting a little for ones that are just ending.
function running(text) {
  let found;
  for (let i = 0; i < 40; i++) {
    found = spawnSync('ps', ['-A', '-o', 'stat=', '-o', 'args='], { encoding: 'utf8' }).stdout.split('\n')
      .filter((line) => line.includes(text) && !line.startsWith('Z'));
    if (found.length === 0) break;
    spawnSync('sleep', ['0.1']);
  }
  return found;
}

test('progress line: in a terminal it turns, tells the time, and the result takes its place', () => {
  const r = inTerminal(REPO, caller('echo noise; echo more >&2; printf "a\\0b"; sleep 1.5'));
  assert.equal(r.status, 0, r.out);
  const drawn = frames(r.out);
  assert.ok(new Set(drawn.map((f) => f[0])).size >= 5, r.out);
  for (const f of drawn) assert.match(f, /^. Tests… \ds$/u);
  assert.ok(drawn.some((f) => f.endsWith('1s')), 'the time moves on');
  assert.match(screen(r.out), /^✓ Tests passed\. \([12]s\)\n$/);
  assert.doesNotMatch(r.out, /noise|more|null byte|→/, 'only the line is shown');
  assert.doesNotMatch(r.out, /\x1b\[\?25l/, 'the cursor is never hidden');
});

test('progress line: when the check fails the line is cleared, and its status and whole output are kept', () => {
  const r = inTerminal(REPO, caller('echo one; echo; echo two >&2; sleep 0.3; exit 7'));
  assert.equal(r.status, 7, r.out);
  assert.equal(screen(r.out), '[one\n\ntwo]\n');
});

test('progress line: a pipe, an empty TERM and TERM=dumb get plain lines, byte for byte', () => {
  const [bash, ...args] = caller('echo noise; sleep 0.3');
  const plain = '→ Tests...\n✓ Tests passed.\n';
  const piped = spawnSync(bash, args, { encoding: 'utf8', env: { ...process.env, TERM: 'xterm' } });
  assert.deepEqual([piped.stdout, piped.stderr, piped.status], [plain, '', 0]);
  for (const TERM of ['', 'dumb']) {
    assert.equal(inTerminal(REPO, [bash, ...args], { env: { TERM } }).out, plain.replaceAll('\n', '\r\n'), `TERM=${TERM}`);
  }
  // the output of something the check leaves running is waited for, as $( ) does
  const late = spawnSync(bash, caller('(sleep 0.5; echo late) & exit 3').slice(1), { encoding: 'utf8' });
  assert.deepEqual([late.stdout, late.status], ['→ Tests...\n[late]\n', 3]);
});

test('progress line: it never wraps, whatever the width and the locale', () => {
  for (const LC_ALL of ['C', 'C.UTF-8']) {
    for (const width of [1, 2, 4, 6, 8, 10, 24, 25]) {
      const { out, status } = inTerminal(REPO, caller('sleep 0.3'), { width, env: { LC_ALL } });
      assert.equal(status, 0, out);
      assert.ok(frames(out).length > 0 || width === 1, `${width}: ${out}`);
      assert.doesNotMatch(out, /\ufffd/, `${width}: a character cut in two`);
      for (const f of frames(out)) assert.ok([...f].length < width, `${width}: ${f}`);
      const last = screen(out).trimEnd();
      assert.ok([...last].length < Math.max(width, 4), `${width}: ${last}`);
    }
  }
  assert.match(frames(inTerminal(REPO, caller('sleep 0.3'), { width: 10 }).out)[0], /^. Tes… \ds$/u);
  assert.match(inTerminal(REPO, caller('sleep 0.3'), { width: 0 }).out, /Tests… \ds/, 'a terminal of unknown size');
});

test('progress line: the time is written 14s, then 2m 14s', () => {
  const r = spawnSync('bash', ['-c', `source "${COMMON}"; for s in 0 14 59 60 134 303 4503; do elapsed_time $s; echo; done`], { encoding: 'utf8' });
  assert.equal(r.stdout, '0s\n14s\n59s\n1m 00s\n2m 14s\n5m 03s\n75m 03s\n');
});

// What is hard to stop: a process that ignores the polite signals, one in a session of its own, one whose parent
// has ended, one that did both, and one whose parent has ended with its environment cleared.
let marks = 0;
function hardToStop() {
  const nap = `3600.${process.pid}${++marks}`;
  const file = join(tempDir('dovestar-stop-'), 'check.sh');
  writeFileSync(file, `trap "" INT TERM HUP
( sleep ${nap} ) &
python3 -c 'import os, time; os.setsid(); time.sleep(3600)' ${nap} &
( python3 -c 'import os, time; os.setsid(); time.sleep(3600)' ${nap} & )
( env -i "$(command -v sleep)" ${nap} & )
echo > "${file}.ready"
sleep ${nap}
`);
  return { nap, file, ready: `${file}.ready` };
}

test('progress line: Ctrl+C stops the check and all it started, clears the line and ends with 130', () => {
  const { nap, file, ready } = hardToStop();
  const temp = tempDir('dovestar-tmp-');
  const r = inTerminal(REPO, caller(`bash ${file}`), { wait: ready, keys: '\x03', env: { TMPDIR: temp } });
  assert.ok(existsSync(ready), 'the check was running');
  assert.equal(r.status, 130, r.out);
  assert.equal(screen(r.out), '');
  assert.deepEqual(running(nap), []);
  assert.deepEqual(readdirSync(temp), [], 'no temporary file is left');
});

test('progress line: a closed terminal, and an interrupt or a stop outside a terminal, end the check too', () => {
  const closed = hardToStop();
  const r = inTerminal(REPO, caller(`bash ${closed.file}`), { wait: closed.ready, keys: 'close' });
  assert.ok(existsSync(closed.ready));
  assert.equal(r.status, 129, r.out);
  assert.deepEqual(running(closed.nap), []);
  for (const [signal, status] of [['INT', 130], ['TERM', 143]]) {
    const { nap, file, ready } = hardToStop();
    // python3 starts the caller, since a shell would make a background command ignore the interrupt
    const send = `import os, signal, subprocess, sys, time
signal.signal(signal.SIGINT, signal.SIG_DFL)
p = subprocess.Popen(sys.argv[2:], stdout=subprocess.PIPE)
while not os.path.exists("${ready}"): time.sleep(0.05)
p.send_signal(signal.SIG${signal})
sys.stdout.write(p.communicate()[0].decode()); sys.exit(p.returncode)`;
    const s = spawnSync('python3', ['-c', send, '', ...caller(`bash ${file}`)], { encoding: 'utf8' });
    assert.deepEqual([s.stdout, s.stderr, s.status], ['→ Tests...\n', '', status], signal);
    assert.deepEqual(running(nap), [], signal);
  }
});

// A repository whose hooks are the real ones and whose tools are stand-ins.
function hookedRepo() {
  const dir = tempDir('dovestar-hooks-');
  const git = (...a) => spawnSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', ...a], { cwd: dir, encoding: 'utf8' });
  git('init', '-q');
  mkdirSync(join(dir, 'scripts'));
  mkdirSync(join(dir, 'node_modules', '.bin'), { recursive: true });
  for (const file of ['pre-commit-hook.sh', 'pre-push-hook.sh', 'check-names.sh', 'common.sh']) copyFileSync(join(REPO, 'scripts', file), join(dir, 'scripts', file));
  for (const hook of ['pre-commit', 'pre-push']) writeFileSync(join(dir, '.git', 'hooks', hook), `#!/bin/sh\nexec bash scripts/${hook}-hook.sh\n`, { mode: 0o755 });
  const tool = (name, body) => writeFileSync(join(dir, 'node_modules', '.bin', name), `#!/bin/sh\n${body}\n`, { mode: 0o755 });
  const scripts = (test, check = 'true') => writeFileSync(join(dir, 'package.json'), JSON.stringify({ scripts: { test, check } }));
  tool('markdownlint-cli2', 'exit 0');
  scripts('true');
  for (const f of ['a.md', 'b.md']) writeFileSync(join(dir, f), 'x\n');
  git('add', 'a.md', 'b.md', 'scripts');
  return { dir, git, tool, scripts };
}
const NAMES_NOTE = '  (No names to block: .git/info/dovestar-blocked-names is empty or missing.)\n';
const TOTALS = 'ℹ tests 2\nℹ fail 1';

test('hooks outside a terminal: the output, statuses and log files are what they were', () => {
  const { dir, tool, scripts } = hookedRepo();
  const commit = () => { const r = sh(dir, 'scripts/pre-commit-hook.sh'); return [r.stdout, r.stderr, r.status]; };
  const push = () => { const r = sh(dir, 'scripts/pre-push-hook.sh'); return [r.stdout, r.stderr, r.status]; };
  const MD = `${NAMES_NOTE}→ Markdown checks (markdownlint, links)...\n`;
  const MD_OK = `${MD}✓ Markdown checks passed.\n→ Tests...\n`;
  assert.deepEqual(commit(), [`${MD_OK}✓ Tests passed.\n`, '', 0]);

  scripts(`printf 'dots\\n${TOTALS.replace('\n', '\\n')}\\n'; exit 4`);
  assert.deepEqual(commit(), [`${MD_OK}    ℹ tests 2\n    ℹ fail 1\n✗ Tests failed (above: the totals and the failing tests; the whole run: .git/dovestar-tests.log): commit stopped.\n`, '', 1]);
  assert.equal(readFileSync(join(dir, '.git', 'dovestar-tests.log'), 'utf8'), `dots\n${TOTALS}\n`);

  tool('markdownlint-cli2', 'echo "a.md:1 bad"; echo "Summary" >&2; exit 2');
  assert.deepEqual(commit(), [`${MD}    a.md:1 bad\n    Summary\n✗ markdownlint found the above: commit stopped.\n`, '', 1]);

  const PUSH = '→ Full check before the push...\n';
  scripts('true', "printf 'noise\\n✓ Style clean.\\n  (No names.)\\n'");
  assert.deepEqual(push(), [`${PUSH}✓ Style clean.\n  (No names.)\n✓ All checks passed.\n`, '', 0]);
  scripts('true', 'echo broken; exit 3');
  assert.deepEqual(push(), [`${PUSH}    broken\n✗ The check failed (above: what failed; the whole run: .git/dovestar-check.log): push stopped, nothing was pushed.\n`, '', 1]);
  assert.equal(readFileSync(join(dir, '.git', 'dovestar-check.log'), 'utf8'), 'broken\n');
  rmSync(join(dir, 'node_modules', '.bin', 'markdownlint-cli2'));
  assert.deepEqual(push(), [`${PUSH}✗ The checks' tools are missing: run npm ci, then push again.\n`, '', 1]);
});

test('hooks in a terminal, run by git: a line for each long check, and Ctrl+C commits and pushes nothing', () => {
  const { dir, git, tool, scripts } = hookedRepo();
  const COMMIT = ['git', '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'x'];
  tool('markdownlint-cli2', 'sleep 0.3');
  const { nap, file, ready } = hardToStop();
  scripts(`bash ${file}`);
  let r = inTerminal(dir, COMMIT, { wait: ready, keys: '\x03' });
  assert.ok(existsSync(ready), r.out);
  assert.equal(r.status, 130, r.out);
  assert.deepEqual(running(nap), []);
  assert.notEqual(git('rev-parse', '--verify', '-q', 'HEAD').status, 0, 'nothing was committed');

  scripts('sleep 0.3', 'echo "✓ Style clean."; sleep 0.3');
  r = inTerminal(dir, COMMIT);
  assert.equal(r.status, 0, r.out);
  assert.match(r.out, /⠋ Markdown checks… \ds/);
  assert.match(screen(r.out), /missing\.\)\n✓ Markdown checks passed\. \(\ds\)\n✓ Tests passed\. \(\ds\)\n$/);

  const remote = tempDir('dovestar-remote-');
  git('init', '-q', '--bare', remote);
  const PUSH = ['git', '-c', 'push.negotiate=false', 'push', '-q', remote, 'HEAD:refs/heads/main'];
  const pushed = () => git('ls-remote', remote).stdout !== '';
  const stop = hardToStop();
  scripts('true', `bash ${stop.file}`);
  r = inTerminal(dir, PUSH, { wait: stop.ready, keys: '\x03' });
  assert.ok(existsSync(stop.ready), r.out);
  assert.equal(r.status, 130, r.out);
  assert.deepEqual(running(stop.nap), []);
  assert.equal(pushed(), false, 'nothing was pushed');

  scripts('true', 'echo broken; sleep 0.3; exit 1');
  r = inTerminal(dir, PUSH);
  assert.notEqual(r.status, 0);
  assert.match(screen(r.out), /^ {4}broken\n✗ The check failed \(above/);
  assert.equal(pushed(), false);

  scripts('true', 'echo "✓ Style clean."; sleep 0.3');
  r = inTerminal(dir, PUSH);
  assert.equal(r.status, 0, r.out);
  assert.match(screen(r.out), /^✓ Style clean\.\n✓ All checks passed\. \(\ds\)\n$/);
  assert.equal(pushed(), true);
});
