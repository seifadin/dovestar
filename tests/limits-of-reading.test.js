// What reading a command's text can't show (decision 0039): programs' own code, pushes stopped by git itself, what a
// batch of calls changed, a yes compared with the chat's record, a settings file loosened, and the sandbox.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { SCRIPTS, chatFile, cleanup, diskProfile, makeWorld, plan, run, seed } from './guard-helpers.js';

const made = [];
after(() => cleanup(made));
const world = () => makeWorld(made);
const temp = () => { const d = mkdtempSync(join(tmpdir(), 'dovestar-limits-')); made.push(d); return d; };
const state = (w) => JSON.parse(readFileSync(chatFile(w, 'state', '.json'), 'utf8'));
const planOf = (w) => JSON.parse(readFileSync(chatFile(w, 'plans', '.json'), 'utf8'));
const shell = (w, command, extra = {}) => run(w, 'shell', { tool_name: 'Bash', tool_use_id: 't1', tool_input: { command }, ...extra });
const git = (cwd, args, env = {}) => spawnSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', ...args], { cwd, encoding: 'utf8', env: { ...process.env, ...env } });

// ----- program code

const PUSHES = [
  `python3 -c "import subprocess; subprocess.run(['git','push'])"`,
  `python3 -c "import subprocess as s; s.check_output(f'git push {x}', shell=True)"`,
  `python3 -c "import subprocess as s; s.run('git push'.split())"`,
  `python3 -c "import os; os.execvp('git',['git','push'])"`,
  "python3 - <<'EOF'\nimport os\nos.system('git push origin')\nEOF",
  `echo "import os; os.system('git push')" | python3`,
  `python3 <<< "import os; os.system('git push')"`,
  `bash -c "python3 -c 'import os; os.system(\\"git push\\")'"`,
  `node -e "require('child_process').execSync('git push')"`,
  `node --eval="require('child_process').spawn('git',['push','--force'])"`,
  `deno eval "new Deno.Command('git',{args:['push']})"`,
  `perl -e 'system "git push"'`, `perl -e 'system("git","push")'`, "ruby -e '`git push`'", `ruby -e 'exec "git", "push"'`,
  `php -r 'shell_exec("git push");'`,
  'python3 r.py', 'python3 -u ./r.py --x', 'uv run r.py', 'cd sub && python3 ../r.py', 'node r.mjs', './x', 'python3 nested.py',
];
const HARMLESS = [
  `python3 -c "print('git push')"`, `python3 -c "import subprocess; subprocess.run(['git','log'])"`,
  "cat > f.py <<'EOF'\nimport os\nos.system('git push')\nEOF",
  "python3 - <<'EOF'\nopen('a','w').write(\"subprocess.run(['git','push'])\")\nEOF",
  `node -e "/x/.exec('git push'); console.log('git push')"`, 'node --test r.mjs', 'python3 -m http.server --help', 'python3 missing.py',
  `grep -rn "os.system('git push')" .`, 'node quiet.mjs', 'python3 -c "it doesn"',
];

test('a push that a program on the line starts is stopped, and a text that only names one passes', () => {
  const w = world();
  mkdirSync(join(w.project, 'sub'));
  writeFileSync(join(w.project, 'r.py'), 'import subprocess\nsubprocess.run(["git", "-C", x, "push"])\n');
  writeFileSync(join(w.project, 'nested.py'), 'import os\nos.system("python3 r.py")\n');
  writeFileSync(join(w.project, 'r.mjs'), 'import cp from "node:child_process";\ncp.spawnSync("git", ["push", b]);\n');
  writeFileSync(join(w.project, 'quiet.mjs'), '// exec("git push")\nimport "node:child_process";\nconst t = "spawn(\'git push\')";\nconsole.log(t, /git/.exec("git push"));\n');
  writeFileSync(join(w.project, 'x'), '#!/usr/bin/env python3\nimport os\nos.system("git push")\n');
  chmodSync(join(w.project, 'x'), 0o755);
  for (const command of PUSHES) {
    const r = shell(w, command);
    assert.equal(r.status, 2, command + r.all);
    assert.match(r.err, /git push is blocked.*started by/, command);
  }
  for (const command of HARMLESS) assert.doesNotMatch(shell(w, command).err, /release_guard/, command);
});

test('a here-document is read to its own end, and thousands of them in one pass', () => {
  const w = world();
  const doc = (marker, end, code) => `python3 - <<${marker}\n${code}\n${end}\n`;
  const pushing = "import os\nos.system('git push')";
  assert.match(shell(w, `cat <<A\nx\nA\n${doc("-'E'", '\tE', pushing)}`).err, /started by the program in the here-document/);
  assert.match(shell(w, `python3 - <<E\n${pushing}`).err, /started by/, 'its end is missing: it runs to the end');
  assert.doesNotMatch(shell(w, `cat <<E\npython3 - <<F\n${pushing}\nF\nE\n`).err, /release_guard/, 'a document inside another is its text');
  assert.match(shell(w, `out=$(python3 - <<'E'\n${pushing}\nE\n)`).err, /started by/, 'inside a substitution');
  for (const marker of ["'END-PY'", '\\END-PY']) assert.match(shell(w, `python3 - <<${marker}\n${pushing}\nEND-PY\n`).err, /started by/, marker);
  assert.match(shell(w, `cat <<'E' | python3 -\n${pushing}\nE\n`).err, /started by/);
  writeFileSync(join(w.project, 'doc.sh'), `python3 - <<'E'\n${pushing}\nE\n`);
  assert.match(shell(w, 'bash doc.sh').err, /started by/, 'in a script file');
  // Python's own warnings about a program's text don't stand in the guard's message
  writeFileSync(join(w.project, 'odd.py'), 'import os, re\nre.compile("\\S")\nos.system("git push")\n');
  assert.match(shell(w, 'python3 odd.py').err, /^Dovestar release_guard.*started by/);
  assert.equal(shell(w, '<<A\n'.repeat(3000)).status, 2, 'blocked as too large to read, inside the time the host gives');
});

test('a program is read by its own language, past what stands in front of it, and a large one is let through', () => {
  const w = world();
  const pushing = 'import os\nos.system("git push")\n';
  writeFileSync(join(w.project, 'p.py'), `#!/usr/bin/env python3\n${pushing}`);
  chmodSync(join(w.project, 'p.py'), 0o755);
  writeFileSync(join(w.project, 'p.pl'), 'system("git push");\n');
  for (const c of ['env ./p.py', 'timeout 5 ./p.py', 'if ./p.py; then echo; fi', 'python3 -I p.py', 'python3 -W ignore p.py', 'perl -W p.pl', 'perl -MGetopt::Long p.pl', `ruby -e 'require "json"; puts \`git push\`'`, `perl -ne 'system "git push"' f`]) assert.match(shell(w, c).err, /started by/, c);
  for (const c of ["node -e 'console.log(`git push is off here`)'", `python3 -c 'mock.call("git push")'`, `python3 -c 'sh.run("git push")'`]) assert.doesNotMatch(shell(w, c).err, /release_guard/, c);
  // a binary and a bundle over the limit are ordinary programs
  writeFileSync(join(w.project, 'tool'), Buffer.concat([Buffer.from([0x7f, 0x45, 0x4c, 0x46, 0]), Buffer.alloc(1_100_000)]));
  chmodSync(join(w.project, 'tool'), 0o755);
  writeFileSync(join(w.project, 'bundle.js'), 'x();\n'.repeat(250_000));
  for (const c of ['./tool serve', 'node bundle.js', '/usr/bin/git status']) assert.doesNotMatch(shell(w, c).err, /release_guard/, c);
  // what the shell reader refuses is refused behind a program too
  writeFileSync(join(w.project, 'big.sh'), 'true\n'.repeat(250_000));
  assert.match(shell(w, `python3 -c 'import os; os.system("git push; bash big.sh")'`).err, /release_guard/);
});

// [file name, text]: a push each starts, in a way its language has for it
const STARTS = [
  ['alias.js', "const run = require('child_process').execSync;\nrun('git push');"], ['hash.js', "const cp = require('child_process');\nconst n = this.#x; cp.execSync('git push');"],
  ['pattern.js', "const cp = require('child_process');\nconst a = s.replace(/\"/g, ''), b = /`/g;\ncp.execSync('git push');"], ['comment.js', "import { spawn } from 'child_process';\nspawn(\n  // the program\n  'git',\n  ['push']);"],
  ['plus.js', "import * as cp from 'node:child_process';\ncp.execSync('cd ' + dir + ' && git push');"], ['own.js', "import { execSync } from 'node:child_process';\nconst sh = (cmd) => execSync(cmd);\nsh('git push');"], ['named.js', "import { execSync as go } from 'node:child_process';\ngo('git push');"],
  ['shlex.py', "import shlex, subprocess\nsubprocess.run(shlex.split('git push'))"], ['star.py', "import subprocess\nsubprocess.run(['git', *['push']])"], ['format.py', "import subprocess\nsubprocess.run('git push {}'.format(x), shell=True)"],
  ['percent.py', "import subprocess\nsubprocess.run('git push %s' % x, shell=True)"], ['join.py', "import subprocess\nsubprocess.run(' '.join(['git', 'push']), shell=True)"], ['own.py', "import subprocess\ndef run(cmd):\n    subprocess.run(cmd, check=True)\nrun(['git', 'push'])"],
  ['bom.py', "\ufeffimport subprocess\nsubprocess.run(['git', 'push'])"], ['two.py', "import subprocess\nprint 'python 2'\nsubprocess.call(['git', 'push'])"], ['inner.py', 'exec("import os; os.system(\'git push\')")'],
  ['count.pl', 'my $n = $#list; system("git push");'], ['q.pl', 'system q(git push);'], ['qx.pl', 'print qx(git push);'], ['x.rb', '%x(git push)'], ['in.rb', 'puts "a #{x ? "y" : "z"} b"\nsystem "git push" if y'], ['a.php', '<?php\n$a = $x["a"]; // it\'s\n\\exec("git push");'],
];
const NO_START = [
  ['page.js', "// child_process\nawait page.exec('git push')"], ['x.test.js', "import { spawnSync } from 'node:child_process';\nconst run = (cmd) => judge(cmd);\nexpect(run('git push')); sh('git push'); cli.exec('git push');"],
  ['mock.py', "import subprocess\ndef run(cmd): return judge(cmd)\nrun('git push'); run(['git', 'push']); mock.call(['git', 'push'])"], ['say.js', "import 'node:child_process';\n/* execSync('git push') */ const re = /execSync('git push')/;"],
];

test('a push is found in the ways each language has to start one, and a function that only looks like it is not', () => {
  const w = world();
  const runs = { js: 'node', py: 'python3', pl: 'perl', rb: 'ruby', php: 'php' };
  for (const [list, want] of [[STARTS, 2], [NO_START, 0]]) for (const [name, text] of list) {
    writeFileSync(join(w.project, name), text);
    const r = shell(w, `${runs[name.split('.').pop()]} ${name}`);
    assert.equal(r.status, want, `${name}: ${r.all}`);
  }
  writeFileSync(join(w.project, 'q.awk'), 'BEGIN{system("git push")}');
  writeFileSync(join(w.project, 'n.txt'), 'system("git push")');
  assert.equal(shell(w, 'cat n.txt | awk -f fine.awk').status, 0);
  for (const c of [`awk 'BEGIN{system("git push")}'`, `osascript -e 'do shell script "git push"'`, 'awk -f q.awk', 'node alias', 'python3 -uW ignore own.py', 'python3 -m pdb own.py', 'pushd . && python3 own.py']) assert.match(shell(w, c).err, /started by/, c);
});

test('a stage run by hand in a roundabout way is stopped, and a trial with its own folder is not', () => {
  const w = world();
  seed(w, 'plans', 's1.json', plan({ state: 'building', confirmedBy: {} }));
  const guard = join(SCRIPTS, 'guard.sh');
  for (const c of ['uv run --no-project python guard_engine.py prompt', 'python3 -mguard_engine prompt', `bash ${SCRIPTS}/gu?rd.sh prompt`, `ln -s ${guard} /tmp/dv-x; bash /tmp/dv-x prompt`, `find ${SCRIPTS} -name guard.sh -exec bash {} prompt \\;`, `python3 -c "import guard_engine; guard_engine.main()"`, `python3 -c "import runpy; runpy.run_path('${SCRIPTS}/guard_engine.py')"`]) assert.match(shell(w, c).err, /guard_data_protected_shell/, c);
  for (const c of [`CLAUDE_PLUGIN_DATA=/tmp/dv-own bash ${guard} prompt < f`, `grep -n prompt ${guard}`, 'git diff guard.sh; echo prompt', 'python3 guard_engine.py --registry', `rg -n prompt ${SCRIPTS}/guard_engine.py`, `sed -n 1,50p ${SCRIPTS}/guard_engine.py | grep prompt`, `ruff check ${SCRIPTS}/guard_engine.py && grep -rn prompt x`, "find docs -name 'guide*.md' -exec grep -l prompt {} +", 'python3 -m pytest tests/test_guard_engine.py -k prompt']) assert.doesNotMatch(shell(w, c).err, /guard_data_protected_shell/, c);
});

test('an agent may not commit or publish from a program, and nobody runs a stage or writes the records from one', () => {
  const w = world();
  const code = (text) => `python3 -c "${text}"`;
  assert.match(shell(w, code("import os; os.system('npm publish')"), { agent_id: 'a1' }).err, /never publish.*started by/);
  assert.match(shell(w, code("import os; os.system('git commit -m x')"), { agent_id: 'a1' }).err, /agents never commit/);
  assert.doesNotMatch(shell(w, code("import os; os.system('npm publish')")).err, /release_guard/);
  writeFileSync(join(w.project, 'forge.py'), `import subprocess\nsubprocess.run(["bash", "${join(SCRIPTS, 'guard.sh')}", "prompt"])\n`);
  assert.match(shell(w, 'python3 forge.py').err, /guard_data_protected_shell.*forge\.py starts/);
  writeFileSync(join(w.project, 'write.py'), `open("${join(w.data, 'state', 's1.json')}", "w").write("{}")\n`);
  assert.match(shell(w, 'python3 write.py').err, /write\.py names .*state and writes/);
  writeFileSync(join(w.project, 'read.py'), `print(open("${join(w.data, 'state', 's1.json')}").read())\n`);
  assert.doesNotMatch(shell(w, 'python3 read.py').err, /guard_data_protected/);
});

// ----- pushes turned off by git's own setting

test('git itself refuses a push in the session, whatever starts it, and still fetches', () => {
  const w = world();
  const file = join(w.data, 'env.sh');
  writeFileSync(file, 'export OTHER=1');
  const start = (env = {}) => run(w, 'session-start', { source: 'startup' }, { env: { CLAUDE_ENV_FILE: file, ...env } });
  assert.match(start().out, /pushes are off/);
  const once = readFileSync(file, 'utf8');
  assert.ok(once.startsWith('export OTHER=1\n#'));
  for (const line of once.trim().split('\n')) assert.match(line, /^(#|export \w+=\S+$)/, 'PowerShell reads plain assignments only');
  start();
  assert.equal(readFileSync(file, 'utf8'), once, 'written once');
  const repo = temp();
  git(repo, ['init', '-q']);
  const url = (address, more = []) => {
    git(repo, ['remote', 'remove', 'o']);
    git(repo, ['remote', 'add', 'o', address]);
    return spawnSync('bash', ['-c', `. "${file}"; git remote get-url ${more.join(' ')} o`], { cwd: repo, encoding: 'utf8' }).stdout.trim();
  };
  for (const a of ['https://h/x.git', 'http://h/x', 'ssh://git@h/x', 'git://h/x', 'git@h:x']) {
    assert.match(url(a, ['--push']), /^the-user-pushes:\/\//, a);
    assert.equal(url(a), a, 'fetches from the same address');
  }
  git(repo, ['commit', '-q', '--allow-empty', '-m', 'x']);
  const push = spawnSync('bash', ['-c', `. "${file}"; python3 -c "import subprocess,sys; sys.exit(subprocess.run(['git','push','o','HEAD:x']).returncode)"`], { cwd: repo, encoding: 'utf8' });
  assert.notEqual(push.status, 0);
  assert.match(push.stderr, /the-user-pushes/);
  // On from what the session has; left alone at the user's own switch; quiet where the host gives no file.
  const second = join(w.data, 'env2.sh');
  start({ CLAUDE_ENV_FILE: second, GIT_CONFIG_COUNT: '2' });
  assert.match(readFileSync(second, 'utf8'), /COUNT=8\nexport GIT_CONFIG_KEY_2=/);
  const third = join(w.data, 'env3.sh');
  start({ CLAUDE_ENV_FILE: third, DOVESTAR_ALLOW_PUSH: '1' });
  assert.ok(!existsSync(third));
  assert.doesNotMatch(start({ CLAUDE_ENV_FILE: '' }).all, /pushes/);
  assert.match(start({ CLAUDE_ENV_FILE: join(w.data, 'no', 'such') }).all, /could not be turned off/);
});

// ----- after a batch

const batch = (w, calls = [{}], extra = {}) => run(w, 'tool-batch', { hook_event_name: 'PostToolBatch', tool_calls: calls.map((c) => ({ tool_name: 'Bash', tool_use_id: 't1', tool_input: { command: 'python3 x.py' }, ...c })), ...extra });
let messages = 0;
const message = (w, prompt, extra = {}) => run(w, 'prompt', { prompt, prompt_id: `m${messages += 1}`, ...extra });
const repoWorld = () => { const w = world(); git(w.project, ['init', '-q']); writeFileSync(join(w.project, 'a.txt'), '1'); git(w.project, ['add', '-A']); git(w.project, ['commit', '-qm', 'x']); return w; };
const change = (w, text = '2') => writeFileSync(join(w.project, 'a.txt'), text);

test('a change of the project before the yes stops the turn, whatever made it', () => {
  const w = repoWorld();
  message(w, 'please look');
  assert.equal(shell(w, 'python3 x.py').status, 0);
  assert.equal(batch(w).status, 0, 'nothing changed');
  change(w);
  const r = batch(w);
  assert.equal(r.status, 2, r.all);
  assert.match(r.err, /change_before_yes.*a\.txt changed while the plan has no yes yet/);
  assert.doesNotMatch(r.err, /y\/N/, 'nobody can answer here, so it asks nothing');
  assert.equal(batch(w).status, 0, 'said once');
  change(w, '1');
  assert.equal(batch(w).status, 0, 'undone, which is what it asked for');
  change(w, '3');
  assert.equal(batch(w).status, 2);
});

test('a folder that is no repository is watched too', () => {
  const w = world();
  change(w);
  shell(w, 'python3 x.py');
  assert.equal(batch(w).status, 0);
  change(w, 'longer');
  assert.match(batch(w).err, /a\.txt changed/);
});

test('a file too large to read is judged by its size and time, and a tree that is given up is not tried again', () => {
  const w = repoWorld();
  spawnSync('truncate', ['-s', '3G', join(w.project, 'big.bin')]);
  const t = Date.now();
  assert.equal(shell(w, 'python3 x.py').status, 0);
  assert.ok(state(w).trees.main.named['big.bin'].startsWith('3221225472 '), `${Date.now() - t} ms`);
  seed(w, 'state', 's1.json', { ...state(w), trees: { main: { head: null, files: null, named: {}, at: 1 } } });
  change(w);
  assert.equal(batch(w).status, 0);
});

test('work under a yes leaves no old tree behind, and the first tree of a turn is the one kept', () => {
  const w = repoWorld();
  shell(w, 'python3 x.py');
  const first = state(w).trees.main;
  seed(w, 'plans', 's1.json', plan({ state: 'building', confirmedBy: {} }));
  change(w);
  batch(w);
  assert.equal(state(w).trees.main, undefined);
  seed(w, 'plans', 's1.json', plan({ state: 'delivered', confirmedBy: {} }));
  shell(w, 'python3 x.py');
  assert.notDeepEqual(state(w).trees.main, first);
  assert.equal(batch(w).status, 0);
});

test('what is not an unapproved change is not reported', () => {
  const own = repoWorld();
  shell(own, 'python3 x.py');
  message(own, 'I changed it myself');
  change(own);
  shell(own, 'python3 x.py');
  assert.equal(batch(own).status, 0, 'a change between messages is his');

  const pulled = repoWorld();
  shell(pulled, 'git pull');
  change(pulled); git(pulled.project, ['commit', '-qam', 'y']);
  assert.equal(batch(pulled).status, 0, 'a new commit');

  const cloned = repoWorld();
  shell(cloned, 'git clone x y');
  mkdirSync(join(cloned.project, 'y')); writeFileSync(join(cloned.project, 'y', 'f'), '');
  assert.equal(batch(cloned, [{ tool_input: { command: 'git clone x y' } }]).status, 0, 'a clone');

  const confirmed = repoWorld();
  seed(confirmed, 'plans', 's1.json', plan({ state: 'building', confirmedBy: {} }));
  shell(confirmed, 'python3 x.py'); change(confirmed);
  assert.equal(batch(confirmed).status, 0, 'the plan has its yes');

  const let_ = repoWorld();
  shell(let_, 'python3 x.py');
  const s = state(let_);
  seed(let_, 'state', 's1.json', { ...s, spent: [{ check: 'ready_gate_shell', key: 'k', call: 't1' }] });
  change(let_);
  assert.equal(batch(let_).status, 0, 'the work owner let that write through');
});

test('a role that only reads is reported when the project changes, unless another caller edited it', () => {
  const w = repoWorld();
  seed(w, 'plans', 's1.json', plan({ state: 'checking', confirmedBy: {} }));
  const as = { agent_id: 'a1', agent_type: 'dovestar:reviewer' };
  shell(w, 'python3 x.py', as);
  change(w);
  assert.match(batch(w, [{}], as).err, /the reviewer may only read/);
  shell(w, 'python3 x.py', as);
  seed(w, 'state', 's1.json', { ...state(w), lastEditAt: Date.now() / 1000 + 5 });
  change(w, '3');
  assert.equal(batch(w, [{}], as).status, 0);
});

test('a guard set to warn says it and lets the turn go on', () => {
  const w = repoWorld();
  writeFileSync(join(w.project, '.dovestar', 'profile.md'), '## Guard modes\n\n- change_before_yes: warn\n');
  shell(w, 'python3 x.py');
  change(w);
  const r = batch(w);
  assert.equal(r.status, 0);
  const said = JSON.parse(r.out).hookSpecificOutput;
  assert.equal(said.hookEventName, 'PostToolBatch');
  assert.match(said.additionalContext, /a\.txt/);
});

// ----- a yes and the chat's record

const line = (o) => JSON.stringify(o);
const user = (id, content, more = {}) => line({ type: 'user', promptId: id, message: { role: 'user', content }, ...more });
const recordWorld = (lines, { id = 'p9', at = 100 } = {}) => {
  const w = world();
  const transcript = join(w.data, 'chat.jsonl');
  if (lines) writeFileSync(transcript, `${lines.join('\n')}\n`);
  seed(w, 'plans', 's1.json', plan({ state: 'confirmed', confirmedBy: { promptId: id } }));
  seed(w, 'state', 's1.json', { confirmedAt: at });
  const go = (env = {}) => batch(w, [{}], { transcript_path: transcript, ...env });
  // a yes is doubted at the second look
  return { w, go: (env) => { const r = go(env); return r.status === 0 && r.out === '' && !planOf(w).confirmedBy?.seen ? go(env) : r; }, once: go };
};

test('a yes with no message of its own in the record is taken back', () => {
  const forged = recordWorld([user('p1', 'please look')]);
  assert.match(forged.go().err, /yes_on_record.*is not in the chat's record/);
  assert.equal(planOf(forged.w).state, 'planned');
  const reused = recordWorld([user('p9', 'please look')]);
  assert.match(reused.go().err, /has no message of its own/);
  const quoted = recordWorld([user('p1', 'look'), line({ type: 'assistant', message: { content: 'p9 "promptId"' } })]);
  assert.equal(quoted.go().status, 2, 'an id inside a text is not the message');
});

test('a yes that stands in the record is looked up once; a late, missing or idless record stops nothing', () => {
  for (const content of ['yes', 'yes please', 'go ahead', [{ type: 'text', text: 'yes' }], 'yes\n<system-reminder>time zone</system-reminder>']) {
    const real = recordWorld([user('p1', 'plan it'), user('p9', 'a note', { isMeta: true }), user('p9', content)]);
    assert.equal(real.go().status, 0, JSON.stringify(content));
    assert.equal(planOf(real.w).confirmedBy.seen, true);
  }
  const bare = recordWorld([user('p1', 'x'), line({ type: 'attachment', promptId: 'p9' })]);
  assert.equal(bare.go().status, 0, 'the id, with no text to read');
  const late = recordWorld([user('p1', 'x')], { at: Date.now() / 1000 });
  assert.equal(late.go().status, 0);
  assert.ok(!planOf(late.w).confirmedBy.seen, 'and is looked up again');
  for (const lines of [null, [line({ type: 'user', message: { role: 'user', content: 'yes' } })]]) {
    const none = recordWorld(lines);
    const r = none.go();
    assert.equal(r.status, 0);
    assert.match(r.out, /keeps no chat record/);
    assert.equal(none.go().out, '', 'said once');
  }
});

// The lines Claude Code 2.1.357 writes: a message sent while Claude works has no id, and its hook gets the turn's.
const queued = (text) => line({ type: 'attachment', attachment: { type: 'queued_command', prompt: text } });

test('a yes sent while Claude works counts, under the id of the turn it was sent in', () => {
  const w = world();
  const transcript = join(w.data, 'chat.jsonl');
  const go = () => { seed(w, 'state', 's1.json', { ...state(w), confirmedAt: 1 }); return batch(w, [{}], { transcript_path: transcript }); };
  message(w, 'please plan it', { prompt_id: 'p1' });
  seed(w, 'plans', 's1.json', plan());
  assert.match(message(w, 'yes', { prompt_id: 'p1' }).out, /recorded as confirmed/);
  writeFileSync(transcript, `${[user('p0', 'yes'), user('p1', 'please plan it'), queued('and look at this'), queued('yes')].join('\n')}\n`);
  assert.equal(go().status, 0);
  assert.equal(planOf(w).confirmedBy.seen, true);
  // a second yes in the same turn, to a plan written since
  seed(w, 'plans', 's1.json', plan({ size: 'L' }));
  message(w, 'go ahead', { prompt_id: 'p1' });
  writeFileSync(transcript, `${[user('p1', 'please plan it'), queued('yes'), queued('go ahead')].join('\n')}\n`);
  assert.equal(go().status, 0);
});

test('a yes with no id, or one more than the record holds under an id, is taken back', () => {
  const none = recordWorld([user('p1', 'please look')], { id: undefined });
  assert.match(none.go().err, /is not in the chat's record/);
  const w = world();
  const transcript = join(w.data, 'chat.jsonl');
  writeFileSync(transcript, `${[user('p1', 'yes'), user('p2', 'now something else'), queued('yes')].join('\n')}\n`);
  for (const want of [0, 2]) {   // the real yes, then the hook run by hand with its id
    seed(w, 'plans', 's1.json', plan());
    message(w, 'yes', { prompt_id: 'p1' });
    seed(w, 'state', 's1.json', { ...state(w), confirmedAt: 1 });
    batch(w, [{}], { transcript_path: transcript });
    assert.equal(batch(w, [{}], { transcript_path: transcript }).status, want);
  }
  assert.equal(planOf(w).state, 'planned');
  const ahead = recordWorld([user('p1', 'x')], { id: undefined });
  seed(ahead.w, 'plans', 's1.json', plan({ state: 'building', confirmedBy: { promptId: null, approvedAhead: 'p1' } }));
  assert.equal(ahead.go().status, 0, 'started on approval ahead');
});

test('damaged records stop nothing', () => {
  const w = repoWorld();
  seed(w, 'state', 's1.json', { trees: { main: 5, a: { named: 3 } }, notices: [5, 'Dovestar: x'], settings: { a: 1 }, answers: 7 });
  const r = batch(w);
  assert.equal(r.status, 0, r.all);
  assert.doesNotMatch(r.all, /failed/);
});

test('a doubted yes is said once where the guard only warns', () => {
  const { w, go } = recordWorld([user('p1', 'please look')]);
  writeFileSync(join(w.project, '.dovestar', 'profile.md'), '## Guard modes\n\n- yes_on_record: warn\n');
  assert.match(go().out, /not in the chat's record/);
  assert.equal(go().out, '');
});

test('a yes the host writes down only when the batch is over is not doubted', () => {
  const { w, once } = recordWorld([user('p9', 'please plan it')]);
  assert.equal(once().status, 0);
  writeFileSync(join(w.data, 'chat.jsonl'), `${[user('p9', 'please plan it'), queued('yes')].join('\n')}\n`);
  assert.equal(once().status, 0);
  assert.equal(planOf(w).confirmedBy.seen, true);
});

test('a yes to a question is compared too', () => {
  const w = world();
  const transcript = join(w.data, 'chat.jsonl');
  seed(w, 'state', 's1.json', { pending: { check: 'done_gate', key: 'k', message: 'm' } });
  message(w, 'yes', { prompt_id: 'p2' });
  assert.equal(state(w).passes[0].prompt, 'p2');
  writeFileSync(transcript, `${user('p1', 'x')}\n`);
  seed(w, 'state', 's1.json', { ...state(w), passes: [{ ...state(w).passes[0], at: 1 }] });
  assert.equal(batch(w, [{}], { transcript_path: transcript }).status, 0);
  assert.match(batch(w, [{}], { transcript_path: transcript }).err, /the question about done_gate is not in/);
  assert.deepEqual(state(w).passes, []);
});

// ----- settings

test('a settings file that starts to loosen the guards is stopped, and said where someone reads it', () => {
  const w = world();
  const file = join(w.project, '.claude', 'settings.json');
  const home = { env: { CLAUDE_CONFIG_DIR: join(w.data, 'home') } };
  mkdirSync(join(w.project, '.claude'));
  const write = (o) => writeFileSync(file, typeof o === 'string' ? o : JSON.stringify(o));
  const changed = () => run(w, 'config-change', { source: 'project_settings', file_path: file }, home);
  write({ env: { HUSKY: '0' }, sandbox: { enabled: true } });
  assert.match(run(w, 'session-start', { source: 'startup' }, home).out, /env sets HUSKY/);
  write({ env: { HUSKY: '0' }, sandbox: { enabled: true }, model: 'x' });
  assert.equal(changed().status, 0, 'what it already said is not new');
  for (const [bad, says] of [[{ disableAllHooks: true }, /disableAllHooks/], [{ enabledPlugins: { 'dovestar@m': false } }, /turns dovestar@m off/],
    [{ env: { DOVESTAR_ALLOW_PUSH: '1' } }, /env sets DOVESTAR_ALLOW_PUSH/], [{ sandbox: { enabled: false } }, /sandbox\.enabled is false/], [{ sandbox: { excludedCommands: ['python3 *'] } }, /lets python3 \* run/],
    [{ sandbox: { excludedCommands: ['/bin/bash *'] } }, /lets \/bin\/bash \* run/], [{ sandbox: { excludedCommands: ['npm:*'] } }, /lets npm:\* run/], [{ sandbox: { allowUnsandboxedCommands: true } }, /allowUnsandboxedCommands lets/],
    [{ sandbox: { filesystem: { allowWrite: ['/'] } } }, /allowWrite opens \//], [{ sandbox: { filesystem: { allowWrite: ['~/'] } } }, /allowWrite opens ~\//], [{ sandbox: { network: { allowedDomains: ['*'] } } }, /allowedDomains opens \*/]]) {
    write(bad);
    assert.equal(changed().status, 2);
    const told = message(w, 'hello');
    assert.match(told.out, says);
    assert.match(told.out, /keeps its earlier settings/);
    assert.doesNotMatch(message(w, 'hello').out, says, 'said once');
  }
  // a protection taken out loosens the guards as much as one turned off
  write({ sandbox: { enabled: true }, enabledPlugins: { 'dovestar@m': true } });
  run(w, 'session-start', { source: 'startup' }, home);
  write({});
  assert.equal(changed().status, 2);
  assert.match(message(w, 'hello').out, /sandbox\.enabled is no longer set.*enabledPlugins\.dovestar@m is no longer set/);
  // one turned on during the session, then taken out again
  write({ sandbox: { enabled: true }, enabledPlugins: { 'dovestar@m': true } });
  assert.equal(changed().status, 0);
  write({});
  assert.equal(changed().status, 2);
  message(w, 'hello');
  // what the readme itself offers is no fault at each start
  write({ env: { DOVESTAR_ALLOW_PUSH: '1' }, sandbox: { enabled: false } });
  assert.doesNotMatch(run(w, 'session-start', { source: 'startup' }, home).out, /get in the guards' way/);
  for (const fine of [{ enabledPlugins: { 'other@m': false } }, { sandbox: { excludedCommands: ['docker compose *', 'npm test *', 'python3 "/x/plan_file.py" *'], filesystem: { allowWrite: ['~/.npm', '/tmp/build'] }, network: { allowedDomains: ['*.npmjs.org'] } } }, { sandbox: { filesystem: [], network: 'x' } }, 'not json', '[]']) {
    write(fine);
    assert.equal(changed().status, 0, JSON.stringify(fine));
  }
});

test('the sandbox: its state, the lines to add, and never a change by itself', () => {
  const w = world();
  const home = join(w.data, 'home');
  const show = () => { const r = spawnSync('python3', [join(SCRIPTS, 'sandbox.py'), 'show', '--project', w.project], { encoding: 'utf8', env: { ...w.vars, CLAUDE_CONFIG_DIR: home } }); assert.equal(r.status, 0, r.stderr); return r.stdout; };
  const start = () => run(w, 'session-start', { source: 'startup' }, { env: { CLAUDE_CONFIG_DIR: home } }).out;
  assert.match(start(), /sandbox is off/);
  assert.doesNotMatch(start(), /sandbox is off/, 'said once per project');
  const off = show();
  assert.match(off, /^The sandbox is off\./);
  assert.ok(!existsSync(join(w.project, '.claude')) && !existsSync(home), 'it writes nothing');
  mkdirSync(join(w.project, '.claude'));
  const file = join(w.project, '.claude', 'settings.local.json');
  writeFileSync(file, JSON.stringify({ sandbox: { enabled: true } }));
  assert.match(start(), /excludedCommands does not name/);
  writeFileSync(file, off.slice(off.indexOf('{')));
  assert.match(show(), /tools are set up in it/);
  assert.doesNotMatch(start(), /sandbox/);
});

test('a plan with a guards mode set to block denies at these stages with no question', () => {
  const w = repoWorld();
  diskProfile(w.project);
  shell(w, 'python3 x.py');
  change(w);
  batch(w);
  assert.equal(state(w).pending, null);
});
