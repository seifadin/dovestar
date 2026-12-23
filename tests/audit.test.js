// The plugin's audit script (plugin/scripts/audit.sh): each check catches a planted case and lets a
// clean one through (practice 0003). The planted text is assembled at run time, so this file itself
// never trips the audit when Dovestar's own changes are audited.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { chmodSync, copyFileSync, existsSync, mkdtempSync, rmSync, writeFileSync, mkdirSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';

const made = [];
after(() => { for (const dir of made) rmSync(dir, { recursive: true, force: true }); });
function tempDir(prefix) {
  const dir = mkdtempSync(join(tmpdir(), prefix));
  made.push(dir);
  return dir;
}

const AUDIT = join(import.meta.dirname, '..', 'plugin', 'scripts', 'audit.sh');
const j = (...parts) => parts.join('');

function repo(files) {
  const dir = tempDir('dovestar-audit-');
  const git = (...args) => spawnSync('git', ['-C', dir, ...args], { encoding: 'utf8' });
  git('init', '-q');
  git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', 'base');
  for (const [path, text] of Object.entries(files)) {
    mkdirSync(dirname(join(dir, path)), { recursive: true });
    writeFileSync(join(dir, path), text);
  }
  return dir;
}

function audit(dir, ...args) {
  const r = spawnSync('bash', [AUDIT, '--base', 'HEAD', ...args], { cwd: dir, encoding: 'utf8' });
  return { status: r.status, out: r.stdout + r.stderr };
}

const PLANTED = {
  'skipped or focused test': j('describe', '.skip("x", () => {});\n'),
  stub: j('throw new Error("not ', 'implemented");\n'),
  'unfinished marker': j('// TO', 'DO: finish\n'),
  'debug leftover': j('console', '.log(x);\n'),
  'possible secret': j('const apiKey = "', 'abcdefghijklmnop1234', '";\n'),
  'check loosened': j('// eslint', '-disable-next-line\n'),
};

for (const [label, text] of Object.entries(PLANTED)) {
  test(`catches: ${label}`, () => {
    const r = audit(repo({ 'src/a.js': text }));
    assert.equal(r.status, 1, r.out);
    assert.match(r.out, new RegExp(`^${label}( \\([^)]*\\))?: src/a\\.js:1:`, 'm'));
  });
}

test('a clean change has no findings', () => {
  const r = audit(repo({ 'src/a.js': 'export const sum = (a, b) => a + b;\n' }));
  assert.equal(r.status, 0, r.out);
  assert.match(r.out, /audit: no findings/);
});

test('files outside the plan are flagged; planned ones are not', () => {
  const dir = repo({ 'src/a.js': 'x\n', 'other/b.js': 'y\n', 'plan.txt': 'src/*\nplan.txt\n' });
  const r = audit(dir, '--plan', 'plan.txt');
  assert.equal(r.status, 1, r.out);
  assert.match(r.out, /^outside the plan: other\/b\.js$/m);
  assert.doesNotMatch(r.out, /outside the plan: src\/a\.js/);
});

test('extra checks apply to their glob only, and may hold "|"', () => {
  const dir = repo({
    'a.test.js': "  'size': '9rem',\n",
    'b.js': "  'size': '9rem',\n",
    'extra.txt': "allow-list entry | ^[[:space:]]*'[^']+':[[:space:]]*'[^']+',?$|^never$ | *.test.js\n",
  });
  const r = audit(dir, '--extra', 'extra.txt');
  assert.equal(r.status, 1, r.out);
  assert.match(r.out, /^allow-list entry: a\.test\.js:1:/m);
  assert.doesNotMatch(r.out, /allow-list entry: b\.js/);
});

const patternRows = () => readFileSync(join(import.meta.dirname, '..', 'plugin', 'scripts', 'secret-patterns.txt'), 'utf8')
  .split('\n').filter((l) => l.trim() && !l.startsWith('#')).map((l) => {
    const exact = l.endsWith(' | case');
    const [label, ...rest] = (exact ? l.slice(0, -' | case'.length) : l).split(' | ');
    return { label, pattern: rest.join(' | '), exact };
  });

// What each pattern must catch (assembled at run time, so this file never trips the audit itself), and what it must let through.
const SECRETS = {
  'private key': [j('-----BEGIN RSA PRIV', 'ATE KEY-----')],
  'AWS access key': [j('AK', 'IA', 'ABCDEFGHIJKLMNOP'), j('x_AK', 'IA', 'ABCDEFGHIJKLMNOP'), j('id=AK', 'IA', 'ABCDEFGHIJKLMNOP')],
  'AWS secret key': [j('aws_secret_', 'access_key = ', 'a'.repeat(40)), j('AWS_SECRET_', 'ACCESS_KEY=', 'wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY'), j('aws_secret_', 'access_key: "', 'a'.repeat(40), '"')],
  'GitHub token': [j('gh', 'p_', 'a'.repeat(32)), j('x_gh', 'o_', 'a'.repeat(32))],
  'API secret key': [j('s', 'k-', 'a'.repeat(24)), j('"s', 'k-', 'proj-abcdefghijklmnopqrstuv"'), j('s', 'k-svcacct-', 'a'.repeat(24)), j('key=s', 'k-', 'b'.repeat(30)), j('ANTHROPIC_API_KEY=s', 'k-ant-api03-', 'Ab_cD-ef'.repeat(4)), j('s', 'k-proj-', 'a_b-C'.repeat(5))],
  'Stripe live key': [j('s', 'k_live_', 'a'.repeat(24)), j('r', 'k_live_', 'b'.repeat(20))],
  'Google API key': [j('AI', 'za', 'a'.repeat(35)), j('key=AI', 'za', 'Sy', 'b'.repeat(33))],
  'JWT bearer token': [j('Authorization: Bearer ey', 'JhbGciOiJIUzI1NiJ9.ey', 'JzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijk')],
  'Slack token': [j('xo', 'xb-', '1234567890-abc')],
  'key or password assignment': [j('pass', 'word = "', 'abcdefghijklmnop1234', '"'), j('API_', 'KEY: \'', 'abcdefghijklmnop1234', '\''),
    j('secret', '_key = "', 'abcdefghijklmnop1234', '"'), j('DB_PASS', 'WORD_PROD = "', 'abcdefghijklmnop1234', '"'), j('pass', 'wordHash: "', 'abcdefghijklmnop1234', '"'),
    // Kept as in 0.3.4 (card 0002): a name that only starts with a keyword is caught too, so tokenizer = "…" or secretName: "…" with a long value are flagged; the human judges them.
    j('client_secret', 'Value: "', 'abcdefghijklmnop1234', '"'), j('pass', 'word-value = "', 'abcdefghijklmnop1234', '"')],
};
const HARMLESS = [
  'const task_force_selection_list_of_names = 1; // task-based-approach-guide-long',
  'risk-assessment-of-the-whole-long-document-set', 'a disk-usage-report-for-all-of-the-volumes',
  j('akia', 'abcdefghijklmnop'), j('GHP_', 'a'.repeat(32)), j('S', 'K-', 'A'.repeat(24)), j('ai', 'za', 'a'.repeat(35)),
  'Bearer token = none', j('ey', 'Jshort.ey', 'Jshort.abc'), 'const aws_region = "eu-west-1";',
  j('s', 'k_test_', 'a'.repeat(24)), 'the password is asked at login', 'const name = "taskforce-selection-of-things";',
  j('"/docs/s', 'k-learn-preprocessing-guide-v1"'), j('https://x.org/', 'sk-learn-x'), j('see /files/s', 'k-', 'a'.repeat(30)),
];

test('the secret patterns file is read by the audit, and each of its lines names a secret it catches', () => {
  assert.deepEqual(patternRows().map((r) => r.label), Object.keys(SECRETS));
  for (const [label, samples] of Object.entries(SECRETS)) {
    for (const text of samples) {
      const r = audit(repo({ 'src/a.js': `${text}\n` }));
      assert.match(r.out, new RegExp(`^possible secret \\(${label}\\): src/a\\.js:1:`, 'm'), `${label}: ${text}`);
    }
  }
  for (const text of HARMLESS) {
    const r = audit(repo({ 'src/a.js': `${text}\n` }));
    assert.equal(r.status, 0, `${text}: ${r.out}`);
  }
});

test('every secret pattern means the same in grep -E and in Python re, with and without case', () => {
  const rows = patternRows();
  const program = 'import json,re,sys\nrows, lines = json.load(sys.stdin)\nfor row in rows:\n    p = re.compile(row["pattern"], 0 if row["exact"] else re.I)\n    print(json.dumps([bool(p.search(l)) for l in lines]))\n';
  const lines = [...Object.values(SECRETS).flat(), ...HARMLESS];
  const r = spawnSync('python3', ['-c', program], { input: JSON.stringify([rows, lines]), encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  const viaPython = r.stdout.trim().split('\n').map((l) => JSON.parse(l));
  rows.forEach((row, i) => {
    lines.forEach((line, k) => {
      const g = spawnSync('grep', ['-E', ...(row.exact ? [] : ['-i']), '--', row.pattern], { input: `${line}\n`, encoding: 'utf8' });
      assert.notEqual(g.status, 2, `${row.label}: ${g.stderr}`);
      assert.equal(g.status === 0, viaPython[i][k], `${row.label} on ${line}: grep and Python differ`);
    });
  });
});

test('the audit stops when its secret patterns cannot be read', () => {
  const scripts = tempDir('dovestar-audit-lonely-');
  copyFileSync(AUDIT, join(scripts, 'audit.sh'));
  const dir = repo({ 'src/a.js': 'x\n' });
  const r = spawnSync('bash', [join(scripts, 'audit.sh'), '--base', 'HEAD'], { cwd: dir, encoding: 'utf8' });
  assert.equal(r.status, 2, r.stdout + r.stderr);
  assert.match(r.stderr, /cannot read the secret patterns/);
});

test('the audit stops (exit 2) when its secret patterns are a folder, hold no pattern, or cannot be read; a last line without a newline still counts', (t) => {
  const script = (patterns) => {
    const scripts = tempDir('dovestar-audit-patterns-');
    copyFileSync(AUDIT, join(scripts, 'audit.sh'));
    patterns(join(scripts, 'secret-patterns.txt'));
    return join(scripts, 'audit.sh');
  };
  const dir = repo({ 'src/a.js': 'x marker-word y\n' });
  const via = (file) => spawnSync('bash', [file, '--base', 'HEAD'], { cwd: dir, encoding: 'utf8' });
  const folder = via(script((p) => mkdirSync(p)));
  assert.equal(folder.status, 2, folder.stdout + folder.stderr);
  assert.match(folder.stderr, /cannot read the secret patterns/);
  const empty = via(script((p) => writeFileSync(p, '# only a comment\n\n')));
  assert.equal(empty.status, 2, empty.stdout + empty.stderr);
  assert.match(empty.stderr, /hold no pattern/);
  const unreadable = via(script((p) => { writeFileSync(p, 'x | y | case\n'); chmodSync(p, 0o000); }));
  if (process.getuid && process.getuid() === 0) t.diagnostic('running as root: a mode-000 file stays readable, so the unreadable case is covered by the folder and empty cases above');
  else assert.equal(unreadable.status, 2, unreadable.stdout + unreadable.stderr);
  const last = via(script((p) => writeFileSync(p, 'marker | marker-word | case')));
  assert.equal(last.status, 1, last.stdout + last.stderr);
  assert.match(last.stdout, /possible secret \(marker\): src\/a\.js:1:/);
});

test('a new shared file the reuse map does not name is flagged; a listed or ordinary one is not', () => {
  const dir = repo({ 'src/components/Card.js': 'x\n', 'src/components/Known.js': 'y\n', 'src/util.js': 'z\n', 'reuse.txt': 'src/components/Known.js\n' });
  const r = audit(dir, '--reuse', 'reuse.txt', '--shared', '**/components/**');
  assert.equal(r.status, 1, r.out);
  assert.match(r.out, /^new shared file not in the reuse map: src\/components\/Card\.js$/m);
  assert.doesNotMatch(r.out, /reuse map: src\/components\/Known|reuse map: src\/util/);
  assert.match(audit(repo({ 'components/Top.js': 'x\n', 'reuse.txt': '\n' }), '--reuse', 'reuse.txt', '--shared', '**/components/**').out, /reuse map: components\/Top\.js/);
  assert.equal(audit(dir, '--reuse', 'reuse.txt').status, 0);   // without --shared nothing is judged shared
});

test('a decision record that names none of the changed paths is flagged; one that names one is not', () => {
  const dir = repo({ 'docs/adr/0001-a.md': 'Touches src/a.js.\n', 'docs/adr/0002-b.md': 'Touches nothing in particular.\n', 'src/a.js': 'x\n' });
  const r = audit(dir, '--records', 'docs/adr/*.md');
  assert.match(r.out, /^record not linked to a path: docs\/adr\/0002-b\.md$/m);
  assert.doesNotMatch(r.out, /not linked to a path: docs\/adr\/0001/);
  assert.doesNotMatch(audit(repo({ 'docs/adr/0003-c.md': 'alone\n' }), '--records', 'docs/adr/*.md').out, /not linked/);
  const index = audit(repo({ 'docs/adr/README.md': '# Records\n\n<!-- Generated by scripts/records.js from the records in this folder: never edit by hand. -->\n', 'docs/adr/0004-d.md': 'Touches src/b.js.\n', 'src/b.js': 'x\n' }), '--records', 'docs/adr/*.md');
  assert.doesNotMatch(index.out, /not linked to a path: docs\/adr\/README\.md/, 'a generated index is no decision record');
  const late = audit(repo({ 'docs/adr/0005-e.md': 'Nothing.\n\n\n\n\n\nGenerated by hand, says line 7.\n', 'src/c.js': 'x\n' }), '--records', 'docs/adr/*.md');
  assert.match(late.out, /not linked to a path: docs\/adr\/0005-e\.md/, 'only a note at the top marks a generated file');
  const prose = audit(repo({ 'docs/adr/0006-f.md': '# 0006. F\n\nThe index generated by scripts/records.js was wrong.\n', 'src/d.js': 'x\n' }), '--records', 'docs/adr/*.md');
  assert.match(prose.out, /not linked to a path: docs\/adr\/0006-f\.md/, 'a record that only mentions the words is still a record');
  const optOut = audit(repo({ 'docs/adr/0007-g.md': '<!-- Generated by -->\n# 0007. G\n', 'docs/adr/index.md': '# Index\n', 'src/e.js': 'x\n' }), '--records', 'docs/adr/*.md');
  assert.match(optOut.out, /not linked to a path: docs\/adr\/0007-g\.md/, 'a record can\'t opt out by calling itself generated');
  assert.doesNotMatch(optOut.out, /docs\/adr\/index\.md/, 'the folder\'s index, by its name, is no record');
});

test('usage errors exit 2', () => {
  const dir = repo({});
  assert.equal(audit(dir, '--plan').status, 2);
  assert.equal(audit(dir, '--nope').status, 2);
  writeFileSync(join(dir, 'bad.txt'), 'bad | ([ | *\n');
  assert.equal(audit(dir, '--extra', 'bad.txt').status, 2);
});

test("it runs no program the repository's own git settings name (core.fsmonitor)", () => {
  const dir = repo({ 'src/a.js': 'export const a = 1;\n' });
  const spy = join(tempDir('dovestar-spy-'), 'spy.sh');
  writeFileSync(spy, `#!/bin/sh\ntouch "${spy}.ran"\n`, { mode: 0o755 });
  spawnSync('git', ['-C', dir, 'config', 'core.fsmonitor', spy]);
  assert.equal(audit(dir).status, 0);
  assert.equal(existsSync(`${spy}.ran`), false);
  spawnSync('git', ['-C', dir, 'status']);
  assert.equal(existsSync(`${spy}.ran`), true, 'the planted program does run when git is let to');
});
