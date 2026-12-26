// The shared shell reading (plugin/scripts/shell_commands.py) and what both checks build on it: the
// release guard (stage shell) and the done gate (stage delivery) must read every command shape alike;
// script files, the work budget, NUL bytes, the safety nets and guard.sh's fallbacks without python3.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync, mkdirSync, existsSync, readFileSync, cpSync, symlinkSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { HOOK_TIMEOUT_MS, diskProfile, guardsJson } from './guard-helpers.js';

const SCRIPTS = join(import.meta.dirname, '..', 'plugin', 'scripts');
const PUSH = ['git', 'push'].join(' ');
const HANDOVER = 'gh pr create --fill';

const made = [];
after(() => { for (const dir of made) rmSync(dir, { recursive: true, force: true }); });
function tempDir(prefix) {
  const dir = mkdtempSync(join(tmpdir(), prefix));
  made.push(dir);
  return dir;
}

// One data folder for every run in this file: no hook's safety net may fire on any of them.
const DATA = tempDir('dovestar-shell-data-');
mkdirSync(join(DATA, 'open-points'));
writeFileSync(join(DATA, 'open-points', 's1.md'), '- [ ] one open point\n');
const GUARDS = join(DATA, 'guards-fixture.json');
writeFileSync(GUARDS, JSON.stringify(guardsJson()));
const PROJECT = tempDir('dovestar-shell-project-');   // a profile whose Guard modes set the guards to block
diskProfile(PROJECT);

function hook(stage, command, { cwd = '/nowhere', env = {}, scripts = SCRIPTS, raw, timeout = HOOK_TIMEOUT_MS } = {}) {
  const input = raw ?? JSON.stringify({ session_id: 's1', tool_name: 'Bash', tool_input: { command }, cwd });
  const r = spawnSync('bash', [join(scripts, 'guard.sh'), stage], {
    input, encoding: 'utf8', timeout, env: { ...process.env, DOVESTAR_ALLOW_PUSH: '', DOVESTAR_NOW: '', CLAUDE_PLUGIN_DATA: DATA, CLAUDE_PROJECT_DIR: PROJECT, DOVESTAR_GUARDS_FILE: GUARDS, ...env },
  });
  if (r.error) throw r.error;   // past the timeout (ETIMEDOUT): the test fails
  return { status: r.status, stderr: r.stdout + r.stderr };   // a note may arrive as context on stdout
}
const guard = (command, options) => hook('shell', command, options);
const gate = (command, options) => hook('delivery', command, options);

// [shape with X for the command, whether X runs, whether the guard stops it all the same (decision 0056)]
const PARITY = [
  ['X', true], ['echo "$(X)"', true], ['echo `X`', true], ['diff <(X) a', true], ['echo "$(echo $(X))"', true],
  ["bash -c 'X'", true], ["bash -lc 'X'", true], ["bash -O extglob -c 'X'", true], ["eval 'X'", true],
  ["echo 'X' | bash", true], ["printf 'X\\n' | sh", true], ["bash <<< 'X'", true], ["bash <<'EOF'\nX\nEOF", true],
  ["cat <<EOF | bash\nX\nEOF", true], ['cat <<EOF\n$(X)\nEOF', true], ["env -S 'X'", true], ['time -p X', true],
  ['sudo -u me X', true], ['timeout 5 X', true], ['nice -n 5 X', true], ['echo x | xargs -I{} X', true],
  ['setsid X', true], ['npx X', true], ['find . -name x -exec X {} +', true], ['function f { X; }', true],
  ['f() { X; }', true], ['if true; then X; fi', true], ['{ X; }', true], ['! X', true], ['A=`echo x y` X', true],
  ['`true` X', true], ['echo hi # don\'t\nX', true], ['X 2>&1 | tail -3', true], ['>/dev/null X', true],
  ['echo a\u0000; X', true], ['cd x &&\\\nX', true], ['echo $((a<<b))\nX', true],
  ["bash -c \"bash -c 'X'\"", true], ['bash -c X', false],
  ['echo $((X) )', true], ['x=$((X) ; true)', true], ["echo 'x$' \\' ; X ; echo \\' 'y'", true],
  ['cat <<<EOF\nX\nEOF', true], ["cat <<'E'\nfoo\\\nE\nX\nE", true], ["cat <<'E' | sudo -u me bash\nX\nE", true],
  ["npx -c 'X'", true], ['coproc X', true], ["bash /dev/stdin <<< 'X'", true], ["source /dev/stdin <<< 'X'", true],
  ["eval 'X'; ls", true], ["env --split-string='X'", true],
  ['cat <<EOF | \\\nbash\nX\nEOF', true], ['cat <<E\\\nOF\nEOF\nX\nE', true], ['cat <<EOF\nx\nEO\\\nF\nX\nEOF', true],
  ["cat <<EOF | $'bash'\nX\nEOF", true], ['source /dev/stdin <<EOF\nX\nEOF', true], ["bash -s x <<< 'X'", true],
  ["cat <<< 'X' | bash", true], ['echo a | xargs -i X', true], ['watch -d X', true], ['sudo -iu root X', true],
  ['coproc NAME { X; }', true], ["echo ';' X", false], ['echo \\; X', false, true], ["printf '%s|%s' X", false],
  ["echo 'X'", false], ['echo "X"', false], ["grep -n 'X' notes.md", false], ['# X\nls', false], ['ls # a;X', false],
  ["cat > notes.md <<'EOF'\nX\nEOF", false], ["cat <<'EOF'\n$(X)\nEOF", false], ["python3 - <<'EOF'\nprint('X')\nEOF", false],
  ["git commit -m 'run `X` later'", false], ["echo '$(X)'", false], ["cat <<EOF\nx\n EOF\nX\nEOF", false],
  ['bash scripts/missing.sh', false], ["echo 'X' > notes.txt", false], ["echo 'X' | grep x", false],
];

test('parity: the guard and the gate read every command shape alike', () => {
  for (const [shape, runs, doubt] of PARITY) {
    const pushed = guard(shape.replaceAll('X', PUSH)).status;
    const handed = gate(shape.replaceAll('X', HANDOVER)).status;
    assert.equal(pushed, runs || doubt ? 2 : 0, `guard: ${JSON.stringify(shape)}`);
    assert.equal(handed, runs ? 2 : 0, `gate: ${JSON.stringify(shape)}`);
  }
});

test('the parser lists the simple commands, inner ones included', () => {
  const cases = [
    ['a b; c && d | e', [['a', 'b'], ['c'], ['d'], ['e']]],
    ['echo "$(x y)"', [['echo', '__dovestar_substitution__'], ['x', 'y']]],
    ["git $'pu\\x73h'", [['git', 'push']]],
    ['cur\\\nl -T a h', [['curl', '-T', 'a', 'h']]],
    ['echo $((a<<b))', [['echo', '0']]],
    ['cat <<A <<B\nx\nA\ny\nB\nls', [['cat'], ['ls']]],
    ['ls 2>/dev/null >out', [['ls']]],
  ];
  const program = 'import json,sys\nfrom shell_commands import simple_commands\n'
    + 'for line in sys.stdin:\n    print(json.dumps(simple_commands(json.loads(line))))\n';
  const r = spawnSync('python3', ['-B', '-c', program], {
    input: cases.map(([c]) => JSON.stringify(c)).join('\n'), encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS },
  });
  assert.equal(r.status, 0, r.stderr);
  const got = r.stdout.trim().split('\n').map((l) => JSON.parse(l));
  cases.forEach(([command, expected], i) => assert.deepEqual(got[i], expected, JSON.stringify(command)));
});

test('script files that exist are read; files that do not are not', () => {
  const dir = tempDir('dovestar-shell-cwd-');
  writeFileSync(join(dir, 'deploy.sh'), `#!/bin/bash\necho start\n${HANDOVER}\n`);
  writeFileSync(join(dir, 'build.sh'), `#!/usr/bin/env bash\n${PUSH}\n`);
  writeFileSync(join(dir, 'tool.py'), `#!/usr/bin/env python3\n# ${HANDOVER}\n`);
  writeFileSync(join(dir, 'safe.sh'), 'echo fine\n');
  writeFileSync(join(dir, 'big.sh'), `${'echo x\n'.repeat(150_000)}`);   // past the 1 MiB script limit
  writeFileSync(join(dir, 'configure'), `#!/bin/sh\n${'if test "x$ac_cv" != xno; then echo ok; fi\n'.repeat(18_000)}`, { mode: 0o755 });
  for (const command of ['bash deploy.sh', 'sh ./deploy.sh', './deploy.sh', 'cat deploy.sh | sh', 'sh < deploy.sh', 'source deploy.sh', '. deploy.sh']) {
    assert.equal(gate(command, { cwd: dir }).status, 2, command);
  }
  mkdirSync(join(dir, 'sub'));
  writeFileSync(join(dir, 'sub', 'x.sh'), `${HANDOVER}\n`);
  writeFileSync(join(dir, 'tool-binary'), Buffer.alloc(400 * 1024, 7));   // a large program run by its path
  writeFileSync(join(dir, 'noshebang'), `${HANDOVER}\n`, { mode: 0o755 });
  for (const command of ['sudo ./deploy.sh', 'env A=1 ./deploy.sh', 'cd sub && bash x.sh', 'cd sub; sh x.sh', 'cat < deploy.sh | bash',
    'bash -s x < deploy.sh', './noshebang', 'cd "$PWD/sub" && bash x.sh', 'gh pr create -t x -b y; bash big.sh']) {
    assert.equal(gate(command, { cwd: dir }).status, 2, command);
  }
  assert.equal(guard('./tool-binary status', { cwd: dir }).status, 0);
  assert.equal(gate('./tool-binary status', { cwd: dir }).status, 0);
  for (const command of ['bash build.sh', './build.sh', `bash ${join(dir, 'build.sh')}`]) {
    assert.equal(guard(command, { cwd: dir }).status, 2, command);
  }
  for (const command of ['./tool.py', 'bash safe.sh', 'bash absent.sh', 'cat deploy.sh', 'python3 tool.py']) {
    assert.equal(gate(command, { cwd: dir }).status, 0, command);
    assert.equal(guard(command, { cwd: dir }).status, 0, command);
  }
  // A large configure script is read. The case keeps generous limits of its own, for the guard and for the
  // call around it, so a slow or busy machine can't fail it: it checks what is read, and the test "a large script is
  // read once" checks that the reading is shared.
  const slow = { cwd: dir, timeout: 65_000, env: { DOVESTAR_GUARD_SECONDS: '60' } };
  for (const command of ['./configure --prefix=/usr && make', 'bash configure']) {
    assert.equal(guard(command, slow).status, 0, command);
    assert.equal(gate(command, slow).status, 0, command);
  }
  const big = gate('bash big.sh', { cwd: dir });   // too large to read: the gate lets it through, with a note
  assert.equal(big.status, 0);
  assert.match(big.stderr, /too large/);
  assert.equal(guard('bash big.sh', { cwd: dir }).status, 2);   // the guard blocks what it can't read
});

test('a work budget, not a depth limit: deep real nesting is read, stacked input is cut off without hanging', () => {
  let deep = PUSH;
  for (let i = 0; i < 10; i += 1) deep = `bash -c ${JSON.stringify(deep)}`;
  assert.equal(guard(deep).status, 2);
  let handed = HANDOVER;
  for (let i = 0; i < 10; i += 1) handed = `bash -c ${JSON.stringify(handed)}`;
  assert.equal(gate(handed).status, 2);
  const stacked = gate('<<A\n'.repeat(3000));
  assert.equal(stacked.status, 0);
  assert.match(stacked.stderr, /too large or too deeply nested/);
  assert.equal(guard('<<A\n'.repeat(3000)).status, 2);
});

test('long inputs are judged without hanging: within the limit read, past it not read (the guard blocks)', () => {
  for (const command of [`echo ${'x'.repeat(190_000)}; ${HANDOVER}`, '`'.repeat(100_000), '$(a)'.repeat(40_000)]) {
    gate(command);
    guard(command.replace(HANDOVER, PUSH));
  }
  assert.equal(gate(`echo ${'x'.repeat(190_000)}; ${HANDOVER}`).status, 2);
  const tooLong = gate(`echo ${'x'.repeat(210_000)}; ${HANDOVER}`);
  assert.equal(tooLong.status, 0);
  assert.match(tooLong.stderr, /too large/);
  assert.equal(guard(`echo ${'x'.repeat(210_000)}`).status, 2);
});

test('PYTHONSAFEPATH does not stop the hooks finding their modules', () => {
  const env = { PYTHONSAFEPATH: '1' };
  assert.equal(guard(PUSH, { env }).status, 2);
  assert.equal(guard('git status', { env }).status, 0);
  assert.equal(gate(HANDOVER, { env }).status, 2);
});

test('the safety nets: details go to a capped errors.log; the release guard blocks, the done gate lets through', () => {
  const broken = tempDir('dovestar-broken-');
  cpSync(SCRIPTS, broken, { recursive: true });
  writeFileSync(join(broken, 'shell_commands.py'), `${readFileSync(join(SCRIPTS, 'shell_commands.py'), 'utf8')}
def simple_commands(command, cwd=None):
    raise RuntimeError("planted failure")
`);
  const data = tempDir('dovestar-broken-data-');
  mkdirSync(join(data, 'open-points'));
  writeFileSync(join(data, 'open-points', 's1.md'), '- [ ] one open point\n');
  const env = { CLAUDE_PLUGIN_DATA: data };
  const g = guard('git status', { scripts: broken, env });
  assert.equal(g.status, 2);
  assert.match(g.stderr, /RuntimeError.*errors\.log/s);
  const d = gate('ls', { scripts: broken, env });
  assert.equal(d.status, 0);
  assert.match(d.stderr, /RuntimeError.*errors\.log/s);
  const log = readFileSync(join(data, 'errors.log'), 'utf8');
  assert.match(log, /planted failure/);
  assert.match(log, /guard shell (release_guard|ready_gate_shell)/);   // the first fail-closed check the failure reaches
  assert.match(log, /guard delivery/);
  writeFileSync(join(data, 'errors.log'), '\n=== old report\nx\n'.repeat(5000));   // past the cap
  gate('ls', { scripts: broken, env });
  const capped = readFileSync(join(data, 'errors.log'), 'utf8');
  const limit = Number(readFileSync(join(SCRIPTS, 'hook_support.py'), 'utf8').match(/^LOG_LIMIT = (\d+) \* (\d+)$/m).slice(1).reduce((x, y) => x * y));
  assert.ok(Buffer.byteLength(capped) <= limit);
  assert.match(capped, /planted failure\n?$/);   // the newest report is kept, the oldest dropped
});

test('a guard that runs too long is stopped and blocks', () => {
  const slow = tempDir('dovestar-slow-');
  cpSync(SCRIPTS, slow, { recursive: true });
  writeFileSync(join(slow, 'shell_commands.py'), `${readFileSync(join(SCRIPTS, 'shell_commands.py'), 'utf8')}
def simple_commands(command, cwd=None):
    import time
    time.sleep(5)
    return []
`);
  const r = guard('git status', { scripts: slow, env: { DOVESTAR_GUARD_SECONDS: '1' } });
  assert.equal(r.status, 2);
  assert.match(r.stderr, /failed to run \(exit 124\)/);
});

test('a guard that cannot even start blocks; a gate that cannot start lets the tool through', () => {
  const broken = tempDir('dovestar-noimport-');
  cpSync(SCRIPTS, broken, { recursive: true });
  writeFileSync(join(broken, 'shell_commands.py'), 'raise ImportError("planted")\n');
  assert.equal(guard('git status', { scripts: broken }).status, 2);
  assert.notEqual(gate('ls', { scripts: broken }).status, 2);
});

test('without python3 the hook scripts fall back as they say', () => {
  const bin = tempDir('dovestar-nopython-');
  for (const tool of ['bash', 'cat', 'grep', 'dirname']) {
    const found = spawnSync('bash', ['-c', `command -v ${tool}`], { encoding: 'utf8' }).stdout.trim();
    symlinkSync(found, join(bin, tool));
  }
  const env = { PATH: bin };
  const run = (stage, command) => spawnSync(join(bin, 'bash'), [join(SCRIPTS, 'guard.sh'), stage], {
    input: JSON.stringify({ session_id: 's1', tool_name: 'Bash', tool_input: { command } }), encoding: 'utf8', env, timeout: HOOK_TIMEOUT_MS,
  });
  assert.equal(run('shell', PUSH).status, 2);
  assert.equal(run('shell', 'git status').status, 0);
  const noGrep = tempDir('dovestar-nogrep-');
  for (const tool of ['bash', 'cat', 'dirname']) symlinkSync(join(bin, tool), join(noGrep, tool));
  const blind = spawnSync(join(noGrep, 'bash'), [join(SCRIPTS, 'guard.sh'), 'shell'], {
    input: JSON.stringify({ tool_name: 'Bash', tool_input: { command: 'ls' } }), encoding: 'utf8', env: { PATH: noGrep }, timeout: HOOK_TIMEOUT_MS,
  });
  assert.equal(blind.status, 2);   // with neither python3 nor grep, nothing can be checked: blocked
  const d = run('delivery', HANDOVER);
  assert.equal(d.status, 0);
  assert.match(d.stderr, /python3 is missing/);
  const reminder = run('prompt', '').stdout.trim();
  const fallback = readFileSync(join(SCRIPTS, 'prompt_reminder.py'), 'utf8').match(/FALLBACK = \(([\s\S]*?)\)\n/)[1]
    .split('\n').map((part) => part.trim().replace(/^"|"$/g, '')).join('');
  assert.equal(reminder, fallback);
});

test('no safety net fired during any of these runs', () => {
  assert.equal(existsSync(join(DATA, 'errors.log')), false, existsSync(join(DATA, 'errors.log')) ? readFileSync(join(DATA, 'errors.log'), 'utf8') : '');
});

test('a large script is read once, however many checks of the shell stage ask for it', () => {
  // Counted, not timed: the stage runs in this one process, with a counter around the reader's scan and its split.
  // The script holds many small texts of its own, as a real configure does: they must not push it out of what is kept.
  const dir = tempDir('dovestar-shell-once-');
  writeFileSync(join(dir, 'configure'), `#!/bin/sh\n${Array.from({ length: 300 }, (_, i) => `if test "x$ac_cv" != xno; then x=$(echo ${i}); fi\n`).join('')}`, { mode: 0o755 });
  const code = [
    'import collections, functools',
    'import shell_commands as s',
    'asked = {"scan": collections.Counter(), "split": collections.Counter()}',
    'def counted(name, real):',
    '    def count(text, *more):',
    '        asked[name][text] += len(text) > 5000',
    '        return real(text, *more)',
    '    return count',
    's.scan_once = functools.lru_cache(**s.scan_once.cache_parameters())(counted("scan", s.scan_once.__wrapped__))',
    's.words_of = counted("split", s.words_of)',
    'import guard_engine',
    'try:',
    '    status = guard_engine.main(["guard_engine.py", "shell"])',
    'except SystemExit as end:',
    '    status = end.code',
    'print(status or 0, *(max(a.values()) for a in asked.values()))',
  ].join('\n');
  const r = spawnSync('python3', ['-B', '-c', code], {
    encoding: 'utf8', timeout: 65_000, input: JSON.stringify({ session_id: 's1', tool_name: 'Bash', tool_input: { command: './configure' }, cwd: dir }),
    env: { ...process.env, PYTHONPATH: SCRIPTS, DOVESTAR_NOW: '', CLAUDE_PLUGIN_DATA: DATA, CLAUDE_PROJECT_DIR: PROJECT, DOVESTAR_GUARDS_FILE: GUARDS },
  });
  assert.equal(r.status, 0, r.stderr);
  assert.equal(r.stdout.trim(), '0 1 1', 'the exit status, and how often the script was scanned and split');
});

test('words are split as Python\'s own shlex splits them', () => {
  // shlex is the oracle: every short text of the characters that matter, and seeded longer ones.
  const code = `
import itertools, random, shlex
import shell_commands as s
def oracle(text):
    lexer = shlex.shlex(text, posix=True, punctuation_chars=s.PUNCTUATION)
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \\t\\r", True, ""
    return list(lexer)
def tried(split, text):
    try:
        return split(text)
    except ValueError:
        return "ValueError"
texts = ["".join(c) for n in range(6) for c in itertools.product("a '\\"\\\\;\\n", repeat=n)]
rng = random.Random(40)
letters = "ab \\t\\r\\n'\\"\\\\;|&()<>#$=\\u00e9\\ue000\\0"
texts += ["".join(rng.choice(letters) for _ in range(rng.randint(6, 30))) for _ in range(20000)]
wrong = [t for t in texts if tried(oracle, t) != tried(s.words_of, t) or tried(shlex.split, t) != tried(s.plain_words, t)]
print(len(texts), wrong[:3])
`;
  const r = spawnSync('python3', ['-B', '-c', code], { encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS } });
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /^3\d{4} \[\]\n$/);
});

test('a folder is followed as os.path.realpath follows it: links, loops, missing folders, .. and .', () => {
  const dir = tempDir('dovestar-shell-real-');
  const code = `
import os, random, sys
os.chdir(sys.argv[1])
import data_guard as d
os.makedirs("a/b/c"); os.makedirs("x")
for name, to in (("a/l", "../x"), ("x/back", "../a"), ("loop", "loop"), ("a/b/abs", os.path.join(sys.argv[1], "x")), ("gone", "nowhere/at/all"), ("x/up", "..")):
    os.symlink(to, name)
rng = random.Random(41)
parts = ["a", "b", "c", "l", "x", "back", "loop", "abs", "gone", "up", "none", ".", "..", ""]
paths = [sys.argv[1] + "/" + "/".join(rng.choice(parts) for _ in range(rng.randint(1, 9))) for _ in range(5000)] + ["/", "//", "//a", "a/l", ".", ""]
wrong = [p for p in paths if d.real_path(p) != os.path.realpath(p)]
# A script that changes folder on every line: each folder is looked up once, not again for every line below it.
looked = []
real = os.lstat
os.lstat = lambda p, **k: looked.append(p) or real(p, **k)
os.path.islink = lambda p: looked.append(p) or False
at = sys.argv[1]
for i in range(300):
    at += f"/d{i}"
    d.real_path(at), d.real_path(at + "/./r.sh")
print(len(paths), wrong[:3], len(looked) < 700)
`;
  const r = spawnSync('python3', ['-B', '-c', code, dir], { encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS } });
  assert.equal(r.status, 0, r.stderr);
  assert.equal(r.stdout, '5006 [] True\n');
});

test('data packed into one variable passes at any size a script is read at; one that keeps growing is stopped', () => {
  const dir = tempDir('dovestar-shell-packed-');
  const slow = { cwd: dir, timeout: 65_000, env: { DOVESTAR_GUARD_SECONDS: '60' } };
  const data = 'QUJD'.repeat(225_000);
  for (const [name, text] of [['word', `P=${data}\necho $P | base64 -d > /dev/null\n`], ['quoted', `P='${data}'\necho "$P" | base64 -d > /dev/null\n`], ['printed', `echo "${data}" | base64 -d > /dev/null\n`]]) {
    writeFileSync(join(dir, `${name}.sh`), text);
    assert.equal(guard(`bash ${name}.sh`, slow).status, 0, name);
    writeFileSync(join(dir, `${name}.sh`), `${text}${PUSH}\n`);
    assert.equal(guard(`bash ${name}.sh`, slow).status, 2, `${name}, and a push after it`);
  }
  const copies = `P=${data.slice(0, 400_000)}\n${Array.from({ length: 30_000 }, (_, i) => `V${i}=$P`).join('\n')}\n`;
  writeFileSync(join(dir, 'copies.sh'), copies);
  assert.match(guard('bash copies.sh', slow).stderr, /grows past what can be read/, 'copied over and over: stopped before it fills the memory');
  const doubling = `A=xxxxxxxxxx; ${'A=$A$A; '.repeat(40)}echo $A`;
  assert.match(guard(doubling, slow).stderr, /grows past what can be read/);
});

test('a line is read once per process; each caller gets its own copy, and an unreadable line stays unreadable', () => {
  const code = [
    'import shell_commands as s',
    'a = s.simple_commands("echo a; ls b", "/tmp")',
    'a[0].append("changed"); a.append(["x"])',
    'b = s.simple_commands("echo a; ls b", "/tmp")',
    'import tempfile, os',
    'big = os.path.join(tempfile.mkdtemp(), "big.sh")',
    'open(big, "w").write("echo x\\n" * 200000)',
    'assert b == [["echo", "a"], ["ls", "b"]], b',
    'for _ in range(2):',
    '    try:',
    '        s.simple_commands("bash " + big + "; echo after", "/tmp")',
    '    except s.Unreadable as e:',
    '        assert e.commands == [["bash", big], ["echo", "after"]], e.commands',
    '    else:',
    '        raise SystemExit("not unreadable")',
    'for i in range(s.READ_KEPT + 3): s.simple_commands(f"echo {i}", "/tmp")',
    'assert len(s._read) <= s.READ_KEPT',
    'print("ok")',
  ].join('\n');
  const r = spawnSync('python3', ['-B', '-c', code], { encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS } });
  assert.equal(r.status, 0, r.stderr);
  assert.equal(r.stdout.trim(), 'ok');
});
