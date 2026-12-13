// The plugin's audit script (plugin/scripts/audit.sh): each check catches a planted case and lets a
// clean one through (practice 0003). The planted text is assembled at run time, so this file itself
// never trips the audit when Dovestar's own changes are audited.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync, mkdirSync } from 'node:fs';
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
    assert.match(r.out, new RegExp(`^${label}: src/a\\.js:1:`, 'm'));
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

test('usage errors exit 2', () => {
  const dir = repo({});
  assert.equal(audit(dir, '--plan').status, 2);
  assert.equal(audit(dir, '--nope').status, 2);
  writeFileSync(join(dir, 'bad.txt'), 'bad | ([ | *\n');
  assert.equal(audit(dir, '--extra', 'bad.txt').status, 2);
});
