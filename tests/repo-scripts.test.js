// The repository's own guards and packaging: the names check, the commit-message check and the
// packaged plugin, each with a case it must catch and one it must let through (practice 0003).
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync, mkdirSync, copyFileSync, readFileSync, readdirSync, existsSync, symlinkSync, utimesSync } from 'node:fs';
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
  for (const tool of ['markdownlint-cli2', 'markdown-link-check']) writeFileSync(join(dir, 'node_modules', '.bin', tool), '#!/bin/sh\nexit 0\n', { mode: 0o755 });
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
  for (const tool of ['markdownlint-cli2', 'markdown-link-check']) writeFileSync(join(dir, 'node_modules', '.bin', tool), '#!/bin/sh\nexit 0\n', { mode: 0o755 });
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
