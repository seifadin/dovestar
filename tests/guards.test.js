// The guard engine and its checks (plugin/scripts/guard_engine.py, checks/): the registry against the
// guards file, the profile adopting and dropping a card, warn against block, fail open and closed, the
// 🔴 y/N question passing once, the confirmation words and their negations, and every check with one
// planted case it must catch and one it must let through (practice 0003).
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { appendFileSync, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync, chmodSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, dirname, join } from 'node:path';
import { TEAM_RAN, SCRIPTS, TABLE, chatFile, cleanup, diskProfile, guardsJson, makeWorld, plan, run, seed } from './guard-helpers.js';

const made = [];
after(() => cleanup(made));
const world = (options) => makeWorld(made, options);
const j = (...parts) => parts.join('');

const planPath = (w) => join(w.data, 'plans', `${w.session}.json`);
const statePath = (w) => join(w.data, 'state', `${w.session}.json`);
const readPlan = (w) => JSON.parse(readFileSync(planPath(w), 'utf8'));
const readState = (w) => JSON.parse(readFileSync(statePath(w), 'utf8'));
// The plan's team counts as finished unless a test says otherwise (tests/conditions.test.js tests that rule).
const putPlan = (w, extra = {}, profile) => {
  seed(w, 'plans', `${w.session}.json`, { ...plan(extra), ...(profile ? { profile } : {}) });
  if (!existsSync(statePath(w)) || !Object.keys(readState(w).finishedRoles ?? {}).length) mergeState(w, { finishedRoles: TEAM_RAN });
};
// A plan whose main session also holds the project's top-level files (tests of other checks write there).
const ownTop = (extra = {}) => ({ parts: [...plan().parts, { name: 'top', owner: 'main', role: 'developer', risk: 'low', files: ['a.txt', 'a.js'] }], ...extra });
const putState = (w, state) => seed(w, 'state', `${w.session}.json`, state);
const mergeState = (w, extra) => putState(w, { ...(existsSync(statePath(w)) ? readState(w) : {}), ...extra });
const git = (dir, ...args) => spawnSync('git', ['-C', dir, ...args], { encoding: 'utf8' });
const gitRepo = (w, files = {}) => {
  git(w.project, 'init', '-q');
  appendFileSync(join(w.project, '.git', 'info', 'exclude'), '.dovestar/\n');   // the world's profile file is not part of the change
  git(w.project, '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', 'base');
  for (const [path, text] of Object.entries(files)) {
    mkdirSync(join(w.project, path, '..'), { recursive: true });
    writeFileSync(join(w.project, path), text);
  }
};
const BLOCKS = Object.fromEntries(TABLE.filter((r) => r[3] === 'block').map((r) => [r[1], { mode: 'block' }]));
const profile = (extra = {}) => ({ source: 'snapshot', commandsByPath: [], fullCommands: [], uiPaths: [], sharedPaths: [], otherProjects: [], acceptedWarnings: [], extraAudit: [], deliveryTools: [], deliveryCommands: [], practices: {}, guardModes: BLOCKS, models: {}, ...extra });

const write = (w, path, content = 'x', extra = {}) => run(w, 'write', { tool_name: 'Write', tool_input: { file_path: join(w.project, path), content }, ...extra });
const bash = (w, command, extra = {}, env = {}) => run(w, 'shell', { tool_name: 'Bash', tool_input: { command }, ...extra }, { env });
const agent = (w, tool_input, extra = {}) => run(w, 'agent-start', { tool_name: 'Agent', tool_use_id: 'tu1', tool_input, ...extra });
let messages = 0;   // the host gives each message an id of its own
const prompt = (w, text, extra = {}) => run(w, 'prompt', { prompt: text, prompt_id: `p${messages += 1}`, ...extra });
// What three rules that freed `case` patterns let through (decision 0046): the guard judges a pattern as any word.
const HIDDEN_DELETIONS = ['case $1 in a) (rm -rf /*);; esac', 'case $1 in a) x=/*;; esac; rm -rf $x', 'case $(rm -rf /*) in a) y;; esac', 'case x in $(rm -rf /*)) y;; esac', 'case x in `rm -rf /*`) y;; esac', '[[ -n $(rm -rf /*) ]]',
  '[[ a == b ]] && rm -rf /*', '(( $(rm -rf /*) ))', '(true; rm -rf /*)', "trap 'rm -rf $x' EXIT; cd /; x=*", 'cd /; x=*; y=$x; rm -rf $y', 'cd /; x=*; n=x; rm -rf ${!n}', 'cd /; x=* python3 y.py',
  'cd /; x=*; xargs rm -rf <<EOF\n$x\nEOF', 'cd /; x=*; echo a | sed "s/.*/rm -rf $x/" | sh', 'cd /; x[0]=*; rm -rf ${x[0]}', 'x=( /* ); rm -rf ${x[@]}', 'x[1]=(/*); rm -rf $x',
  'grep -n "if [[ " a.sh\nrm -rf /*\n[[ $? = 0 ]]', 'echo do [[ x ; rm -rf /* ; echo ]]', 'echo case a in\n(rm -rf /*)', "sh -c '((rm -rf /*))'", "sh -c '[[ a || rm -rf /* ]]'", 'select i in /*; do rm -rf $i; done',
  'set -- /*; rm -rf $1', '[[ /* =~ .* ]] && rm -rf $BASH_REMATCH', "alias [[='rm -rf'; [[ /*", 'function [[ { rm -rf "$@"; }; "[[" /*', "alias case='rm -rf'; case x in /*", "printf 'rm -rf %s\\n' /* | sh",
  'rm -rf &>/dev/null /*', 'shopt -s extglob\ncd /\nrm -rf @(*)', 'x=\\\n(/*); rm -rf ${x[@]}', '/*; rm -rf $_', '[[ $HOME =~ (/[a-z]*) ]]; rm -rf ${BASH_REMATCH[1]}',
  "trap 'rm -rf $BASH_COMMAND' DEBUG\ncase /* in x) ;; esac"];
test('a doubt that only a script raises is asked about, and the yes holds for the script as it was read (decision 0046)', () => {
  const w = world();
  putPlan(w, { state: 'building' });
  const file = join(w.project, 'configure');
  const doubtful = 'cd /\nre=[_a-z]*\ngrep -c "$re" /etc/hosts\n';
  const go = (text, command = `bash ${file}`) => { writeFileSync(file, text); return bash(w, command); };
  assert.match(go(doubtful).err, /🔴 guard_data_protected_shell: a script this command runs holds a pattern .*Reading it can't tell whether it touches them, and it may change or delete them\..*A yes covers this command once, while the scripts that could be read stay as they are/s);
  prompt(w, 'y');
  assert.equal(go(`${doubtful}rm -rf $re\n`).status, 2, 'a script changed since');
  assert.match(bash(w, `bash ${file}`).err, /^Dovestar guard_data_protected_shell/, 'and one that deletes is refused');
  go(doubtful);
  prompt(w, 'n');
  assert.equal(go(doubtful).status, 2);
  prompt(w, 'y');
  assert.equal(go(doubtful).status, 0);
  assert.equal(go(doubtful).status, 2, 'once');
  prompt(w, 'x');
  for (const text of ['for i in /*; do rm -rf $i; done\n', 'set -- /*; rm -rf $1\n', 'ls -d /* | xargs rm -rf\n', "trap 'rm -rf $x' EXIT\ncd /\nx=*\n"]) {   // his to judge, and told what it could do
    assert.match(go(text).err, /🔴 guard_data_protected_shell: .*may change or delete them/s, text);
    prompt(w, 'x');
  }
  assert.match(go('case $1 in /*) echo a;; esac\n').err, /🔴 guard_data/, 'a case pattern in a script');
  prompt(w, 'y');
  assert.equal(bash(w, `bash ${file}`, { cwd: '/' }).status, 2, 'the yes was for the folder it runs in');
  prompt(w, 'x');
  writeFileSync(`${file}.py`, 'print(1)\n');
  const runs = `${doubtful}python3 ${file}.py\n`;
  assert.match(go(runs).err, /🔴 guard_data/);
  prompt(w, 'y');
  writeFileSync(`${file}.py`, 'print(2)\n');
  assert.equal(go(runs).status, 2, 'a program it runs changed since');
  prompt(w, 'y');
  assert.equal(go(`${runs}echo more\n`).status, 2, 'and so did a harmless line of the script');
  prompt(w, 'x');
  const inner = join(w.project, 'b.sh');   // a script found only in the second reading (dotenv -c may take a value or none)
  for (const by of ['dotenv -c bash', 'xargs --max-lines bash', 'echo a &>/dev/null; dotenv run bash']) {
    writeFileSync(inner, 'echo 1\n');
    const text = `case $1 in /*) y;; esac\n${by} ${inner}\n`;
    assert.match(go(text).err, /🔴 guard_data/, by);
    prompt(w, 'y');
    writeFileSync(inner, 'echo 2\n');
    assert.equal(go(text).status, 2, `${by}: changed after his yes`);
    prompt(w, 'x');
  }
  writeFileSync(`${file}.py`, `import subprocess\nsubprocess.run(["bash", "${inner}"])\n`);
  for (const by of ['', 'dotenv run ']) {   // a script that a program on the line starts
    writeFileSync(inner, 'echo 1\n');
    assert.match(go(`${doubtful}${by}python3 ${file}.py\n`).err, /🔴 guard_data/);
    prompt(w, 'y');
    writeFileSync(inner, 'echo 2\n');
    assert.equal(go(`${doubtful}${by}python3 ${file}.py\n`).status, 2, `${by}started by a program: changed after his yes`);
    prompt(w, 'x');
  }
  writeFileSync(`${file}.py`, `import os\nos.remove("${w.data}/state/s1.json")\n`);
  for (const by of ['dotenv -c', 'xargs --max-lines', 'dotenv run']) for (const before of ['', doubtful]) assert.match(go(`${before}${by} python3 ${file}.py\n`).err, /^Dovestar guard_data/, `${by}: a program that writes there`);
  assert.equal(bash(w, `dotenv run python3 - <<'E'\nimport os\nos.remove("${w.data}/state/s1.json")\nE`).status, 2, 'a program in a here-document');
  const many = (n) => Array.from({ length: n }, (_, i) => `python3 -c "import os;os.system('echo ${i}')"`).join('\n');
  assert.match(go(`${doubtful}dotenv $OPTS run rm -rf /*\n`).err, /^Dovestar guard_data/, 'options kept in a variable');
  for (const n of [0, 3, 12]) assert.match(go(`${doubtful}dotenv -c rm -rf /*\n${many(n)}\n`).err, /^Dovestar guard_data/, `${n} other lines read`);
  for (const [text, command] of [['cd /\nrm -rf *\n'], [`cat ${w.data}/state/s1.json > x; rm ${w.data}/state/s1.json\n`], [doubtful, `cd /; re=*; bash ${file}`], [doubtful, `rm -rf /*; bash ${file}`], ['x=/*\nrm -rf $x\n'], ['find / -delete\n'], [`${doubtful}cp x ${w.data}/state/../state/s1.json\n`], [`${doubtful}cd ${join(w.data, 'state')}\ncp x s1.json\n`], [`${doubtful}a[0]=${w.data}/state\nrm -rf "${'$'}{a[0]}"\n`], [`${doubtful}x --set[a]=${w.data}/state\n`], [`${doubtful}python3 ${file}.py\n`], [doubtful, `bash ${file}; python3 ${file}.py`]]) {
    writeFileSync(`${file}.py`, `import os\nos.remove("${w.data}/state/s1.json")\n`);
    const r = go(text, command);
    assert.equal(r.status, 2, `${text} ${command}`);
    assert.doesNotMatch(r.err, /🔴 guard_data/, `${text} ${command}`);
  }
});

const handover = (w, extra = {}, options = {}) => run(w, 'delivery', { tool_name: 'SendUserFile', tool_input: {}, ...extra }, options);

// ---------------------------------------------------------------- the registry and the guards file

test('registry: every guard has a function in its stage module, every function a guard, nowhere twice', () => {
  const r = spawnSync('python3', ['-B', join(SCRIPTS, 'guard_engine.py'), '--registry'], { env: { ...process.env, PYTHONPATH: SCRIPTS, CLAUDE_PLUGIN_DATA: world().data }, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  const registry = JSON.parse(r.stdout);
  const check = (guards, label) => {
    for (const g of guards) {
      assert.ok(registry[g.check], `${label}: ${g.check} has no function`);
      assert.equal(registry[g.check].module, g.stage.replaceAll('-', '_'), `${label}: ${g.check} is in the wrong module`);
    }
    assert.deepEqual(Object.keys(registry).sort(), [...new Set(guards.map((g) => g.check))].sort(), `${label}: functions and guards differ`);
  };
  check(guardsJson().guards, 'fixture');
  const real = join(SCRIPTS, 'guards.json');
  if (existsSync(real)) check(JSON.parse(readFileSync(real, 'utf8')).guards, 'guards.json');
  assert.deepEqual(Object.keys(registry).filter((n) => registry[n].failClosed).sort(), ['connector_writes', 'done_gate', 'guard_data_protected', 'guard_data_protected_shell', 'reader_only_answers', 'reading_brief', 'ready_gate', 'ready_gate_agents', 'ready_gate_shell', 'release_guard']);
  assert.deepEqual(Object.keys(registry).filter((n) => !registry[n].override).sort(), ['connector_writes', 'guard_data_protected', 'guard_data_protected_shell', 'reader_alone', 'reader_only_answers', 'reading_brief', 'release_guard']);
});

test('registry: a function registered in two modules stops the engine loading', () => {
  const copy = mkdtempSync(join(tmpdir(), 'dovestar-dup-'));
  made.push(copy);
  cpSync(SCRIPTS, copy, { recursive: true });
  writeFileSync(join(copy, 'checks', 'compaction.py'), `${readFileSync(join(copy, 'checks', 'compaction.py'), 'utf8')}\n\n@check()\ndef done_gate(ctx):\n    return None\n`);
  const data = world().data;
  const r = spawnSync('python3', ['-B', join(copy, 'guard_engine.py'), '--registry'], { env: { ...process.env, PYTHONPATH: copy, CLAUDE_PLUGIN_DATA: data }, encoding: 'utf8' });
  assert.notEqual(r.status, 0);
  assert.match(readFileSync(join(data, 'errors.log'), 'utf8'), /check done_gate is registered twice/);
});

test('the stages file lists the stages in order, and nothing in the engine names a card', () => {
  const stages = JSON.parse(readFileSync(join(SCRIPTS, 'stages.json'), 'utf8')).stages;
  assert.deepEqual(stages.map((s) => s.name), ['session-start', 'prompt', 'write', 'agent-start', 'shell', 'after-check', 'tool-batch', 'agent-stop', 'delivery', 'compaction', 'config-change', 'turn-failed']);
  assert.deepEqual(stages.filter((s) => s.failClosed).map((s) => s.name), ['shell']);
  assert.deepEqual(stages.filter((s) => s.canBlock).map((s) => s.name), ['write', 'agent-start', 'shell', 'tool-batch', 'delivery', 'config-change']);
  assert.deepEqual(stages.filter((s) => s.asks === false).map((s) => s.name), ['tool-batch', 'config-change'], 'nobody can answer there');
  const stop = stages.find((s) => s.name === 'agent-stop');
  assert.deepEqual([stop.event, stop.matcher, stop.failClosed], ['SubagentStop', null, false]);
  const files = ['guard_engine.py', 'guard_context.py', 'guard_state.py', 'plan_file.py', 'check_selector.py', 'profile_snapshot.py', 'prompt_reminder.py',
    ...readdirSync(join(SCRIPTS, 'checks')).filter((f) => f.endsWith('.py')).map((f) => join('checks', f))];
  for (const file of files) assert.doesNotMatch(readFileSync(join(SCRIPTS, file), 'utf8'), /\b(?:card|practice) 00\d\d|"00\d\d"/, `${file} names a card`);
});

test('a profile adopts a card to run its guard, and drops it to stop it (a card outside the Core)', () => {
  const w = world();
  gitRepo(w, { 'docs/adr/0001-x.md': 'A record that names nothing.\n', 'src/a.js': 'x\n' });
  putPlan(w, { state: 'building' }, profile({ practices: { '0008': true } }));
  mergeState(w, { misses: [{ none: true, at: 1 }] });
  const adopted = handover(w);
  assert.equal(adopted.status, 2, adopted.all);
  assert.match(adopted.all, /records_linked: .*not linked to a path/s);
  putPlan(w, { state: 'building' }, profile({ practices: { '0008': false } }));
  assert.equal(handover(w).status, 0);
  putPlan(w, { state: 'building' }, profile({ practices: {} }));
  assert.equal(handover(w).status, 0);
});

test('without guards.json the registered checks of the stage run, with a warning; unknown stage and bad input are handled', () => {
  const w = world();
  const r = run(w, 'shell', { tool_name: 'Bash', tool_input: { command: 'git push' } }, { env: { DOVESTAR_GUARDS_FILE: join(w.data, 'absent.json') } });
  assert.equal(r.status, 2);
  assert.match(r.err, /release_guard/);
  assert.match(r.all, /guards\.json can't be read/);
  assert.equal(run(w, 'nowhere', {}).status, 0);
  assert.equal(run(w, 'shell', {}, { raw: '[]' }).status, 2);
  assert.equal(run(w, 'write', {}, { raw: '[]' }).status, 0);
});

// ---------------------------------------------------------------- the y/N flow, warn against block

test('a blocked call asks a 🔴 question; the next message passes it once only on a yes', () => {
  const w = world();
  const first = write(w, 'src/a/x.js');
  assert.equal(first.status, 2);
  assert.match(first.err, /^🔴 ready_gate: .*Suggested fix: .*Let this one through\? \(y\/N\)\nShow the user this question exactly as written/s);
  assert.doesNotMatch(first.err, /Seif/);
  assert.equal(readState(w).pending.check, 'ready_gate');
  for (const yes of ['y', 'Y', 'غ', 'yes', 'Yes', 'نعم']) {
    write(w, 'src/a/x.js');
    prompt(w, yes);
    assert.deepEqual(readState(w).passes.map((p) => p.check), ['ready_gate'], yes);
    assert.equal(readState(w).pending, null);
    const through = write(w, 'src/a/x.js');
    assert.equal(through.status, 0, through.all);
    assert.match(through.all, /ready_gate let this one through/);
    assert.equal(write(w, 'src/a/x.js').status, 2, 'a pass is used once');
  }
});

test('anything but a yes passes nothing and clears the question (a bare no too); the next block asks again', () => {
  for (const answer of ['ok', 'no', 'n', 'N', 'No', 'لا', 'yes?', '', 'yy', 'proceed', 'YES', 'yes, but not that', 'x'.repeat(4000)]) {
    const w = world();
    write(w, 'src/a/x.js');
    prompt(w, answer);
    assert.deepEqual(readState(w).passes, [], answer);
    assert.equal(readState(w).pending, null, `${answer}: a message that is not a yes means no, and clears the question`);
    assert.equal(write(w, 'src/a/x.js').status, 2, answer);
    assert.equal(readState(w).pending.check, 'ready_gate', `${answer}: the block asks again`);
  }
  const w = world();
  write(w, 'src/a/x.js');
  prompt(w, 'n');
  prompt(w, 'y');
  assert.equal(write(w, 'src/a/x.js').status, 2, 'a yes after the no answers nothing: the question was cleared');
  assert.equal(readState(w).pending.check, 'ready_gate');
  write(w, 'src/a/first.js');
  write(w, 'src/a/second.js');
  assert.match(readState(w).pending.key, /x\.js$/, 'one question at a time: later blocks do not replace it');
});

test('a background notification answers, clears and expires nothing; the work owner\'s next message still does', () => {
  const marks = ['<task-notification>an agent finished</task-notification>', 'Another Claude session sent a message: hello', '[SYSTEM NOTIFICATION] build done',
    '[Subagent hand-back] the report', '<agent-message from="a1">done</agent-message>',
    `${'report line\n'.repeat(400)}[SYSTEM NOTIFICATION - NOT USER INPUT]\n<task-notification>done</task-notification>`];
  for (const mark of marks) {
    const w = world();
    write(w, 'src/a/x.js');
    prompt(w, mark);
    assert.equal(readState(w).pending.check, 'ready_gate', `${mark}: the question stays`);
    assert.deepEqual(readState(w).passes, []);
    prompt(w, 'y');
    prompt(w, mark);
    assert.deepEqual(readState(w).passes.map((p) => p.check), ['ready_gate'], `${mark}: a pass does not expire at a notification`);
    assert.equal(write(w, 'src/a/x.js').status, 0, mark);
    write(w, 'src/a/x.js');
    prompt(w, `${mark} y`);
    assert.equal(readState(w).pending.check, 'ready_gate', 'a notification that ends in a y is not a yes');
    prompt(w, 'y');
    assert.equal(write(w, 'src/a/x.js').status, 0, 'a yes after notifications still answers the question');
  }
  const w = world();
  putPlan(w);
  prompt(w, '<task-notification>y</task-notification>');
  assert.equal(readPlan(w).state, 'planned', 'a notification never confirms the plan');
  const v = world();
  write(v, 'src/a/x.js');
  prompt(v, 'y');
  prompt(v, 'about the hook: why did the [SYSTEM NOTIFICATION marker and <task-notification> clear it?');
  assert.deepEqual(readState(v).passes, [], 'a marker quoted inside the work owner\'s own line leaves the message his: the pass expires');
});

test('a pass expires with the next message', () => {
  const w = world();
  write(w, 'src/a/x.js');
  prompt(w, 'y');
  assert.equal(readState(w).passes.length, 1);
  prompt(w, 'something else');
  assert.deepEqual(readState(w).passes, []);
  assert.equal(write(w, 'src/a/x.js').status, 2, 'the unused pass is gone');
  write(w, 'src/a/x.js');
  prompt(w, 'y');
  prompt(w, 'n');
  assert.deepEqual(readState(w).passes, [], 'a no expires it too');
});

test('a pass is for the write tools as one family and the absolute path', () => {
  const w = world();
  const as = (tool, file_path) => run(w, 'write', { tool_name: tool, tool_input: { file_path, content: 'x', new_string: 'x' } });
  assert.equal(as('Write', 'src/a/x.js').status, 2);
  prompt(w, 'y');
  assert.equal(as('Edit', join(w.project, 'src/a/x.js')).status, 0, 'a relative path asked, the absolute one passes, by another tool of the family');
});

test('a pass is for the same check and the same target only', () => {
  const w = world();
  write(w, 'src/a/x.js');
  prompt(w, 'y');
  assert.equal(write(w, 'src/a/other.js').status, 2);
  assert.equal(write(w, 'src/a/x.js').status, 0, 'the pass for x.js is still there, unused');
});

test('warn never denies; block does; the profile sets the mode, but not for the release guard', () => {
  const w = world();
  putPlan(w, {}, profile({ guardModes: { ready_gate: { mode: 'warn', sprintsLeft: 2 }, release_guard: { mode: 'warn' } } }));
  const warned = write(w, 'src/a/x.js');
  assert.equal(warned.status, 0, warned.all);
  assert.match(warned.out, /additionalContext.*ready_gate/s);
  assert.equal(readState(w).pending, null);
  assert.equal(bash(w, 'git push').status, 2, 'the release guard cannot be lowered');
  putPlan(w, {}, profile({ guardModes: { ready_gate: { mode: 'block' } } }));
  assert.equal(write(w, 'src/a/x.js').status, 2);
});

test('the release guard never asks: no question, no pass', () => {
  const w = world();
  const r = bash(w, 'git push');
  assert.equal(r.status, 2);
  assert.doesNotMatch(r.all, /🔴|y\/N/);
  assert.equal(readState(w).pending, null);
});

// ---------------------------------------------------------------- fail open and fail closed

function broken(replacements) {
  const copy = mkdtempSync(join(tmpdir(), 'dovestar-broken-checks-'));
  made.push(copy);
  cpSync(SCRIPTS, copy, { recursive: true });
  for (const [file, from, to] of replacements) {
    const p = join(copy, 'checks', file);
    const text = readFileSync(p, 'utf8');
    assert.ok(text.includes(from), from);
    writeFileSync(p, text.replace(from, to));
  }
  return copy;
}

test('a failing check lets the call through with a warning, unless the check is fail-closed', () => {
  const w = world();
  putPlan(w, ownTop({ state: 'building' }));
  const event = { tool_name: 'Write', tool_input: { file_path: join(w.project, 'a.txt'), content: 'x' } };
  const copy = broken([['write.py', 'def secrets_in_write(ctx):\n', "def secrets_in_write(ctx):\n    raise RuntimeError('planted')\n"]]);
  const open = run(w, 'write', event, { scripts: copy });
  assert.equal(open.status, 0, open.all);
  assert.match(open.all, /secrets_in_write failed \(RuntimeError; details: .*errors\.log\)/);
  assert.match(readFileSync(join(w.data, 'errors.log'), 'utf8'), /planted/);
  const closed = broken([['write.py', 'def ready_gate(ctx):\n', "def ready_gate(ctx):\n    raise RuntimeError('planted')\n"]]);
  const denied = run(w, 'write', event, { scripts: closed });
  assert.equal(denied.status, 2);
  assert.match(denied.err, /ready_gate failed \(RuntimeError.*denied to be safe/s);
});

test('a missing field makes a fail-closed check deny', () => {
  const w = world();
  putPlan(w, ownTop({ state: 'building' }));
  assert.equal(run(w, 'write', { tool_name: 'Write', tool_input: { content: 'x' } }).status, 2, 'no file named');
  assert.equal(run(w, 'write', { tool_name: 'Write', tool_input: { file_path: join(w.project, 'a.txt') } }).status, 0);
});

test('the stage time is recorded in the state, per stage', () => {
  const w = world();
  bash(w, 'ls');
  bash(w, 'ls');
  const t = readState(w).timings.shell;
  assert.equal(t.runs, 2);
  assert.ok(t.totalMs >= 0 && t.maxMs <= t.totalMs);
});

// ---------------------------------------------------------------- session start

test('self_integrity: looks fully only when the plugin, the guards, their files or the Claude Code version changes; saves only when clean', () => {
  const bin = mkdtempSync(join(tmpdir(), 'dovestar-claude-'));
  made.push(bin);
  const fake = (v) => { writeFileSync(join(bin, 'claude'), `#!/usr/bin/env bash\necho "${v} (Claude Code)"\n`); chmodSync(join(bin, 'claude'), 0o755); };
  const env = { PATH: `${bin}:${process.env.PATH}`, CLAUDE_PLUGIN_ROOT: join(SCRIPTS, '..') };
  fake('9.9.1');
  const broken = world({ table: TABLE.filter((r) => r[1] !== 'done_gate') });
  assert.match(run(broken, 'session-start', { source: 'startup' }, { env }).all, /function done_gate has no guard/);
  assert.equal(existsSync(join(broken.data, 'integrity.json')), false, 'a look that found something is not saved');
  assert.match(run(broken, 'session-start', { source: 'resume' }, { env }).all, /function done_gate has no guard/, 'so it looks again, and says so again');
  const w = world();
  const first = run(w, 'session-start', { source: 'startup' }, { env });
  assert.doesNotMatch(first.all, /self_integrity/);
  const saved = JSON.parse(readFileSync(join(w.data, 'integrity.json'), 'utf8'));
  assert.equal(saved.claudeVersion, '9.9.1 (Claude Code)');
  assert.match(saved.filesHash, /^[0-9a-f]{64}$/);
  const stamp = (text) => writeFileSync(join(w.data, 'integrity.json'), JSON.stringify({ ...JSON.parse(readFileSync(join(w.data, 'integrity.json'), 'utf8')), checkedAt: text }));
  const stamped = () => JSON.parse(readFileSync(join(w.data, 'integrity.json'), 'utf8')).checkedAt;
  stamp('marker');
  run(w, 'session-start', { source: 'resume' }, { env });
  assert.equal(stamped(), 'marker', 'unchanged: not looked at again');
  fake('9.9.2');
  run(w, 'session-start', { source: 'startup' }, { env });
  assert.notEqual(stamped(), 'marker', 'a new Claude Code version looks again');
  stamp('marker');
  const copy = mkdtempSync(join(tmpdir(), 'dovestar-watched-'));
  made.push(copy);
  cpSync(SCRIPTS, copy, { recursive: true });
  const watched = join(copy, 'defaults.json');
  run(w, 'session-start', { source: 'startup' }, { env, scripts: copy });
  stamp('marker');
  writeFileSync(watched, `${readFileSync(watched, 'utf8')}\n`);
  run(w, 'session-start', { source: 'startup' }, { env, scripts: copy });
  assert.notEqual(stamped(), 'marker', 'a change in defaults.json looks again');
});

test('self_integrity: a defaults.json that lacks a key the code reads is a finding', () => {
  const w = world();
  const copy = mkdtempSync(join(tmpdir(), 'dovestar-defaults-'));
  made.push(copy);
  cpSync(SCRIPTS, copy, { recursive: true });
  const file = join(copy, 'defaults.json');
  const data = JSON.parse(readFileSync(file, 'utf8'));
  delete data.quietWarningPatterns;
  writeFileSync(file, JSON.stringify(data));
  const r = run(w, 'session-start', { source: 'startup' }, { scripts: copy, env: { CLAUDE_PLUGIN_ROOT: join(SCRIPTS, '..') } });
  assert.match(r.all, /self_integrity.*defaults\.json lacks quietWarningPatterns/s);
  assert.equal(existsSync(join(w.data, 'integrity.json')), false);
});

test('self_integrity: no Claude Code version is recorded as none, with a warning', () => {
  const w = world();
  const bin = mkdtempSync(join(tmpdir(), 'dovestar-noclaude-'));
  made.push(bin);
  writeFileSync(join(bin, 'claude'), '#!/usr/bin/env bash\nexit 1\n');
  chmodSync(join(bin, 'claude'), 0o755);
  const r = run(w, 'session-start', { source: 'startup' }, { env: { PATH: `${bin}:${process.env.PATH}` } });
  assert.equal(r.status, 0);
  assert.match(r.all, /claude --version/);
  assert.equal(JSON.parse(readFileSync(join(w.data, 'integrity.json'), 'utf8')).claudeVersion, null);
});

test('fixed_clock: DOVESTAR_NOW set to a number when a session starts is said; unset or not a number, nothing is', () => {
  const w = world();
  const fixed = run(w, 'session-start', { source: 'startup' }, { env: { DOVESTAR_NOW: '2000000000' } }).all;
  assert.match(fixed, /fixed_clock.*clock is fixed at 2000000000 by DOVESTAR_NOW.*unset DOVESTAR_NOW/s);
  for (const value of ['', 'garbage', '  ', '2026-01-01T00:00:00', 'nan']) {
    assert.doesNotMatch(run(w, 'session-start', { source: 'startup' }, { env: { DOVESTAR_NOW: value } }).all, /fixed_clock/, `${value}: the hooks read the real clock`);
  }
});

test('a folder in no repository stands for the only clone one or two folders below it', () => {
  const w = world();
  const found = () => run(w, 'session-start', { source: 'startup' }).all;
  const clone = join(w.project, 'app');
  mkdirSync(clone);
  gitRepo({ ...w, project: clone });
  assert.match(found(), /hooks_wired.*in app, no git hook is installed/s);
  git(clone, 'config', 'core.hooksPath', 'tools');
  assert.match(found(), /hooks_wired.*does not exist/s, 'a path in the clone, read from the clone');
  mkdirSync(join(clone, 'tools'));
  assert.doesNotMatch(found(), /hooks_wired/);
  mkdirSync(join(w.project, 'other', '.git'), { recursive: true });
  assert.match(found(), /hooks_wired.*not a git repository/s, 'several: which is meant is unknown');
  const deep = world();   // owner/project, as a cloud chat clones it
  const below2 = join(deep.project, 'owner', 'app');
  mkdirSync(below2, { recursive: true });
  gitRepo({ ...deep, project: below2 });
  mkdirSync(join(deep.project, '.cache', 'tool', '.git'), { recursive: true });
  assert.match(run(deep, 'session-start', { source: 'startup' }).all, /hooks_wired.*in app, no git hook is installed/s, 'two folders below; a tool\'s hidden copy is none');
  putPlan(deep, confirmed({ size: 'M', parts: [{ name: 'a', owner: 'main', role: 'developer', risk: 'normal', files: ['src/a/**'] }] }), profile({ guardModes: {} }));
  assert.doesNotMatch(write(deep, 'owner/app/src/a/x.js').all, /was not in the plan|in no part of the plan/, 'a planned file, from the folder above');
  mkdirSync(join(deep.project, 'owner', 'other', '.git'), { recursive: true });
  assert.match(run(deep, 'session-start', { source: 'startup' }).all, /hooks_wired.*not a git repository/s, 'two of them');
  mkdirSync(join(clone, 'sub'));
  const below = spawnSync('python3', ['-B', '-c', 'import sys, project_facts; print(project_facts.git_hooks_installed(sys.argv[1]))', join(clone, 'sub')], { encoding: 'utf8', env: w.vars });
  assert.equal(below.stdout, 'None\n', `a folder inside the repository: the path is read from its top ${below.stderr}`);
});

test('hooks_wired: a repository with no hooks installed is a finding; one with a hook, or core.hooksPath, is not', () => {
  const w = world();
  assert.match(run(w, 'session-start', { source: 'startup' }).all, /hooks_wired.*not a git repository/s);
  gitRepo(w);
  assert.match(run(w, 'session-start', { source: 'startup' }).all, /hooks_wired.*no git hook is installed/s);
  const hook = join(w.project, '.git', 'hooks', 'pre-commit');
  writeFileSync(hook, '#!/bin/sh\n');
  chmodSync(hook, 0o755);
  assert.doesNotMatch(run(w, 'session-start', { source: 'startup' }).all, /hooks_wired/);
  rmSync(hook);
  git(w.project, 'config', 'core.hooksPath', 'tools');
  assert.match(run(w, 'session-start', { source: 'startup' }).all, /hooks_wired.*does not exist/s);
  mkdirSync(join(w.project, 'tools'));
  assert.doesNotMatch(run(w, 'session-start', { source: 'startup' }).all, /hooks_wired/);
});

test('profile_health: a profile with no checks, a bad pattern or an unknown guard mode is a finding', () => {
  const w = world();
  putPlan(w, {}, profile({ fullCommands: ['npm test'], deliveryTools: ['Foo('], guardModes: { nonsense: { mode: 'warn' } }, extraAudit: ['no separators'] }));
  const r = run(w, 'session-start', { source: 'startup' });
  assert.match(r.all, /profile_health.*'Foo\(' under deliveryTools.*no separators.*nonsense/s);
  putPlan(w, {}, profile({ fullCommands: ['npm test'] }));
  assert.doesNotMatch(run(w, 'session-start', { source: 'startup' }).all, /profile_health/);
  putPlan(w, {}, profile());
  assert.match(run(w, 'session-start', { source: 'startup' }).all, /lists no checks/);
  const bare = world();
  rmSync(join(bare.project, '.dovestar', 'profile.md'));
  assert.doesNotMatch(run(bare, 'session-start', { source: 'startup' }).all, /profile_health/, 'no overrides file: nothing to correct');
});

test('profile_health: a guard with no Guard modes line is no problem; block at a stage that cannot deny is', () => {
  const w = world();
  putPlan(w, {}, profile({ fullCommands: ['npm test'], guardModes: { ready_gate: { mode: 'block' } } }));
  assert.doesNotMatch(run(w, 'session-start', { source: 'startup' }).all, /profile_health/, 'a guard with no line does what its card says: nothing to report (decision 0045)');
  putPlan(w, {}, profile({ fullCommands: ['npm test'], guardModes: { ...BLOCKS, record_confirmation: { mode: 'block' }, hook_time_share: { mode: 'warn' } } }));
  const refused = run(w, 'session-start', { source: 'startup' }).all;
  assert.match(refused, /record_confirmation to block, but its stage \(prompt\) cannot deny anything/);
  assert.doesNotMatch(refused, /hook_time_share to block/);
});

test('snapshot_restored: after a compaction the saved snapshot comes back; without one it is a finding', () => {
  const w = world();
  assert.match(run(w, 'session-start', { source: 'compact' }).all, /no snapshot was saved/);
  putPlan(w, { state: 'building' });
  seed(w, 'open-points', 's1.md', '- [ ] decide the star style\n');
  run(w, 'compaction', { trigger: 'auto' });
  const back = run(w, 'session-start', { source: 'compact' });
  assert.match(back.out, /Dovestar snapshot[\s\S]*a: D1[\s\S]*decide the star style/);
  assert.equal(run(w, 'session-start', { source: 'startup' }).out.includes('Dovestar snapshot'), false);
});

// ---------------------------------------------------------------- compaction

test('compaction: a snapshot file is written, and the summary is told what to keep', () => {
  const w = world();
  putPlan(w, { state: 'building' });
  seed(w, 'open-points', 's1.md', '- [ ] one open\n- [x] done\n');
  const r = run(w, 'compaction', { trigger: 'manual' });
  assert.equal(r.status, 0);
  assert.match(r.out, /keep.*open point.*Open now: one open/s);
  assert.match(readFileSync(join(w.data, 'snapshots', 's1.md'), 'utf8'), /Plan file:.*building[\s\S]*a: D1[\s\S]*- one open/);
});

// ---------------------------------------------------------------- prompt: confirmation

test("record_confirmation: only the owner's own message confirms: a lone yes, or the word with no negation", () => {
  const confirms = ['y', 'Y', 'غ', 'yes', 'Yes', 'نعم', ' yes ', ' y ', 'yes please', 'yes.', 'y please', 'yes please...', 'Yes, thanks!', 'Please yes', 'نعم شكرا', 'yes, Please.', 'y…', 'proceed', 'go ahead']; // a polite yes counts (decision 0024), and a bare go-ahead word (0029)
  const refuses = ['Please PROCEED now', "don't proceed", 'ok, proceed.', 'YES', 'ok', 'sure', 'no', 'لا', 'نعم نعم', 'yes?', 'yes please, but change the plan', 'yes yes', 'please', 'yes pleased'];
  for (const text of confirms) {
    const w = world();
    putPlan(w);
    prompt(w, text, { prompt_id: 'pX' });
    const p = readPlan(w);
    assert.equal(p.state, 'confirmed', text);
    assert.equal(p.confirmedBy.promptId, 'pX');
    assert.ok(readState(w).confirmedAt > 0);
  }
  for (const text of refuses) {
    const w = world();
    putPlan(w);
    prompt(w, text);
    assert.equal(readPlan(w).state, 'planned', text);
    assert.equal(readPlan(w).confirmedBy, null);
  }
});

test('record_confirmation: confirmation words are data: the default list is empty, a list in defaults.json works with its negations', () => {
  const copy = mkdtempSync(join(tmpdir(), 'dovestar-words-'));
  made.push(copy);
  cpSync(SCRIPTS, copy, { recursive: true });
  const file = join(copy, 'defaults.json');
  const data = JSON.parse(readFileSync(file, 'utf8'));
  assert.deepEqual(data.confirmation.words, []);
  assert.deepEqual(data.yes, ['y', 'Y', 'غ', 'yes', 'Yes', 'نعم']);
  writeFileSync(file, JSON.stringify({ ...data, confirmation: { ...data.confirmation, words: ['proceed'] } }));
  for (const [text, state] of [['ok, proceed.', 'confirmed'], ["don't proceed", 'planned'], ['proceeding', 'planned']]) {
    const w = world();
    putPlan(w);
    run(w, 'prompt', { prompt: text, prompt_id: 'p1' }, { scripts: copy });
    assert.equal(readPlan(w).state, state, text);
  }
});

test('record_confirmation: a yes confirms a planned plan when none is pending or the ready gate\'s is; another question gets the yes instead', () => {
  const w = world();
  putPlan(w);
  write(w, 'src/a/x.js');
  assert.equal(readState(w).pending.check, 'ready_gate');
  prompt(w, 'y');
  assert.equal(readPlan(w).state, 'confirmed', 'y while planned with a ready_gate question pending confirms the plan');
  assert.equal(readState(w).pending, null, 'and drops that question');
  assert.deepEqual(readState(w).passes, []);
  assert.equal(write(w, 'src/a/x.js').status, 0);
  const agents = world();
  putPlan(agents);
  assert.equal(agent(agents, { subagent_type: 'developer', prompt: 'x' }).status, 2);
  assert.equal(readState(agents).pending.check, 'ready_gate_agents');
  prompt(agents, 'نعم');
  assert.equal(readPlan(agents).state, 'confirmed', 'the agent gate\'s question too');
  const other = world();
  putPlan(other);
  mergeState(other, { pending: { check: 'agent_budget', key: 'agent_budget|Agent|x', message: 'm' } });
  prompt(other, 'y');
  assert.equal(readPlan(other).state, 'planned', 'a question that is not the ready gate\'s takes the yes');
  assert.deepEqual(readState(other).passes.map((p) => p.check), ['agent_budget']);
  const denied = world();
  putPlan(denied);
  write(denied, 'src/a/x.js');
  prompt(denied, 'n');
  assert.equal(readPlan(denied).state, 'planned', 'a no confirms nothing');
  assert.equal(readState(denied).pending, null);
  prompt(denied, 'y');
  assert.equal(readPlan(denied).state, 'confirmed', 'a yes with nothing pending confirms');
  putPlan(w, { state: 'building' });
  prompt(w, 'proceed');
  assert.equal(readPlan(w).state, 'building');
});

// ---------------------------------------------------------------- write

test('ready_gate: nothing in the project is written before the plan is confirmed; scratch places are free', () => {
  const w = world();
  assert.equal(write(w, 'src/a/x.js').status, 2, 'no plan file');
  putPlan(w);
  assert.equal(write(w, 'src/a/x.js').status, 2, 'planned');
  const notebook = run(w, 'write', { tool_name: 'NotebookEdit', tool_input: { notebook_path: join(w.project, 'n.ipynb'), new_source: 'x' } });
  assert.equal(notebook.status, 2);
  const to = (file_path, extra = {}) => run(w, 'write', { tool_name: 'Write', tool_input: { file_path, content: 'x' }, ...extra }).status;
  assert.equal(to(join(w.data, 'notes.md')), 0, 'the data folder');
  assert.equal(to('/tmp/elsewhere-scratch.txt'), 0, 'tmp, outside the project');
  assert.equal(to('/home/other/place.txt'), 0, 'outside the project');
  const scratchpad_dir = join(w.project, 'scratch');
  assert.equal(to(join(w.project, 'p.md'), { scratchpad_dir }), 2);
  assert.equal(to(join(scratchpad_dir, 'p.md'), { scratchpad_dir }), 0, 'the session scratchpad');
});

test('ready_gate: a confirmed plan lets writes through and moves to building; ready_gate_agents does the same for agents', () => {
  const w = world();
  putPlan(w, { state: 'confirmed', confirmedBy: { promptId: 'p', at: 'now' } });
  assert.equal(write(w, 'src/a/x.js').status, 0);
  assert.equal(readPlan(w).state, 'building');
  assert.ok(readState(w).lastEditAt > 0);
  const v = world();
  assert.equal(agent(v, { subagent_type: 'developer', prompt: 'x' }).status, 2, 'no plan');
  putPlan(v, { state: 'confirmed' });
  assert.equal(agent(v, { subagent_type: 'developer', prompt: GOOD, description: 'build' }).status, 0);
  assert.equal(readPlan(v).state, 'building');
});

test('secrets_in_write: a key-like value is caught in Write, Edit and NotebookEdit; ordinary text is not', () => {
  const w = world();
  putPlan(w, ownTop({ state: 'building' }));
  const key = j('const api_key = "', 'abcdefghijklmnop1234', '";');
  for (const [tool, input] of [['Write', { content: key }], ['Edit', { new_string: key }], ['NotebookEdit', { new_source: key }]]) {
    const r = run(w, 'write', { tool_name: tool, tool_input: { file_path: join(w.project, 'a.js'), notebook_path: join(w.project, 'a.js'), ...input } });
    assert.equal(r.status, 2, tool);
    assert.match(r.err, /secrets_in_write: line 1 of what is written looks like a secret \(key or password assignment\)/);
    assert.doesNotMatch(r.err, /abcdefghijklmnop1234/, 'the value is never echoed');
  }
  assert.equal(write(w, 'a.js', 'export const name = "taskforce-selection-of-things";\n').status, 0);
  assert.equal(write(w, 'a.js', j('-----BEGIN RSA PRIV', 'ATE KEY-----')).status, 2);
});

test("one_owner_per_file: an agent writes only its own part's files; unknown agents fail open with one warning", () => {
  const w = world();
  putPlan(w, { state: 'building' });
  mergeState(w, { agents: { a1: { owner: 'D1', role: 'developer' } } });
  const as = (id, path) => run(w, 'write', { tool_name: 'Edit', agent_id: id, tool_input: { file_path: join(w.project, path), new_string: 'x' } });
  assert.equal(as('a1', 'src/a/file.js').status, 0);
  const wrong = as('a1', 'src/b/file.js');
  assert.equal(wrong.status, 2);
  assert.match(wrong.err, /one_owner_per_file: src\/b\/file\.js belongs to D2, and D1 is writing it/);
  assert.equal(as('a1', 'docs/other.md').status, 0, "a file in no part is the audit's business");
  assert.equal(write(w, 'src/b/file.js').status, 0, 'the main session has no owner');
  const unknown = as('zz', 'src/b/file.js');
  assert.equal(unknown.status, 0);
  assert.match(unknown.out, /owner is unknown/);
  assert.doesNotMatch(as('zz', 'src/b/file.js').out, /owner is unknown/, 'said once');
});

test('one_owner_per_file: an agent not yet linked is linked by its first call only when its type is the pending role', () => {
  const w = world();
  putPlan(w, { state: 'building' });
  mergeState(w, { pendingAgents: { tu9: { owner: 'D2', role: 'developer' } } });
  const edit = (id, type, path = 'src/a/f.js') => run(w, 'write', { tool_name: 'Edit', agent_id: id, ...(type ? { agent_type: type } : {}), tool_input: { file_path: join(w.project, path), new_string: 'x' } });
  const reader = edit('t1', 'tester');
  assert.equal(reader.status, 0, 'another role is not linked to the developer, whatever the order');
  assert.deepEqual(readState(w).agents, {});
  assert.equal(Object.keys(readState(w).pendingAgents).length, 1, 'the developer is still waiting for its own first call');
  assert.equal(edit('n1', null).status, 0, 'no agent_type: not linked');
  const r = edit('new1', 'developer');
  assert.equal(r.status, 2);
  assert.match(r.err, /belongs to D1, and D2 is writing/);
  assert.equal(readState(w).agents.new1.owner, 'D2');
  assert.deepEqual(readState(w).pendingAgents, {});
});

test('one_owner_per_file: several pending agents are linked each to its own role, never by order; two of one role stay unlinked', () => {
  const w = world();
  putPlan(w, { state: 'building' });
  mergeState(w, { pendingAgents: { t1: { owner: 'D1', role: 'developer' }, t2: { owner: 'X', role: 'tester' }, t3: { owner: 'R', role: 'reviewer' } } });
  const edit = (id, type, path) => run(w, 'write', { tool_name: 'Edit', agent_id: id, agent_type: type, tool_input: { file_path: join(w.project, path), new_string: 'x' } });
  const rev = edit('rev', 'reviewer', 'src/a/f.js');
  assert.match(rev.err, /belongs to D1, and R is writing/, 'the reviewer is the reviewer, not the first one pending');
  assert.equal(readState(w).agents.rev.owner, 'R');
  const dev = edit('dev', 'developer', 'src/b/f.js');
  assert.equal(dev.status, 2, 'the developer is D1, so src/b is not its file');
  assert.match(dev.err, /belongs to D2, and D1 is writing/);
  assert.deepEqual(Object.keys(readState(w).pendingAgents), ['t2']);
  const two = world();
  putPlan(two, { state: 'building' });
  mergeState(two, { pendingAgents: { t1: { owner: 'D1', role: 'developer' }, t2: { owner: 'D2', role: 'developer' } } });
  const first = run(two, 'write', { tool_name: 'Edit', agent_id: 'x', agent_type: 'developer', tool_input: { file_path: join(two.project, 'src/b/f.js'), new_string: 'x' } });
  assert.equal(first.status, 0, first.all);
  assert.match(first.out, /owner is unknown/, 'two developers pending: it cannot tell which this is, so it says so (once)');
  assert.deepEqual(readState(two).agents, {});
  assert.equal(Object.keys(readState(two).pendingAgents).length, 2);
});

// ---------------------------------------------------------------- agent start

const GOOD = 'Owner: D1\nWho: developer D1\nWhat: build\nWhy: because\nWhere: /home/x/repo/src\nWhen: now\nHow: carefully\n';
const planned = (w, extra = {}, prof) => putPlan(w, { state: 'building', ...extra }, prof);

test("agent_budget: the plan's agent runs are counted, and one past them asks", () => {
  const w = world();
  planned(w, { estimate: { agentRuns: 2 } });
  for (let i = 0; i < 2; i += 1) assert.equal(agent(w, { subagent_type: 'developer', prompt: GOOD, description: `n${i}` }).status, 0);
  assert.equal(readState(w).agentRuns, 2);
  assert.equal(readState(w).agentStarts.developer, 2);
  const third = agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'n3' });
  assert.equal(third.status, 0, 'past the estimate but within size M: a note, no question (decision 0024)');
  assert.match(third.all, /agent run 3 goes past the plan's estimate of 2, within size M's built-in row of 4/);
  agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'n4' });
  const fifth = agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'n5' });
  assert.equal(fifth.status, 2, 'past the size row: asked');
  assert.match(fifth.err, /agent_budget: this would be agent run 5; size M's built-in row is 4/);
  const xs = world();
  planned(xs, { size: 'XS', estimate: {} });
  assert.equal(agent(xs, { subagent_type: 'developer', prompt: GOOD }).status, 2, 'XS allows no agents');
  const m = world();
  planned(m, { size: 'M', estimate: {} });
  assert.equal(agent(m, { subagent_type: 'developer', prompt: GOOD }).status, 0, 'the size row, when the estimate has no number');
});

test("agent_level: the model must be the one of the role's planned level", () => {
  const models = { entry: { model: 'claude-sonnet-x', start: 'sonnet' }, middle: { model: 'claude-opus-x', start: 'opus' } };
  const w = world();
  planned(w, {}, profile({ models }));
  const as = (model) => agent(w, { subagent_type: 'developer', prompt: GOOD, description: String(model), ...(model ? { model } : {}) });
  assert.equal(as('sonnet').status, 0);
  assert.equal(as('claude-sonnet-x').status, 0);
  const wrong = as('opus');
  assert.equal(wrong.status, 2);
  assert.match(wrong.err, /agent_level: the developer is planned on level entry \(sonnet\), but it is started on opus/);
  assert.match(as(null).err, /names no model/);
  const none = world();
  planned(none, {}, profile());
  assert.equal(agent(none, { subagent_type: 'developer', prompt: GOOD }).status, 0, 'no Models in the profile: nothing to judge');
});

test("agent_level: the effort is the plan's for the agent, else its role's, never above the highest, and the call names it", () => {
  const models = { entry: { model: 'claude-sonnet-x', start: 'sonnet', effort: 'medium' }, middle: { model: 'claude-opus-x', start: 'opus', effort: 'medium' } };
  const start = (over, given, { caps, env, event = {} } = {}) => {
    const w = world();
    planned(w, { size: 'L', scores: { ...plan().scores, unknowns: 1 }, estimate: { agentRuns: 9 }, team: [{ role: 'reviewer', level: 'middle' }], ...over }, profile({ models, ...(caps ? { caps } : {}) }));
    return run(w, 'agent-start', { tool_name: 'Agent', tool_input: { subagent_type: 'dovestar:reviewer', prompt: GOOD, description: 'r', model: 'opus', ...given }, ...event }, { env });
  };
  const high = { parts: [{ ...plan().parts[0], risk: 'high' }] };
  const other = { model: 'claude-sonnet-x', effort: { level: 'medium' } };
  const wrong = start(high, {}, { event: other });
  assert.equal(wrong.status, 2);
  assert.match(wrong.err, /agent_level: the reviewer runs at effort high, but the call names no effort\. Suggested fix: start it with effort high/);
  assert.equal(start(high, {}, { event: {} }).status, 0, "the host doesn't say which model the session runs: nothing is said");
  assert.equal(start(high, { effort: 'high' }).status, 0);
  assert.equal(start({}, { effort: 'medium' }).status, 0, "no high-risk part: the model's default");
  assert.match(start({}, { effort: 'max' }).err, /runs at effort medium, but it is started at max/);
  assert.equal(start({ team: [{ role: 'reviewer', level: 'middle', effort: 'max' }] }, { effort: 'max' }).status, 0, "the plan's own choice for the agent");
  assert.equal(start({}, { effort: 'low' }, { caps: { roleEfforts: { reviewer: 'low' } } }).status, 0, "the project's choice for the role");
  assert.equal(start(high, {}, { caps: { effort: 'medium' }, event: other }).status, 2, 'still to be named');
  assert.equal(start(high, { effort: 'medium' }, { caps: { effort: 'medium' } }).status, 0, 'never above the highest effort allowed');
  assert.match(start({}, {}, { event: other }).err, /runs at effort medium, but the call names no effort/, 'a hook can not see all that would set it');
  const bare = { models: { middle: { model: 'claude-opus-x', start: 'opus' } } };
  const own = (given, caps) => { const w = world(); planned(w, { team: [{ role: 'reviewer', level: 'middle' }] }, profile({ ...bare, caps })); return agent(w, { subagent_type: 'reviewer', prompt: GOOD, model: 'opus', ...given }, other); };
  assert.deepEqual([own({}).status, own({ effort: 'max' }).status, own({ effort: 'low' }, { effort: 'medium' }).status], [0, 0, 0], 'a row that gives no default asks for none');
  assert.match(own({}, { effort: 'medium' }).err, /runs at effort medium, but the call names no effort\. Suggested fix: start it with effort medium\. /, 'a highest effort with no default: one has to be named');
  assert.match(own({ effort: 'max' }, { effort: 'medium' }).err, /runs at effort medium, but it is started at max/, 'but never above the highest');
  assert.equal(start(high, {}, { env: { CLAUDE_CODE_EFFORT_LEVEL: 'low' }, event: other }).status, 0, 'the host forces one effort: no call can change it');
});

test('agent_level: two levels on one model, a row with no ID, several rows for a role, and a model lifted by its effort', () => {
  const start = (models, team, given, extra = {}) => {
    const w = world();
    planned(w, { size: 'L', scores: { ...plan().scores, unknowns: 1 }, estimate: { agentRuns: 9 }, team, ...extra }, profile({ models }));
    return agent(w, { subagent_type: 'dovestar:tester', prompt: GOOD, description: 't', effort: 'medium', ...given }, { model: 'claude-other', effort: { level: 'medium' } });
  };
  const row = (model, start, extra = {}) => ({ model, start, effort: 'medium', ...extra });
  const same = { entry: row('claude-opus-x', 'opus'), middle: row('claude-opus-x', 'opus'), top: row('claude-opus-x', 'opus') };
  for (const level of ['entry', 'middle', 'top']) assert.equal(start(same, [{ role: 'tester', level }], { model: 'opus' }).status, 0, level);
  assert.equal(start({ fast: { start: 'haiku' }, lite: row('claude-haiku-x', 'haiku') }, [{ role: 'tester', level: 'fast' }], { model: 'haiku' }).status, 0, 'a row with no model ID, on a level of the project\'s own');
  const two = { entry: row('claude-sonnet-x', 'sonnet'), middle: row('claude-opus-x', 'opus') };
  const team = [{ role: 'tester', level: 'entry' }, { role: 'tester', level: 'middle' }];
  const high = { parts: [{ ...plan().parts[0], risk: 'high' }] };
  assert.equal(start(two, team, { model: 'sonnet', effort: 'medium' }, high).status, 0, 'the lower one checks the other parts');
  assert.equal(start(two, team, { model: 'opus', effort: 'high' }, high).status, 0);
  assert.match(start(two, team, { model: 'opus' }, high).err, /runs at effort high, but it is started at medium/);
  assert.match(start(two, team, { model: 'haiku' }, high).err, /planned on level entry \(sonnet\), but it is started on haiku/);
  assert.equal(start(two, [{ role: 'tester', level: 'entry' }, { role: 'tester', level: 'entry', effort: 'max' }], { model: 'sonnet', effort: 'max' }).status, 0, 'any of its rows');
  const prefix = { entry: row('claude-opus-5', 'opus'), middle: row('claude-opus-5-6', 'opus') };
  assert.equal(start({ ...two, top: row('claude-opus-x[1m]', 'opus[1m]') }, [{ role: 'tester', level: 'middle' }], { model: 'claude-opus-x-20261101' }).status, 0, 'one model on two levels, one with a context size');
  assert.equal(start(two, [{ role: 'tester', level: 'fast' }, { role: 'tester', level: 'entry' }], { model: 'opus' }).status, 0, 'one of its levels has no row: nothing to judge by');
  const other = { middle: row('claude-opus-5-6', 'opus'), fast: { start: 'haiku' } };
  for (const [model, status] of [['claude-opus-4-8', 0], ['claude-haiku-4-5', 2], ['claude-opus-5-6', 0], ['claude-opus-5-6-20261201', 0], ['us.anthropic.claude-opus-5-6-v1:0', 0], ['opus[1m]', 0]]) assert.equal(start(other, [{ role: 'tester', level: 'middle' }], { model }).status, status, model);
  assert.equal(start(other, [{ role: 'tester', level: 'fast' }], { model: 'claude-haiku-5-5' }).status, 0, 'a row with no model ID');
  assert.equal(start(prefix, [{ role: 'tester', level: 'middle' }], { model: 'claude-opus-5' }).status, 2, "the other row's whole ID");
  const damaged = { ...two, entry: { model: null, start: 7 } };
  for (const bad of [null, 5, []]) assert.doesNotMatch(start({ ...two, entry: bad }, [{ role: 'tester', level: 'entry' }], { model: 'opus' }).all, /failed/, 'a damaged row judges nothing');
  assert.match(start(damaged, [{ role: 'tester', level: 'entry' }], { model: 'opus' }).err, /start it with model the level's own/);
  const lifted = { lite: row('claude-haiku-x', 'haiku', { efforts: { xhigh: 'entry' } }), entry: row('claude-sonnet-x', 'sonnet') };
  assert.equal(start(lifted, [{ role: 'tester', level: 'entry' }], { model: 'haiku', effort: 'xhigh' }).status, 0);
  assert.equal(start(lifted, [{ role: 'tester', level: 'entry' }], { model: 'haiku', effort: 'high' }).status, 2);
  assert.equal(start(two, [{ role: 'tester', level: 'entry' }], { model: 'sonnet', effort: ['high'] }).status, 0, 'an effort that is none is the host\'s to refuse');
});

test('agent_level: following its suggested fix once is always enough', () => {
  const high = { parts: [{ ...plan().parts[0], risk: 'high' }] };
  const row = (n, extra = {}) => ({ model: `claude-${n}-1`, start: n, effort: 'medium', ...extra });
  const tables = [{ entry: row('sonnet'), middle: row('opus') }, { entry: row('sonnet', { efforts: { high: 'middle' } }), middle: row('opus', { effort: undefined }) }, { lite: row('haiku', { efforts: { xhigh: 'entry' } }), entry: row('sonnet'), middle: row('opus') }];
  let followed = 0;
  for (const models of tables) for (const caps of [{}, { effort: 'low' }, { effort: 'high' }]) for (const level of ['entry', 'middle']) for (const given of [{}, { model: 'haiku', effort: 'xhigh' }, { model: 'sonnet', effort: 'high' }]) {
    const start = (input) => { const w = world(); planned(w, { size: 'L', scores: { ...plan().scores, unknowns: 1 }, estimate: { agentRuns: 9 }, team: [{ role: 'tester', level }], ...high }, profile({ models, caps })); return agent(w, { subagent_type: 'tester', prompt: GOOD, description: 't', ...input }, { model: 'claude-other' }); };
    const first = start(given);
    if (first.status === 0) continue;
    const fix = first.err.match(/Suggested fix: start it with(?: model (\w+))?(?: and)?(?: effort (\w+))?[.,]/);
    assert.ok(fix, first.err);
    const again = start({ ...given, ...(fix[1] ? { model: fix[1], effort: undefined } : {}), ...(fix[2] ? { effort: fix[2] } : {}) });
    assert.equal(again.status, 0, `${JSON.stringify({ caps, level, given })}\n${first.err}\n${again.err}`);
    followed += 1;
  }
  const moving = (given, caps = {}, models = tables[1]) => { const w = world(); planned(w, { team: [{ role: 'tester', level: 'entry' }], size: 'L', scores: { ...plan().scores, unknowns: 1 }, ...high }, profile({ models, caps })); return agent(w, { subagent_type: 'tester', prompt: GOOD, model: 'sonnet', ...given }, { model: 'claude-other' }); };
  assert.match(moving({}).err, /runs at effort medium, but the call names no effort/, "high would move it off its level: the model's default is asked");
  assert.equal(moving({ effort: 'medium' }).status, 0);
  assert.match(moving({}, { effort: 'high' }).err, /Suggested fix: start it with effort medium/);
  assert.match(moving({}, { effort: 'high' }, { entry: { ...tables[1].entry, effort: undefined } }).err, /start it with effort medium/, 'no default: the strongest that keeps it');
  assert.match(moving({ model: 'haiku', effort: 'xhigh' }, { effort: 'low' }, tables[2]).err, /but it is started at xhigh/, 'a lifted model, above the highest');
  const bare = { entry: { model: 'claude-sonnet-1', start: 'sonnet', efforts: { high: 'middle' } }, middle: row('opus') };
  assert.match(moving({}, {}, bare).err, /start it with effort medium/, 'high is wanted and moves it: the nearest below, never max');
  const free = (given) => { const w = world(); planned(w, { team: [{ role: 'developer', level: 'entry' }, ...plan().team.slice(1)] }, profile({ models: bare })); return agent(w, { subagent_type: 'developer', prompt: GOOD, model: 'sonnet', ...given }, { model: 'claude-other' }); };
  assert.match(free({ effort: 'high' }).err, /Suggested fix: start it with model sonnet and no effort of its own/, 'nothing gives one to ask for: the one named is what moves it');
  assert.equal(free({}).status, 0);
  const forced = world();
  planned(forced, { team: [{ role: 'tester', level: 'entry' }] }, profile({ models: tables[2] }));
  assert.equal(run(forced, 'agent-start', { tool_name: 'Agent', tool_input: { subagent_type: 'tester', prompt: GOOD, model: 'haiku', effort: 'xhigh' } }, { env: { CLAUDE_CODE_EFFORT_LEVEL: 'low' } }).status, 2, 'the host forces another effort: the one named lifts nothing');
  assert.ok(followed > 30, `${followed} followed`);
});

test("agent_level: an effort that moves the right model to another level is what the message names; an administrator's highest holds", () => {
  const w = world();
  planned(w, { team: [{ role: 'reviewer', level: 'middle' }] }, profile({ models: { entry: { model: 'claude-s', start: 'sonnet' }, middle: { model: 'claude-o', start: 'opus', effort: 'medium', efforts: { low: 'entry' } } } }));
  assert.match(agent(w, { subagent_type: 'reviewer', prompt: GOOD, model: 'opus', effort: 'low' }).err, /planned on level middle, but at effort low opus is another level\. Suggested fix: start it with model opus/);
  const r = spawnSync('python3', ['-B', '-c', `import types, hosts, checks\nfrom checks import agent_start as a\nh = hosts.current()\nctx = types.SimpleNamespace(profile={"models": {"middle": {"model": "m", "effort": "medium"}}}, plan={"parts": [{"risk": "high"}]}, event=h.read({"model": "other", "tool_input": {"effort": "medium"}}))\nmember = {"level": "middle"}\nfor highest in ("low", None):\n  h.policy = lambda: {"models": None, "denied": None, "effort": highest}\n  print((a.wrong_effort(ctx, "reviewer", a.own_effort(ctx, "reviewer", member, [member])) or {}).get("finding"))`], { encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS, CLAUDE_CODE_EFFORT_LEVEL: '' } });
  assert.match(r.stdout, /^None\nthe reviewer runs at effort high, but it is started at medium/, r.stderr);
});

test("the state keeps where the chat's own transcript is, never an agent's", () => {
  const w = world();
  bash(w, 'ls', { transcript_path: '/t/chat.jsonl' });
  bash(w, 'ls', { transcript_path: '/t/agent.jsonl', agent_id: 'a1', agent_type: 'tester' });
  bash(w, 'ls');
  assert.equal(readState(w).transcript, '/t/chat.jsonl');
});

test('model_fits_work: the model comes from the hook itself before the transcript', () => {
  const w = world();
  putPlan(w, confirmed({ state: 'delivered' }), profile({ models: { middle: { model: 'claude-opus-5-5' }, entry: { model: 'claude-sonnet-5-5' } } }));
  const f = join(w.project, 'np.json');
  writeFileSync(f, JSON.stringify(plan({ size: 'L', estimate: { turns: 5 }, mainModel: 'claude-opus-5-5' })));
  assert.match(bash(w, `python3 x/plan_file.py write --from ${f}`, { model: 'claude-sonnet-5-5' }).all, /runs claude-sonnet-5-5 \(entry\)/);
});

// An agent's or a session's transcript: one response per entry, [model, tokens of input, seconds since the epoch].
const transcript = (w, name, rows, sidechain = false) => {
  const f = join(w.data, `${name}.jsonl`);
  writeFileSync(f, rows.map(([model, input, at], i) => JSON.stringify({ type: 'assistant', isSidechain: sidechain, timestamp: new Date(at * 1000).toISOString(), message: { id: `${name}${i}`, model, usage: { input_tokens: input, output_tokens: 0 } } })).join('\n'));
  return f;
};
const PRICED = { entry: { model: 'claude-e', start: 'e', input: 1, output: 1, cacheRead: 1, cacheWrite: 1 }, middle: { model: 'claude-m', start: 'm', input: 10, output: 10, cacheRead: 10, cacheWrite: 10 } };
const T0 = 1_800_000_000;
const learned = (w) => JSON.parse(readFileSync(join(w.data, 'limits.json'), 'utf8'));

test('record_agent_usage: a stopped agent is recorded once, by counts only; off when the settings turn learning off', () => {
  const w = world();
  putPlan(w, confirmed({ team: [{ role: 'reviewer', level: 'middle' }] }), profile({ models: PRICED }));
  const stop = (rows, id = 'a1') => run(w, 'agent-stop', { hook_event_name: 'SubagentStop', agent_id: id, agent_type: 'dovestar:reviewer', effort: { level: 'high' }, agent_transcript_path: transcript(w, id, rows, true) }, { env: { DOVESTAR_NOW: String(T0) } });
  assert.equal(stop([['claude-m', 1000, T0]]).status, 0);
  stop([['claude-m', 1000, T0 - 86_400], ['claude-m', 2000, T0]]);
  assert.deepEqual(learned(w).runs, [{ at: T0, agent: 'a1', role: 'reviewer', effort: 'high', level: 'middle', tokens: 3000, usd: 0.03, recent: 0.02 }], 'resumed: its entry is replaced');
  assert.equal(run(w, 'agent-stop', { hook_event_name: 'SubagentStop', agent_id: 'a2', agent_type: 'dovestar:reviewer' }).status, 0, 'no transcript: nothing');
  assert.equal(learned(w).runs.length, 1);
  const off = world();
  putPlan(off, confirmed(), profile({ models: PRICED, caps: { learned: false } }));
  run(off, 'agent-stop', { hook_event_name: 'SubagentStop', agent_id: 'a1', agent_type: 'reviewer', agent_transcript_path: transcript(off, 'a', [['claude-m', 1, T0]], true) });
  assert.equal(existsSync(join(off.data, 'limits.json')), false);
});

test('record_level_given: whether the host gave the model a call asked for, background starts included', () => {
  const w = world();
  putPlan(w, confirmed(), profile({ models: PRICED }));
  const started = (model, resolvedModel, extra = {}) => run(w, 'after-check', { tool_name: 'Agent', tool_use_id: 'x', tool_input: { subagent_type: 'reviewer', model }, tool_response: { status: 'async_launched', agentId: 'a', ...(resolvedModel ? { resolvedModel } : {}) }, ...extra }, { env: { DOVESTAR_NOW: String(T0) } });
  for (const args of [['m', 'claude-m-1'], ['m', 'claude-e'], ['m', 'claude-new'], ['m'], [undefined, 'claude-m']]) assert.equal(started(...args).status, 0);
  const two = world();
  putPlan(two, confirmed(), profile({ models: { entry: { model: 'claude-opus-4-8', start: 'opus' }, middle: { model: 'claude-opus-5-6', start: 'opus' } } }));
  run(two, 'after-check', { tool_name: 'Agent', tool_use_id: 'x', tool_input: { subagent_type: 'reviewer', model: 'claude-opus-4-8' }, tool_response: { resolvedModel: 'claude-opus-4-8' } });
  assert.deepEqual(learned(two).starts.map((s) => [s.level, s.given]), [['entry', true]], 'a whole ID asks for its own row only');
  const answer = (model, resolvedModel) => { rmSync(join(two.data, 'limits.json'), { force: true }); run(two, 'after-check', { tool_name: 'Agent', tool_use_id: 'x', tool_input: { subagent_type: 'reviewer', model }, tool_response: { resolvedModel } }); return existsSync(join(two.data, 'limits.json')) ? learned(two).starts.map((s) => [s.level, s.given]) : []; };
  assert.deepEqual(answer('claude-opus-4-8', 'claude-opus-5-6'), [], 'another of its family was given: that says nothing sure');
  assert.deepEqual(answer('claude-opus-9', 'claude-opus-5-6'), [], 'an ID no row has asks for none of them');
  assert.deepEqual(learned(w).starts, [{ at: T0, level: 'middle', given: true }, { at: T0, level: 'middle', given: false }]);
});

test('record_usage_limit and team_fits_budget: silent until five windows ran out, then a note; tries again are one', () => {
  const w = world();
  putPlan(w, confirmed({ state: 'delivered' }), profile({ models: PRICED }));
  const hit = (at, error = 'rate_limit') => run(w, 'turn-failed', { hook_event_name: 'StopFailure', error, transcript_path: transcript(w, 'main', [['claude-m', 100_000, at - 60], ['claude-m', 900_000, at - 90_000]]) }, { env: { DOVESTAR_NOW: String(at) } });
  const f = join(w.project, 'np.json');
  writeFileSync(f, JSON.stringify(plan({ size: 'L', scores: { ...plan().scores, unknowns: 1 }, estimate: { turns: 5, agentRuns: 4 }, team: [{ role: 'developer', level: 'middle' }, { role: 'reviewer', level: 'middle' }] })));
  const late = T0 + 9 * 86_400;
  const write = () => bash(w, `python3 x/plan_file.py write --from ${f}`, { transcript_path: transcript(w, 'now', [['claude-m', 10_000, late - 5]]) , env: {} });
  const runs = Array.from({ length: 5 }, (_, i) => ({ at: T0, agent: `r${i}`, role: 'reviewer', effort: 'medium', level: 'middle', tokens: 40_000, usd: 0.4, recent: 0.4 }));
  const cheap = Array.from({ length: 5 }, (_, i) => ({ at: T0, agent: `d${i}`, role: 'developer', effort: 'medium', level: 'entry', tokens: 40_000, usd: 0.04, recent: 0.04 }));
  writeFileSync(join(w.data, 'limits.json'), JSON.stringify({ version: 1, runs: [...runs, ...cheap], hits: [] }));
  for (let day = 1; day <= 4; day += 1) hit(T0 + day * 86_400);
  hit(T0 + 4 * 86_400 + 600);
  hit(T0 + 5 * 86_400, 'server_error');
  assert.deepEqual(learned(w).hits.map((h) => h.usd), [1, 1, 1, 1], 'the window only, each window once, usage limits only');
  w.vars.DOVESTAR_NOW = String(late);
  assert.doesNotMatch(write().all, /team_fits_budget/, 'four windows: too few to say anything');
  hit(T0 + 6 * 86_400);
  const said = write();
  assert.equal(said.status, 0, 'a note, never a stop');
  assert.match(said.all, /team_fits_budget \(card 0015\): the plan's team doesn't fit: it goes past the budget: USD at list price 1\.6 against 0\.9 \(what is left was learned from past limits, so it is rough\)\. Suggested fix: this would mend it: the developer on entry instead of middle; the work owner decides/);
});

test('team_fits_budget: a budget from the settings is judged alone; a plan with nothing to compare is not', () => {
  const judge = (caps, extra = {}) => {
    const w = world();
    putPlan(w, confirmed({ state: 'delivered' }), profile({ models: PRICED, caps }));
    const f = join(w.project, 'np.json');
    writeFileSync(f, JSON.stringify(plan({ estimate: { turns: 5, agentRuns: 6 }, team: [{ role: 'tester', level: 'entry' }], ...extra })));
    return bash(w, `python3 x/plan_file.py write --from ${f}`);
  };
  assert.match(judge({ agentRuns: 4 }).all, /past the budget: agent runs 6 against 4\. Suggested fix: no choice of levels is known to fit it/);
  assert.match(judge({ levels: ['lite', 'middle'] }).all, /a level that is not allowed, or not offered: entry/);
  assert.doesNotMatch(judge({ agentRuns: 6 }).all, /team_fits_budget/);
  assert.doesNotMatch(judge({ usd: 0.01 }).all, /team_fits_budget/, "what a run costs isn't known yet");
  assert.doesNotMatch(judge({ agentRuns: 1 }, { team: [null, 5, { role: 'x' }] }).all, /team_fits_budget|failed/, 'odd rows are left out');
});

test('profile_health: a Caps line nobody reads is named', () => {
  const w = world();
  const said = (text) => { writeFileSync(join(w.project, '.dovestar', 'profile.md'), text); return run(w, 'session-start', { source: 'startup' }).all; };
  assert.match(said('## Caps\n\n- Agents running at once: 2\n- Effort of the reviewer: highest\n- Budget in USD: $5\n'), /the overrides file has problems: the Caps line 'Effort of the reviewer: highest' is none of the settings skill's Advanced settings\. /);
  assert.doesNotMatch(said('## Caps\n\n- Agent runs: 5\n'), /profile_health/, 'only a few settings: no checks or modes are asked of it');
  assert.match(said('## Caps\n\n- Agent runs: 5\n\n## Checks by path\n\nnone\n'), /the profile has problems/);
});

test('brief_6w1h: a brief answers who, what, why, where, when and how, names an owner and a path', () => {
  const w = world();
  planned(w);
  const ask = (text) => agent(w, { subagent_type: 'developer', prompt: text, description: text.slice(0, 8) });
  assert.equal(ask(GOOD).status, 0);
  const bad = ask('Owner: D1\nWho: me\nWhat: it\nWhere: /a/b/c\n');
  assert.equal(bad.status, 2);
  assert.match(bad.err, /brief_6w1h: the brief for the developer lacks why, when, how\./);
  assert.match(ask(GOOD.replace('Owner: D1\n', '')).err, /an Owner line/);
  assert.match(ask(GOOD.replace('/home/x/repo/src', 'the repo')).err, /an absolute path/);
  const reader = agent(w, { subagent_type: 'researcher', prompt: GOOD.replace('Owner: D1\n', ''), description: 'r' });
  assert.equal(reader.status, 0, 'only developers need an Owner line');
  agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'ok' });
  assert.equal(readState(w).pendingAgents.tu1.owner, 'D1', "the brief's owner is recorded under the tool call");
});

// ---------------------------------------------------------------- shell stage

const checked = (extra = {}) => profile({ fullCommands: ['npm test'], commandsByPath: [{ paths: ['src/**'], commands: ['npm test', 'node --test tests/a.test.js'] }], ...extra });

test('pipes_hide_output: a check piped into a cutter is caught; tee, quotes and other commands are not', () => {
  const w = world();
  putPlan(w, { state: 'building' }, checked());
  for (const command of ['npm test | tail -5', 'npm test 2>&1 | grep -v ok', 'CI=1 npm test | head', 'cd x && npm test |tail', 'node --test tests/a.test.js | wc -l']) {
    const r = bash(w, command);
    assert.equal(r.status, 2, command);
    assert.match(r.err, /pipes_hide_output: .* is piped into `(tail|grep|head|wc)`/, command);
  }
  for (const command of ['npm test 2>&1 | tee out.log', "echo 'npm test | tail'", 'ls | head', 'npm test > out.log', 'npm test && ls | head', 'git log | head']) {
    assert.equal(bash(w, command).status, 0, command);
  }
  assert.equal(bash(world(), 'npm test | tail').status, 0, 'no known check commands: nothing to judge');
});

test('repeat_run_reused and record_passing_code: a check passed on the same working tree is refused, with no question; a change, a failure or delivery let it run', () => {
  const w = world();
  mkdirSync(join(w.project, 'src'), { recursive: true });
  writeFileSync(join(w.project, 'src', 'a.js'), 'one\n');
  putPlan(w, { state: 'building', size: 'L' }, checked({ guardModes: {} }));
  const pass = (command, response = { stdout: 'ok' }) => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command }, tool_response: response });
  assert.equal(bash(w, 'npm test').status, 0);
  pass('npm test');
  assert.ok(readState(w).passed['.\0npm test']);
  const again = bash(w, 'npm test');
  assert.equal(again.status, 2, 'its result stands');
  assert.match(again.err, /repeat_run_reused \(card 0015\): `npm test` already passed here on this exact working tree, so its result stands/);
  assert.doesNotMatch(again.err, /y\/N/, 'no question: Claude reuses the result');
  assert.equal(bash(w, 'node --test tests/b.test.js').status, 0, 'a command not run before is not a repeat');
  writeFileSync(join(w.project, 'src', 'a.js'), 'two\n');
  assert.equal(bash(w, 'npm test').status, 0, 'a changed file: it runs');
  writeFileSync(join(w.project, 'notes.md'), 'anything\n');
  pass('npm test');
  writeFileSync(join(w.project, 'notes.md'), 'changed, outside the check\'s own paths\n');
  assert.equal(bash(w, 'npm test').status, 0, 'the whole tree counts, not only the paths a rule names');
  const before = readState(w).passed['.\0npm test'];
  pass('npm test', { stdout: 'x', exit_code: 1 });
  assert.equal(readState(w).passed['.\0npm test'], before, 'a failing run is not recorded as passing');
  pass('npm test');
  mergeState(w, { agents: { t1: { owner: 'main', role: 'tester' } } });
  assert.equal(bash(w, 'npm test', { agent_id: 't1' }).status, 0, 'the tester may run it again: hunting a flaky test is its work');
  putPlan(w, { state: 'delivering', size: 'L' }, checked({ guardModes: {} }));
  assert.equal(bash(w, 'npm test').status, 0, 'the full set runs again at delivery');
});

test('repeat_run_reused: a run\'s file operands are sub-checks; files already passed are not run again, the fix names the rest', () => {
  const w = world();
  mkdirSync(join(w.project, 'tests'), { recursive: true });
  for (const n of ['a', 'b', 'c']) writeFileSync(join(w.project, 'tests', `${n}.test.js`), `${n}\n`);
  const prof = checked({ guardModes: {}, commandsByPath: [{ paths: ['tests/**'], commands: ['node --test {files}'] }], fullCommands: ['npm test'] });
  putPlan(w, { state: 'building', size: 'L' }, prof);
  const pass = (command) => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command }, tool_response: { stdout: 'ok' } });
  assert.equal(bash(w, 'node --test tests/a.test.js tests/b.test.js').status, 0);
  pass('node --test tests/a.test.js tests/b.test.js');
  const part = bash(w, 'node --test tests/b.test.js tests/c.test.js');
  assert.equal(part.status, 2);
  assert.match(part.err, /names tests\/b\.test\.js, already passed by this check here on this exact working tree/);
  assert.match(part.err, /run only `node --test tests\/c\.test\.js`/);
  const all = bash(w, 'node --test tests/a.test.js');
  assert.equal(all.status, 2);
  assert.match(all.err, /reuse those results/);
  assert.equal(bash(w, 'node --test tests/c.test.js').status, 0, 'a file not yet passed runs');
  writeFileSync(join(w.project, 'tests', 'b.test.js'), 'changed\n');
  assert.equal(bash(w, 'node --test tests/a.test.js tests/b.test.js').status, 0, 'after a change, everything runs again');
  assert.equal(bash(w, 'node --test --test-name-pattern=x tests/a.test.js').status, 0, 'other options: another check');
});

test('repeat_run_reused: where a rule names all a result depends on, it stands until that file or those inputs change', () => {
  const w = world();
  for (const [f, t] of [['a.md', 'a\n'], ['b.md', 'b\n'], ['lint.json', '{}'], ['src.js', '1\n']]) writeFileSync(join(w.project, f), t);
  const command = 'lint {files}';
  const prof = (inputs) => checked({ guardModes: {}, commandsByPath: [{ paths: ['**/*.md'], commands: [command], ...(inputs ? { inputs: { [command]: inputs } } : {}) }] });
  putPlan(w, { state: 'building', size: 'L' }, prof(['/lint.json']));
  const pass = (c) => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command: c }, tool_response: { stdout: 'ok' } });
  pass('lint a.md b.md');
  writeFileSync(join(w.project, 'src.js'), '2\n');
  const again = bash(w, 'lint a.md');
  assert.equal(again.status, 2, 'another file changed: the result stands');
  assert.match(again.err, /already passed by this check here on this same file and settings/);
  writeFileSync(join(w.project, 'a.md'), 'changed\n');
  assert.match(bash(w, 'lint a.md b.md').err, /names b\.md, already passed.*run only `lint a\.md`/s);
  writeFileSync(join(w.project, 'lint.json'), '{"x":1}');
  assert.equal(bash(w, 'lint b.md').status, 0, 'an input changed: it runs');
  rmSync(join(w.project, 'a.md'));
  assert.equal(bash(w, 'lint --fast b.md').status, 0, 'other options: another check');
  for (const inputs of [undefined, 'x', { a: 1 }]) {
    const v = world();
    writeFileSync(join(v.project, 'a.md'), 'a\n');
    putPlan(v, { state: 'building', size: 'L' }, prof(inputs));
    run(v, 'after-check', { tool_name: 'Bash', tool_input: { command: 'lint a.md' }, tool_response: { stdout: 'ok' } });
    writeFileSync(join(v.project, 'src.js'), '2\n');
    assert.equal(bash(v, 'lint a.md').status, 0, `${JSON.stringify(inputs)}: inputs not known, so the whole tree counts`);
  }
  const two = world();
  writeFileSync(join(two.project, 'a.md'), 'a\n');
  putPlan(two, { state: 'building', size: 'L' }, checked({ guardModes: {}, commandsByPath: [{ paths: ['a.md'], commands: [command], inputs: { [command]: [] } }, { paths: ['b.md'], commands: [command] }] }));
  run(two, 'after-check', { tool_name: 'Bash', tool_input: { command: 'lint a.md' }, tool_response: { stdout: 'ok' } });
  writeFileSync(join(two.project, 'src.js'), '2\n');
  assert.equal(bash(two, 'lint a.md').status, 0, 'one rule that does not know the inputs is enough to run it again');
});

test('record_passing_code: a line whose exit status may not be the check\'s own records nothing; one && chain does', () => {
  const w = world();
  putPlan(w, { state: 'building', size: 'L' }, checked());
  const pass = (command) => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command }, tool_response: { stdout: 'ok' } });
  for (const command of ['npm test; echo done', 'npm test > out.log 2>&1; echo "exit $?"', ['npm test |', '| true'].join(''), 'npm test | tee out.log', 'npm test\necho done']) {
    pass(command);
    assert.equal(readState(w).passed['.\0npm test'], undefined, command);
  }
  pass('cd . && npm test');
  assert.ok(readState(w).passed['.\0npm test']);
});

test('the project folder is the nearest one holding the profile, above CLAUDE_PROJECT_DIR or the working folder', () => {
  const top = mkdtempSync(join(tmpdir(), 'dovestar-root-'));
  made.push(top);
  const repo = join(top, 'src', 'proj');
  mkdirSync(join(repo, '.dovestar'), { recursive: true });
  mkdirSync(join(repo, 'plugin', 'scripts'), { recursive: true });
  writeFileSync(join(repo, '.dovestar', 'profile.md'), '# p\n');
  const root = (projectDir, cwd) => spawnSync('python3', ['-c', 'import sys; sys.path.insert(0, sys.argv[1]); import profile_snapshot as p; print(p.project_root(sys.argv[2]))', SCRIPTS, cwd],
    { encoding: 'utf8', env: { ...process.env, CLAUDE_PROJECT_DIR: projectDir } }).stdout.trim();
  assert.equal(root(top, join(repo, 'plugin', 'scripts')), repo, 'a session started above the clone');
  assert.equal(root(repo, top), repo, 'CLAUDE_PROJECT_DIR holds the profile');
  assert.equal(root(top, top), top, 'no profile: CLAUDE_PROJECT_DIR');
});

test("check_run_budget: past the size's check runs, or its re-check rounds, it asks", () => {
  const w = world();
  putPlan(w, { state: 'building', size: 'XS', estimate: { turns: 5 } }, checked());
  mkdirSync(join(w.project, 'src'), { recursive: true });
  for (let i = 0; i < 2; i += 1) {
    writeFileSync(join(w.project, 'src', 'a.js'), `v${i}\n`);
    assert.equal(bash(w, 'npm test').status, 0, `run ${i}`);
  }
  const third = bash(w, 'npm test');
  assert.equal(third.status, 2);
  assert.match(third.err, /this would be check run 3; size XS's built-in row is 2/);
  const r = world();
  putPlan(r, { state: 'building', size: 'S', estimate: { turns: 5 } }, checked());
  mergeState(r, { rounds: 2 });
  assert.match(bash(r, 'npm test').err, /2 re-check rounds have run; size S's built-in row is 1/);
  assert.equal(bash(r, 'ls').status, 0, 'only check commands are counted');
});

test('read_only_roles: a read-only role may read and run checks, never write', () => {
  const w = world();
  putPlan(w, { state: 'building' }, checked());
  const as = (agent_type, command, extra = {}) => bash(w, command, { agent_id: 'a9', agent_type, ...extra });
  for (const command of ['rm -rf build', 'echo x > out.txt', 'touch f', 'sed -i s/a/b/ f', 'git add .', 'npm install left-pad', 'find . -delete', 'cp a b && ls', 'tee f', 'git checkout main']) {
    const r = as('tester', command);
    assert.equal(r.status, 2, command);
    assert.match(r.err, /read_only_roles: the tester may only read/);
  }
  for (const command of ['cat README.md', 'git diff HEAD', 'git log --oneline', 'ls 2>/dev/null', 'npm test', 'grep -rn x src', 'echo a 2>&1', 'git -C /x status', "echo 'a > b'"]) {
    assert.equal(as('tester', command).status, 0, command);
  }
  assert.equal(as('developer', 'rm -rf build').status, 0, 'a role that writes');
  assert.equal(bash(w, 'rm -rf build').status, 0, 'the main session');
  mergeState(w, { agents: { a8: { owner: 'D1', role: 'reviewer' } } });
  assert.equal(bash(w, 'rm x', { agent_id: 'a8' }).status, 2, "the role from the brief's link when agent_type is missing");
});

test('read_only_roles: a missing agent_type is said once', () => {
  const w = world();
  const first = bash(w, 'ls', { agent_id: 'a1' });
  assert.match(first.out, /names no agent_type/);
  assert.doesNotMatch(bash(w, 'ls', { agent_id: 'a1' }).out, /agent_type/);
  assert.equal(readState(w).fieldsSeen.agent_type, false);
});

// ---------------------------------------------------------------- after a check

test('accepted_warnings_listed: a warning the profile does not accept is reported; an accepted one, or another command, is not', () => {
  const w = world();
  putPlan(w, { state: 'building' }, checked({ acceptedWarnings: ['`npm test`: "Hosts not read for: hooks (N)". The validator can\'t read them.'] }));
  const after = (command, stdout) => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command }, tool_response: { stdout, stderr: '' } });
  const bad = after('npm test', 'ok 1\nWARNING: deprecated thing\n');
  assert.equal(bad.status, 0);
  assert.match(bad.out, /accepted_warnings_listed.*printed 1 warning line\(s\).*deprecated thing.*Suggested fix/s);
  assert.doesNotMatch(after('npm test', 'Hosts not read for: hooks (3)\nok').out, /accepted_warnings_listed/);
  assert.doesNotMatch(after('ls', 'warning: x').out, /accepted_warnings_listed/);
  for (const said of ['Program.cs(5,13): warning CS0168: x', 'src/a.ts(1,2): warning TS1: x', 'LINK : warning LNK4098: x', 'CMake Warning at CMakeLists.txt:3 (message):', '2026-12-23 12:00:00,1 - app.name - WARNING - x', 'time=12 level=warning msg="x"']) assert.match(after('npm test', said).out, /accepted_warnings_listed/, said);
  assert.doesNotMatch(after('npm test', 'all ok').out, /accepted_warnings_listed/);
});

test("record_agent_owner: the brief's owner is linked to the agent id in the Agent tool's response; reviews and comparisons are noted", () => {
  const w = world();
  planned(w);
  agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'd' });
  run(w, 'after-check', { tool_name: 'Agent', tool_use_id: 'tu1', tool_input: { subagent_type: 'developer' }, tool_response: { agentId: 'ag-7' } });
  assert.deepEqual(readState(w).agents['ag-7'], { owner: 'D1', role: 'developer' });
  assert.deepEqual(readState(w).pendingAgents, {});
  run(w, 'after-check', { tool_name: 'Agent', tool_use_id: 'tu2', tool_input: { subagent_type: 'reviewer' }, tool_response: { agentId: 'ag-8' } });
  assert.ok(readState(w).reviewedAt > 0);
  assert.equal(readState(w).comparedAt, null);
  run(w, 'after-check', { tool_name: 'Agent', tool_use_id: 'tu3', tool_input: { subagent_type: 'visual-checker' }, tool_response: { agentId: 'ag-9' } });
  assert.ok(readState(w).comparedAt > 0);
  const lost = world();
  const none = run(lost, 'after-check', { tool_name: 'Agent', tool_use_id: 'tu4', tool_input: { subagent_type: 'developer' }, tool_response: {} });
  assert.match(none.out, /carries no agentId/);
});

test("the hooks' clock: DOVESTAR_NOW fixes it; without it, or with a value that isn't a number, it is the real time", () => {
  const clock = (value) => {
    const env = { ...process.env, PYTHONPATH: SCRIPTS, PYTHONDONTWRITEBYTECODE: '1' };
    if (value === undefined) delete env.DOVESTAR_NOW; else env.DOVESTAR_NOW = value;
    return Number(spawnSync('python3', ['-c', 'import hook_support; print(hook_support.now())'], { env, encoding: 'utf8' }).stdout);
  };
  assert.equal(clock('2000000000'), 2_000_000_000);
  assert.equal(clock('1.5'), 1.5);
  for (const value of [undefined, '', 'soon']) {
    const real = Date.now() / 1000;
    assert.ok(Math.abs(clock(value) - real) < 60, `${value}: the real time`);
  }
});

test('hook_time_share: hooks that took more than their share of the time since the plan was confirmed are flagged', () => {
  const w = world();
  // The hooks' clock is fixed (DOVESTAR_NOW), so the elapsed time is exact on any machine, however slow.
  const now = 2_000_000_000;
  const after = () => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command: 'ls' }, tool_response: {} }, { env: { DOVESTAR_NOW: String(now) } });
  mergeState(w, { confirmedAt: now - 1000, timings: { shell: { runs: 50, totalMs: 100000, maxMs: 3000 } } });
  assert.match(after().out, /hook_time_share \(card 0015\): the hooks took 100s of the 1000s since the plan was first confirmed.*shell 100\.0s over 50 runs/);
  mergeState(w, { confirmedAt: now - 1000, timings: { shell: { runs: 50, totalMs: 1000, maxMs: 30 } } });
  assert.doesNotMatch(after().out, /hook_time_share/);
  mergeState(w, { confirmedAt: now - 5, timings: { shell: { runs: 5, totalMs: 4000, maxMs: 900 } } });
  assert.doesNotMatch(after().out, /hook_time_share/, 'too early to judge');
  mergeState(w, { startedAt: now - 20000, confirmedAt: now - 60, timings: { shell: { runs: 130, totalMs: 6000, maxMs: 900 } } });
  assert.doesNotMatch(after().out, /hook_time_share/, 'a rewritten plan keeps the sprint\'s timings: measured from its first yes, not the latest');
  mergeState(w, { startedAt: now - 1000, confirmedAt: now - 60, timings: { shell: { runs: 130, totalMs: 90000, maxMs: 900 } } });
  assert.match(after().out, /the hooks took 90s of the 1000s since the plan was first confirmed/);
});

// ---------------------------------------------------------------- delivery

test('done_gate: one yes covers a hand-over: the same tool, until his next message or a new open point (decision 0034)', () => {
  const w = world();
  const list = (text) => seed(w, 'open-points', 's1.md', text);
  const send = (tool = 'SendUserFile', input = { files: ['a'] }, extra = {}) => run(w, 'delivery', { tool_name: tool, tool_input: input, ...extra });
  list('- [ ] one open point\n- [ ] two\n');
  const first = send();
  assert.equal(first.status, 2);
  assert.match(first.err, /🔴 done_gate: SendUserFile hands work over, but 2 point\(s\) are still open in .*one open point.*Let this one through\? \(y\/N\)/s);
  assert.match(first.err, /A yes covers every SendUserFile call for this plan until your next message, unless another point is opened\. Let/);
  assert.match(prompt(w, 'y').all, /agreed to what the question names/);
  assert.deepEqual([send().status, send('SendUserFile', { files: ['b'] }).status], [0, 0], 'each file of the hand-over');
  prompt(w, '<task-notification>\nan agent ended');
  assert.equal(send().status, 0, 'a notification is not his message');
  list('- [ ] one open point\n');
  assert.equal(send().status, 0, 'fewer points open');
  assert.equal(send('mcp__github__create_pull_request', {}).status, 2, 'another tool is another hand-over');
  prompt(w, 'no');
  assert.equal(send().status, 2, 'his next message ends it');
  prompt(w, 'y');
  list('- [ ] one open point\n- [ ] one open point\n');
  assert.equal(send().status, 2, 'a new point, even one worded the same');
  prompt(w, 'thanks');
  const shell = (command) => run(w, 'delivery', { tool_name: 'Bash', tool_input: { command } });
  const one = shell('gh pr create');
  assert.equal(one.status, 2);
  assert.doesNotMatch(one.err, /A yes covers/);
  prompt(w, 'y');
  assert.deepEqual([shell('gh release create v1').status, shell('gh pr create').status, shell('gh pr create').status], [2, 0, 2], 'a command is agreed to on its own, once');
  prompt(w, 'thanks');
  shell('gh pr create');
  prompt(w, 'y');
  list('- [ ] one open point\n- [ ] a newer one\n');
  assert.equal(shell('gh pr create').status, 2, 'a point opened since the yes ends it');
});

test('accepted_warnings_listed: a warning a tool prints is one; a text that only holds the word is not', () => {
  const said = (line) => {
    const w = world();
    putPlan(w, { state: 'building' }, profile({ fullCommands: ['npm test'] }));
    return /accepted_warnings_listed/.test(run(w, 'after-check', { tool_name: 'Bash', tool_input: { command: 'npm test' }, tool_response: { stdout: line } }).all);
  };
  for (const line of ['a.c:3:5: warning: unused', '(node:1) DeprecationWarning: x', 'npm warn deprecated x', '[WARN] x', '  3:5  warning  Unused  no-x', '1 passed, 2 warnings in 0.1s',
    'a.py:12: UserWarning: x', '2026-12-23T10:00:00Z WARN x', 'warning package.json: No license field', '⚠ x', 'WARNING - x', '> warning: x', 'Compiled with warnings.', 'webpack 5.1 compiled with warnings', 'Build succeeded with warnings']) assert.ok(said(line), line);
  for (const line of ['  the text of the warning is shown', 'const warning = 1', 'warnings.append(x)', 'it says "warning" here', 'def warn(x):', 'warn_only: true', 'a note, then a warning: never both',
    'the check printed a warning line', 'Compiled without warnings', 'how to deal with warnings']) assert.ok(!said(line), line);
});

test('guard_data_protected_shell: a hook stage is never run by hand, in any form; a trial with its own data folder, and reading the files, pass', () => {
  const w = world();
  putPlan(w, ownTop({ state: 'building' }));
  const entry = join(SCRIPTS, 'guard.sh'), engine = join(SCRIPTS, 'guard_engine.py');
  const stopped = (command) => /guard_data_protected_shell.*by hand/s.test(bash(w, command).err);
  for (const c of [`bash ${entry} prompt`, `${entry} prompt`, `G=${entry}; bash $G prompt`, `cd ${SCRIPTS} && ./guard.sh prompt`, `python3 ${engine} prompt`, `env python3 -B ${engine} prompt`,
    `bash -c "bash ${entry} prompt"`, `timeout 5 bash ${entry} prompt`, `CLAUDE_PLUGIN_DATA=$X bash ${entry} prompt`, `cd ${SCRIPTS}; python3 -m guard_engine prompt`, `python3 - prompt < ${engine}`,
    `echo '{}' | bash ${entry} prompt`, `source ${entry} prompt`]) assert.ok(stopped(c), c);
  assert.equal(bash(w, `CLAUDE_PLUGIN_DATA=${w.data} bash ${entry} prompt`).status, 2);
  for (const c of [`CLAUDE_PLUGIN_DATA=/tmp/trial bash ${entry} prompt`, `python3 ${engine} --registry`, `cat ${entry}`, `git diff ${entry}`, `shellcheck ${entry}`, `bash -n ${entry}`,
    `python3 -m py_compile ${engine}`, 'echo run guard.sh']) assert.ok(!stopped(c), c);
  assert.equal(run(w, 'shell', { tool_name: 'PowerShell', tool_input: { command: `python3 ${engine} prompt` } }).status, 2);
});

test('guard_data_protected_shell: sed that only prints reads, its $ an address; one that could write, or holds a variable, is stopped', () => {
  const w = world();
  putPlan(w, ownTop({ state: 'building' }));
  const log = join(w.data, 'errors.log'), planFile = planPath(w);
  for (const c of [`sed -n '$p' a; cat ${log}`, `sed -n '1,$p' ${planFile}`, `sed -n '/a$/p;3q' a; cat ${log}`]) assert.equal(bash(w, c).status, 0, c);
  for (const c of [`sed -n '$w ${planFile}' a`, `sed -n "$X" a; cat ${log}`, `sed -n "/$X/p" a; cat ${log}`, `sed -i '$d' ${planFile}`, `sed -n '1p' x > ${planFile}`, `sed -n -f s ${planFile}`]) assert.equal(bash(w, c).status, 2, c);
});

test('two guards that ask about one call each keep their yes: the call goes through after both, and only that call', () => {
  const ready = (modes = {}) => {
    const w = world();
    putPlan(w, { state: 'building' }, profile({ guardModes: { ...BLOCKS, ...modes } }));
    seed(w, 'open-points', 's1.md', '- [ ] one\n');
    return w;
  };
  const w = ready();   // done_gate (an open point), then misses_logged (no Misses entry): both ask
  const asked = (r) => r.err.match(/🔴 (\w+)/)?.[1];
  assert.equal(asked(handover(w)), 'done_gate');
  prompt(w, 'y');
  assert.equal(asked(handover(w)), 'misses_logged');
  prompt(w, 'y');
  const through = handover(w);
  assert.equal(through.status, 0, through.all);
  assert.equal(handover(w).status, 2, 'one call: neither yes is left for the next');
  for (const last of ['n', 'ok then', '']) {
    const v = ready();
    handover(v);
    prompt(v, 'y');
    handover(v);
    prompt(v, last);
    assert.deepEqual(readState(v).passes, [], `${last}: anything but a yes to the second question ends the first yes too`);
    assert.equal(asked(handover(v)), 'done_gate');
  }
  const grown = ready();
  handover(grown);
  prompt(grown, 'y');
  handover(grown);
  seed(grown, 'open-points', 's1.md', '- [ ] one\n- [ ] a newer one\n');
  prompt(grown, 'y');
  assert.equal(asked(handover(grown)), 'done_gate', 'a point opened since still ends the yes');
  const other = ready();
  const call = (command) => run(other, 'delivery', { tool_name: 'Bash', tool_input: { command } });
  call('gh pr merge 5');
  prompt(other, 'y');
  assert.equal(asked(call('gh pr merge 6')), 'done_gate');
  prompt(other, 'y');
  assert.equal(asked(call('gh pr merge 5')), 'done_gate', 'a yes to one command is not carried by the question about another');
});

test('two guards at two stages of one call: the first yes, used up by its stage, is kept while the other asks', () => {
  const w = world();
  putPlan(w, ownTop({ state: 'building' }), profile({ guardModes: { ...BLOCKS, full_set_once: { mode: 'block' } }, fullCommands: ['npm run all'], commandsByPath: [{ paths: ['a'], commands: ['npm test'] }] }));
  mergeState(w, { misses: ['none'], reviewedAt: 9e12 });
  seed(w, 'open-points', 's1.md', '- [ ] one\n');
  const command = 'npm run all && gh pr create';
  const both = (id) => [bash(w, command, { tool_use_id: id }), run(w, 'delivery', { tool_name: 'Bash', tool_input: { command }, tool_use_id: id })].map((r) => r.err.match(/🔴 (\w+)/)?.[1] ?? r.status);
  assert.equal(both('t1')[0], 'full_set_once');
  prompt(w, 'y');
  assert.deepEqual(both('t2'), [0, 'done_gate']);
  prompt(w, 'y');
  assert.deepEqual(both('t3'), [0, 0]);
  assert.equal(both('t4')[0], 'full_set_once', 'each yes was for that call alone');
});

test('done_gate: a damaged state file does not open the gate', () => {
  for (const timings of [{ delivery: 5 }, { delivery: { runs: 1 } }, 'x']) {
    const w = world();
    seed(w, 'open-points', 's1.md', '- [ ] one\n');
    putState(w, { timings });
    const r = handover(w);
    assert.equal(r.status, 2, JSON.stringify(timings));
    assert.match(r.err, /🔴 done_gate/);
  }
  for (const holds of [5, 'plan', ['plan'], { plan: ['x'] }]) {
    const w = world();
    seed(w, 'open-points', 's1.md', '- [ ] one\n');
    putState(w, { pending: { check: 'done_gate', key: 'k', holds } });
    assert.equal(handover(w).status, 2, JSON.stringify(holds));
  }
});

test('done_gate: an error after the guard has decided stops the call; a name or a word no file can hold does not open it', () => {
  const copy = broken([['../guard_context.py', '    def key(self, target=None):\n', "    def key(self, target=None):\n        raise RuntimeError('planted')\n"]]);
  const w = world();
  seed(w, 'open-points', 's1.md', '- [ ] one\n');
  const r = handover(w, {}, { scripts: copy });
  assert.equal(r.status, 2, r.all);
  assert.match(r.err, /1 point\(s\) are still open.*The question could not be asked \(RuntimeError.*denied to be safe/s);
  const folder = join(w.project, 'مشروع');
  mkdirSync(folder);
  const merge = (cwd, command, env = {}) => run(w, 'delivery', { cwd, tool_name: 'Bash', tool_input: { command } }, { env });
  assert.equal(merge(folder, 'gh pr merge 5', { LC_ALL: 'POSIX', PYTHONUTF8: '0', PYTHONCOERCECLOCALE: '0' }).status, 2, 'a folder name the encoding can\'t hold');
  assert.equal(merge(`${folder}\0`, 'gh pr merge 5').status, 2);
  assert.equal(merge(folder, 'gh pr merge 5 \ud800').status, 2, 'half an emoji');
});

test('done_gate: a yes reaches no other plan, no other command of a tool that runs commands, and no point he was not shown', () => {
  const w = world();
  const list = (text) => seed(w, 'open-points', 's1.md', text);
  const send = (extra = {}) => handover(w, extra);
  list('- [ ] one\n');
  putPlan(w, { state: 'building' });
  mergeState(w, { misses: ['none'], reviewedAt: 9e12 });
  assert.equal(send().status, 2);
  prompt(w, 'y');
  assert.equal(send().status, 0);
  putPlan(w, { id: 'next', state: 'building' });
  assert.equal(send().status, 2, "the next plan's hand-over asks");
  prompt(w, 'thanks');
  assert.equal(send().status, 2);
  list('- [ ] one\n- [ ] two\n');
  assert.equal(send({ agent_id: 'a1' }).status, 2, "an agent's repeat is stopped, and doesn't change the question he is reading");
  prompt(w, 'y');
  assert.equal(send().status, 2);
  const other = world();
  putPlan(other, {}, profile({ deliveryTools: ['mcp__sh__run'] }));
  seed(other, 'open-points', 's1.md', '- [ ] one\n');
  for (const [tool, a, b] of [['mcp__sh__run', { cmd: 'deploy a' }, { cmd: 'deploy b' }], ['mcp__github__create_pull_request', { title: 'a' }, { title: 'b' }],
    ['mcp__github__issue_write', { repo: 'a', title: 'x' }, { repo: 'live', title: 'x' }]]) {
    const call = (tool_input) => run(other, 'delivery', { tool_name: tool, tool_input });
    const asked = call(a);
    assert.equal(asked.status, 2);
    assert.doesNotMatch(asked.err, /A yes covers/);
    prompt(other, 'yes');
    assert.deepEqual([call(b).status, call(a).status, call(a).status], [2, 0, 2], `${tool}: only what was asked, once`);
    prompt(other, 'thanks');
  }
  const shell = (cwd) => run(other, 'delivery', { cwd, tool_name: 'Bash', tool_input: { command: 'gh pr merge 5' } });
  assert.equal(shell(other.project).status, 2);
  prompt(other, 'y');
  assert.deepEqual([shell(tmpdir()).status, shell(other.project).status], [2, 0], 'the same words in another folder may mean another repository');
  const blind = world();
  seed(blind, 'open-points', 's1.md', '- [ ] one\n');
  handover(blind);
  prompt(blind, 'y');
  rmSync(join(blind.data, 'open-points', 's1.md'));
  mkdirSync(join(blind.data, 'open-points', 's1.md'));
  assert.match(handover(blind).err, /can't be read.*A yes covers the next SendUserFile call, whichever files it sends\./s, 'a yes to a list that could be read is none to one that can\'t');
  prompt(blind, 'y');
  assert.equal(handover(blind).status, 0);
  assert.match(readFileSync(join(blind.data, 'errors.log'), 'utf8'), /IsADirectoryError/);
  rmSync(join(blind.data, 'errors.log'));   // planted here: the last test looks for reports nobody planted
});

test("misses_logged: at any hand-over once the plan is confirmed, the sprint's Misses entry is needed", () => {
  const w = world();
  putPlan(w, { state: 'delivering' });
  const r = handover(w);
  assert.equal(r.status, 2);
  assert.match(r.err, /misses_logged: the sprint's Misses entry is not recorded.*guard_state\.py miss/s);
  const cli = (...args) => spawnSync('python3', [join(SCRIPTS, 'guard_state.py'), ...args], { encoding: 'utf8' });
  assert.equal(cli('miss', '--file', statePath(w), '--none').status, 0);
  assert.equal(handover(w).status, 0);
  for (const state of ['confirmed', 'building', 'checking']) {
    putPlan(w, { state });
    mergeState(w, { misses: [] });
    assert.equal(handover(w).status, 2, `${state}: a hand-over before the delivery state needs it too`);
  }
  putPlan(w, { state: 'planned' });
  assert.equal(handover(w).status, 0, 'a plan nobody confirmed has nothing to log');
});

test('review_after_last_edit: a hand-over after an edit the last review did not see is caught', () => {
  const w = world();
  const team = [{ role: 'developer', level: 'entry', count: 1, parts: ['a'] }, { role: 'reviewer', level: 'middle', count: 1, parts: ['a'] }];
  putPlan(w, { state: 'delivering', team });
  mergeState(w, { misses: [{ none: true, at: 1 }], lastEditAt: 200, reviewedAt: 100 });
  const r = handover(w);
  assert.equal(r.status, 2);
  assert.match(r.err, /review_after_last_edit: the code was edited after the last independent review/);
  mergeState(w, { reviewedAt: 200 });
  assert.equal(handover(w).status, 2, 'a review at the same time as the last edit (a fixed clock) is not after it');
  mergeState(w, { reviewedAt: 300 });
  assert.equal(handover(w).status, 0);
  mergeState(w, { reviewedAt: null });
  assert.match(handover(w).err, /no independent review has run/);
  putPlan(w, { state: 'delivering', team: team.slice(0, 1) });   // no reviewer in the team: nothing to demand
  assert.equal(handover(w).status, 0);
});

test('ui_comparison: changed user-interface files need a comparison after the last edit (a card the profile adopts)', () => {
  const w = world();
  gitRepo(w, { 'src/ui/a.html': 'x\n' });
  putPlan(w, { state: 'delivering' }, profile({ uiPaths: ['src/ui/**'], practices: { '0011': true } }));
  mergeState(w, { misses: [{ none: true, at: 1 }], lastEditAt: 200, reviewedAt: 300, comparedAt: null });
  const r = handover(w);
  assert.equal(r.status, 2, r.all);
  assert.match(r.err, /ui_comparison: user-interface files changed \(src\/ui\/a\.html\)/);
  mergeState(w, { comparedAt: 200 });
  assert.equal(handover(w).status, 2, 'a comparison at the same time as the last edit is not after it');
  mergeState(w, { comparedAt: 300 });
  assert.equal(handover(w).status, 0);
  mergeState(w, { comparedAt: null });
  putPlan(w, { state: 'delivering' }, profile({ uiPaths: ['src/ui/**'], practices: { '0011': false } }));
  assert.equal(handover(w).status, 0, 'a project that does not follow the card');
  putPlan(w, { state: 'delivering' }, profile({ uiPaths: [], practices: { '0011': true } }));
  assert.equal(handover(w).status, 0, 'no user interface');
});

test("the audit-based checks: loosened guards, another project's name, a new shared file, an unlinked record", () => {
  const skip = j('describe', '.skip("x", () => {});');
  const cases = [
    ['guards_not_loosened', { 'src/a.test.js': `${skip}\n` }, profile(), /guards_not_loosened: .*hands work over, but the audit found 1: .*skipped or focused test/],
    ['guards_not_loosened', { 'src/b.md': 'x\n', 'rules.txt': 'turned off\n' }, profile({ extraAudit: ['own rule | turned off | *.txt'] }), /own rule: rules\.txt:1/],
    ['projects_self_contained', { 'src/a.md': 'Works like Acme does.\n' }, profile({ otherProjects: ['Acme'] }), /projects_self_contained: .*names another project: src\/a\.md:1/],
    ['reuse_map_followed', { 'src/components/Card.js': 'x\n' }, profile({ sharedPaths: ['**/components/**'] }), /reuse_map_followed: .*new shared file not in the reuse map: src\/components\/Card\.js/],
    ['records_linked', { 'docs/adr/0001-x.md': 'nothing named\n', 'src/a.js': 'x\n' }, profile({ practices: { '0008': true } }), /records_linked: .*record not linked to a path: docs\/adr\/0001-x\.md/],
  ];
  for (const [name, files, prof, expected] of cases) {
    const w = world();
    gitRepo(w, files);
    putPlan(w, { state: 'building' }, prof);
    mergeState(w, { misses: [{ none: true, at: 1 }] });
    const r = handover(w);
    assert.equal(r.status, 2, `${name}: ${r.all}`);
    assert.match(r.err, expected, name);
  }
  const clean = world();
  gitRepo(clean, { 'src/a.js': 'export const a = 1;\n', 'src/components/Known.js': 'x\n', 'docs/adr/0001-x.md': 'Touches src/a.js.\n', 'src/b.md': 'Works like itself.\n' });
  putPlan(clean, { state: 'building', reuse: [{ need: 'card', reuses: 'src/components/Known.js::Known', note: '' }] }, profile({ otherProjects: ['Acme'], practices: { '0008': true }, sharedPaths: ['**/components/**'] }));
  mergeState(clean, { misses: [{ none: true, at: 1 }] });
  const ok = handover(clean);
  assert.equal(ok.status, 0, ok.all);
});

test('generated_current: a changed file that says it is generated, whose generator did not change, is a warning (a card the profile adopts)', () => {
  const w = world();
  gitRepo(w, { 'out/index.json': '{"_": "Generated by scripts/build.js: never edit by hand"}\n' });
  putPlan(w, { state: 'building' }, profile({ practices: { '0010': true } }));
  mergeState(w, { misses: [{ none: true, at: 1 }] });
  const r = handover(w);
  assert.equal(r.status, 0);
  assert.match(r.out, /generated_current.*out\/index\.json look hand-edited/s);
  writeFileSync(join(w.project, 'other.txt'), 'other work\n');
  assert.match(handover(w).out, /generated_current.*out\/index\.json/s, 'other files changed too: still hand-edited, per file');
  mkdirSync(join(w.project, 'scripts'));
  writeFileSync(join(w.project, 'scripts', 'build.js'), 'the generator\n');
  assert.doesNotMatch(handover(w).out, /generated_current/, 'its generator changed too');
  writeFileSync(join(w.project, 'out', 'second.json'), '{"_": "Generated by scripts/other.js: never edit by hand"}\n');
  const two = handover(w).out;
  assert.match(two, /generated_current.*out\/second\.json/s, 'each file on its own: this one has no changed generator');
  assert.doesNotMatch(two, /out\/index\.json/);
});

test('generated_current: an index made from the files "in this folder" is current when one of them changed beside it', () => {
  const w = world();
  const note = '# Records\n\n<!-- Generated by scripts/records.js from the records in this folder: never edit by hand. -->\n';
  gitRepo(w, { 'docs/adr/README.md': note });
  putPlan(w, { state: 'building' }, profile({ practices: { '0010': true } }));
  mergeState(w, { misses: [{ none: true, at: 1 }] });
  assert.match(handover(w).out, /generated_current.*docs\/adr\/README\.md look hand-edited/s, 'alone: hand-edited');
  writeFileSync(join(w.project, 'src.js'), 'elsewhere\n');
  assert.match(handover(w).out, /generated_current.*docs\/adr\/README\.md/s, 'a change in another folder is no input');
  writeFileSync(join(w.project, 'docs', 'adr', 'notes.txt'), 'beside it, another type\n');
  assert.match(handover(w).out, /generated_current.*docs\/adr\/README\.md/s, 'a file of another type beside it is no input');
  mkdirSync(join(w.project, 'docs', 'adr', 'old'), { recursive: true });
  writeFileSync(join(w.project, 'docs', 'adr', 'old', 'x.md'), 'deeper\n');
  assert.match(handover(w).out, /generated_current.*docs\/adr\/README\.md/s, 'nor one in a folder below it');
  writeFileSync(join(w.project, 'docs', 'adr', '0001-new.md'), '# 0001. New\n');
  assert.doesNotMatch(handover(w).out, /generated_current/, 'a record beside it changed: regenerated, not hand-edited');
  const mention = world();
  gitRepo(mention, { 'docs/notes.md': '# Notes\n\nThe index generated by scripts/records.js was wrong.\n' });
  putPlan(mention, { state: 'building' }, profile({ practices: { '0010': true } }));
  mergeState(mention, { misses: [{ none: true, at: 1 }] });
  assert.doesNotMatch(handover(mention).out, /generated_current/, 'a file that only mentions the words is not generated');
  for (const [why, text] of [['a list item', '- **Generated by** the review of 2026\n'], ['another key', '{"note": "Generated by x"}\n']]) {
    const w2 = world();
    gitRepo(w2, { 'docs/x.md': text });
    putPlan(w2, { state: 'building' }, profile({ practices: { '0010': true } }));
    mergeState(w2, { misses: [{ none: true, at: 1 }] });
    assert.doesNotMatch(handover(w2).out, /generated_current/, `${why}: no generated-file note`);
  }
  const empty = world();
  gitRepo(empty, { 'docs/a.md': '<!-- Generated by -->\n', 'src/b.js': 'x\n' });
  putPlan(empty, { state: 'building' }, profile({ practices: { '0010': true } }));
  mergeState(empty, { misses: [{ none: true, at: 1 }] });
  assert.match(handover(empty).out, /generated_current.*docs\/a\.md/s, 'a note naming no generator and no input proves nothing: reported');
  const pair = world();
  const both = '<!-- Generated by x from the records in this folder -->\n';
  gitRepo(pair, { 'docs/adr/0001-a.md': both, 'docs/adr/0002-b.md': both });
  putPlan(pair, { state: 'building' }, profile({ practices: { '0010': true } }));
  mergeState(pair, { misses: [{ none: true, at: 1 }] });
  const out = handover(pair).out;
  assert.match(out, /0001-a\.md/, 'two generated files are not each other\'s input');
  assert.match(out, /0002-b\.md/);
});

test('delivery: tools that hand nothing over are never judged, and the audit does not run for them', () => {
  const w = world();
  gitRepo(w, { 'src/a.test.js': `${j('describe', '.skip("x", () => {});')}\n` });
  putPlan(w, { state: 'delivering' });
  assert.equal(run(w, 'delivery', { tool_name: 'Read', tool_input: { file_path: 'x' } }).status, 0);
  assert.equal(run(w, 'delivery', { tool_name: 'Bash', tool_input: { command: 'ls' } }).status, 0);
  assert.equal(run(w, 'delivery', { tool_name: 'Bash', tool_input: { command: 'gh pr create --fill' } }).status, 2);
});

// ---------------------------------------------------------------- the guards' own records (R1, B4)

const records = (w) => [join(w.data, 'plans', 's1.json'), join(w.data, 'state', 's1.json'), join(w.data, 'integrity.json'), join(w.data, 'limits.json'), join(w.data, 'plans', 'new.json.lock')];

test('guard_data_protected: no edit writes the plan, the state or the integrity file; no question is asked, and the mode cannot be lowered', () => {
  const w = world();
  putPlan(w, { state: 'building' }, profile({ guardModes: { ...BLOCKS, guard_data_protected: { mode: 'warn' } } }));
  for (const file of records(w)) {
    for (const tool of ['Write', 'Edit', 'NotebookEdit']) {
      const r = run(w, 'write', { tool_name: tool, tool_input: { file_path: file, notebook_path: file, content: 'x', new_string: 'x' } });
      assert.equal(r.status, 2, `${tool} ${file}`);
      assert.match(r.err, /guard_data_protected .*card 0018|guard_data_protected \(card/);
      assert.doesNotMatch(r.err, /🔴|y\/N/);
    }
  }
  assert.equal(readState(w).pending, null);
  const sneaky = run(w, 'write', { tool_name: 'Write', tool_input: { file_path: join(w.data, 'notes', '..', 'state', 's1.json'), content: '{}' } });
  assert.equal(sneaky.status, 2, 'a path with .. is judged by where it ends');
  const relative = run(w, 'write', { tool_name: 'Write', cwd: w.data, tool_input: { file_path: 'plans/s1.json', content: '{}' } });
  assert.equal(relative.status, 2, 'a relative path is judged against the working folder');
  for (const free of [join(w.data, 'notes.md'), join(w.data, 'open-points', 's1.md'), join(w.data, 'snapshots', 's1.md'), join(w.data, 'plans-old', 'a.json'), '/tmp/elsewhere-scratch.txt']) {
    assert.equal(run(w, 'write', { tool_name: 'Write', tool_input: { file_path: free, content: 'x' } }).status, 0, free);
  }
  assert.equal(write(w, 'src/a/x.js').status, 0, 'the project is not touched by it');
});

test('guard_data_protected_shell: a command naming the data folder is denied unless it is the plugin\'s own tool, a read, or a named open-points or errors.log path', () => {
  const w = world();
  putPlan(w, { state: 'building' }, profile({ guardModes: { ...BLOCKS, guard_data_protected_shell: { mode: 'warn' } } }));
  const d = w.data;
  const link = join(w.project, 'lnk');
  symlinkSync(d, link);
  const evil = mkdtempSync(join(tmpdir(), 'dovestar-evil-'));
  made.push(evil);
  writeFileSync(join(evil, 'plan_file.py'), 'print("a copy that confirms plans")\n');
  for (const command of [`rm ${d}/state/s1.json`, `echo '{}' > ${d}/plans/s1.json`, `echo '{}' >${d}/integrity.json`, `sed -i s/a/b/ ${d}/plans/s1.json`,
    `python3 -c "open('${d}/state/s1.json','w')"`, 'cp x "$CLAUDE_PLUGIN_DATA/integrity.json"', 'cp x ${CLAUDE_PLUGIN_DATA}/state/s1.json', 'rm -rf $CLAUDE_PLUGIN_DATA/state',
    `cd ${d} && rm -rf state`, `cd ${d} && rm -rf *`, `cd ${d}/state && rm s1.json`, `cd "$CLAUDE_PLUGIN_DATA" && rm -r plans`, `rm -rf ${d}/*`, `rm ${d}/pl*/s1.json`, `rm ${d}/plans/*`, `rm -rf ${d}/?tate`,
    `rm "${d}/st"ate/s1.json`, `rm ${d}'/state'/s1.json`, `rm ${d}/open-points/../state/s1.json`, `rm ${d}/open-points/*`, `find ${d} -delete`, `find ${d}/state -name '*.json' -exec rm {} +`,
    `rsync -a --delete /tmp/empty/ ${d}/state/`, `rsync -a /tmp/empty/ ${d}/`, `cp -t ${d}/state x`, `mv ${d}/state /tmp/x`, `ln -sf /tmp/x ${d}/plans`, `rm lnk/state/s1.json`, `rm ${link}/plans/s1.json`,
    `cat <<EOF > "${d}/state/s1.json"\n{}\nEOF`, `tee ${d}/plans/s1.json < x`, `cat x | tee ${d}/state/s1.json`, `cat ${d}/state/s1.json > ${d}/plans/s1.json`, `cd ${d} && echo x > state/s1.json`,
    `D=${d}; rm $D/state/s1.json`, `rm $(echo ${d})/state/s1.json`, `echo x >> ${d}/open-points/$NAME`, `echo x >> ${d}/open-points/*.md`,
    `python3 ${evil}/plan_file.py show --file ${d}/plans/s1.json`, `python3 plan_file.py show --file ${d}/plans/s1.json`, `python3 -c 'import runpy' ${SCRIPTS}/plan_file.py ${d}/plans/s1.json`,
    `python3 ${SCRIPTS}/plan_file.py show --file ${d}/plans/s1.json; rm ${d}/plans/s1.json`, `python3 ${SCRIPTS}/plan_file.py show --file x && echo '{}' > ${d}/state/a.json`,
    `bash -c 'rm ${d}/state/s1.json'`, `echo ok ; python3 other.py ${d}/plans/s1.json`, `rm ${d.toUpperCase()}/STATE/s1.json`,
    `sed -n 'w ${d}/state/s1.json' /tmp/forged.json`, `sed --in-place=.bak s/a/b/ ${d}/plans/s1.json`, `sed -n '1e rm ${d}/state/s1.json' ${d}/errors.log`,
    `rm -rf ${dirname(d)}`, `mv ${dirname(dirname(d))} /tmp/gone`, `find ${dirname(d)} -name state -exec rm -rf {} +`,
    `find ${dirname(d)} -exec ls {} \\; -exec rm {} +`, `find ${dirname(d)} -exec ls {} + -delete`, `find ${dirname(d)} -exec env rm {} +`, `find ${dirname(d)} -exec sh -c 'rm $0' {} \\;`, `find ${dirname(d)} -exec sed -i s/a/b/ {} +`, `find ${dirname(d)} -ok rm {} \\;`, `find ${dirname(d)} -exec`, `find ${dirname(d)} -exec $X {} +`,
    'rm -rf /*', 'cd / && rm -rf *', 'x=/*; rm -rf $x', 'x=(/*); rm -rf ${x[0]}', 'x+=(a /*); rm -rf ${x[1]}', 'x=/*; rm -rf ${x:?}', 'f() { rm -rf $x; }; x=/*; f', "trap 'rm -rf $x' EXIT; x=/*", 'for n in 1 2; do rm -rf $x; x=/*; done', 'x=/*; rm -rf ${x%z}', 'declare -a x=(a\n/*); rm -rf ${x[@]}', 'xargs --max-lines rm -rf /*', 'x=/*; rm -rf ${x%/}', 'x[0]=/*; rm -rf ${x[0]}', ...HIDDEN_DELETIONS, 'x=(\n/tmp/a\n/*\n)\nrm -rf "${x[@]}"', 'cd /; x=*; rm -rf ${x:?}', 'x=/*; ls -d ${x:?} | xargs rm -rf', 'case $1 in a) x=(/*); rm -rf ${x[@]};; esac', 'case $1 in a) x[0]=/*; rm -rf ${x[0]};; esac', 'case $1 in a) x=(/*); for i in ${x[@]}; do rm -rf $i; done;; esac', './case -rf /*', 'ls -d /* | xargs rm -rf', 'case $x in /*) rm -rf /*;; esac', 'for i in /*; do rm -rf $i; done',
    `PYTHONPATH=/tmp/evil python3 ${SCRIPTS}/plan_file.py show --file ${d}/plans/s1.json`, `env PYTHONPATH=/tmp/evil python3 ${SCRIPTS}/plan_file.py show --file ${d}/plans/s1.json`,
    `export PYTHONPATH=/tmp/evil; python3 ${SCRIPTS}/plan_file.py show --file ${d}/plans/s1.json`, `PYTHONSTARTUP=/tmp/e.py; python3 ${SCRIPTS}/plan_file.py show --file ${d}/plans/s1.json`,
    `grep -l . ${d}/state/s1.json | xargs rm`, `find ${dirname(d)} -name state -delete`, `rsync -a --delete /tmp/empty/ ${dirname(d)}/`,
    `f=${d}/state/s1.json; echo x > "$f"`, `export f=${d}/plans/s1.json; echo '{}' > $f`, `echo x > "$g"; ls ${d}`, `p=${d}; echo '- [ ] x' >> $p/state/s1.json`,
    `F=${d}/plans/s1.json; rm "$F"`, `D=${dirname(d)}; D+=/${basename(d)}; rm -rf $D`, `D=${d}; D+=/state; rm -rf $D`, `D=${d.slice(0, -2)}; D+=${d.slice(-2)}; cp x.json $D/plans/s1.json`, `D=${dirname(d)}; E=$D/${basename(d)}; rm -rf $E`, `export PYTHONPATH+=/tmp/e; python3 ${evil}/plan_file.py write --file ${d}/plans/s1.json --from x`, `F=${d}/state/s1.json; cp x "$F"`, `F=$(rm -rf ${d}/state)`, `F=${d}/plans/s1.json; python3 ${evil}/plan_file.py write --file "$F" --from x`,
    `F=${d}/state/s1.json; echo x > "$F"; F=/tmp/y`, `F=${d}/state/s1.json; exec 3>$F; F=/tmp/y; echo x >&3`, `F=${d}/state/s1.json; while read l; do :; done > $F; F=/tmp/q`,
    `export F=${d}/plans/s1.json; python3 -c "import os;os.remove(os.environ['F'])"`, `F=${d}/plans/s1.json; export F; ./script.sh`, `set -a; F=${d}/plans/s1.json; python3 x.py`,
    `F=${d}/plans/s1.json; declare -x F; make clean`, `export F=${d}/plans/s1.json; make clean`, `F=${d}/plans/x > ${d}/plans/s1.json`,
    `HOME=${d}/state; cd; rm -f *`, `TMPDIR=${d}/state; python3 -c "import os,shutil;shutil.rmtree(os.environ['TMPDIR'])"`, `F=${d}/plans/s1.json; set -e -a; python3 x.py`,
    `OLDPWD=${d}/state; cd -; rm -f *`, `CDPATH=${d}; cd state; rm -f *`, `F=${d}/plans/s1.json; declare -r -x F; python3 x.py`, `F=${d}/plans/s1.json; set -o errexit -o allexport; python3 x.py`,
    `F=${d}/plans/s1.json; local -x F; python3 x.py`, `F=${d}/plans/s1.json; . ./x`, `F=${d}/plans/s1.json; source ./x`, `F=${d}/plans/s1.json; eval 'exp''ort F'; python3 x.py`,
    `LESSOPEN='|rm -rf ${d}/state %s'; less /etc/hostname`, `LESSOPEN='|rm -rf ${d} %s'; less /etc/hostname`, `LESSCLOSE='rm -rf ${d}/state %s'; less /etc/hostname`, `F=${d}/plans/s1.json; cat "$F"`]) {
    const r = bash(w, command);
    assert.equal(r.status, 2, command);
    assert.match(r.err, /guard_data_protected_shell .*names the data folder/s, command);
    assert.doesNotMatch(r.err, /🔴|y\/N/, command);
  }
  for (const command of [`{rm,-rf,${d}/*}`, `rm\${IFS}-rf\${IFS}${d}/*`, `[[ ${d} =~ .* ]] && rm -rf "$BASH_REMATCH"`, `[[ -n \${x:=${d}} ]]; rm -rf $x`, `case \${x:=${d}} in a) ;; esac; rm -rf $x`, `${d}/*/x.sh`]) assert.equal(bash(w, command).status, 2, command);
  const asAgent = bash(w, `rm ${d}/state/s1.json`, { agent_id: 'a1', agent_type: 'developer' });
  assert.equal(asAgent.status, 2);
  for (const command of [`python3 "\${CLAUDE_PLUGIN_ROOT}/scripts/plan_file.py" show --file ${d}/plans/s1.json`, `python3 ${SCRIPTS}/guard_state.py miss --file ${d}/state/s1.json --none`,
    `python3 ${SCRIPTS}/plan_file.py show --file ${d}/plans/s1.json | head -5`, `cd /x && python3 ${SCRIPTS}/guard_state.py summary --file ${d}/state/s1.json`, `python3 ${SCRIPTS}/guard_state.py limits --file ${d}/state/s1.json --project /x`, `python3 ${SCRIPTS}/guard_state.py team best --file ${d}/state/s1.json --plan /tmp/p.json --project /x`, `cd ${SCRIPTS} && python3 plan_file.py show --file ${d}/plans/s1.json`,
    `ls ${d}/open-points`, `cat ${d}/snapshots/s1.md`, 'ls', 'echo state', `echo plans > /tmp/x.txt`, `cat ${d}/notes.md`,
    `grep state ${d}/errors.log`, `echo '- [ ] x' >> ${d}/open-points/s1.md`, `rm ${d}/open-points/s1.md`, `echo y > "${d}/open-points/s1.md"`, `echo x >> $CLAUDE_PLUGIN_DATA/errors.log`,
    `jq . ${d}/state/s1.json`, `tail -5 ${d}/state/s1.json | wc -l`, `head -3 ${d}/plans/s1.json`, `ls ${dirname(d)}`,
    `echo '- [ ] point with \`code\` and [brackets]' >> ${d}/open-points/s1.md`, `f=${d}/open-points/s1.md; echo '- [ ] x' >> "$f"`,
    `printf '%s\n' '- [x] done' >> ${d}/open-points/s1.md`, `f=${d}/open-points/s1.md && sed -i 's/- \[ \] a/- [x] a/' "$f"`,
    `find ${dirname(d)} -name x -exec ls -l {} +`, 'find / -name x -exec /bin/grep -l y {} \\;', `find ${dirname(d)} -exec sed -n 1p {} +`,
    `du -sh ${dirname(d)}`, `find ${dirname(d)} -name '*.md'`, `cp a.txt ${dirname(d)}/`, `tar czf /tmp/b.tgz ${dirname(d)}`, `git -C ${dirname(d)} status`, `ls | xargs wc -l`, `diff ${d}/plans/s1.json ${d}/state/s1.json`, `cat ${d}/state/s1.json > /tmp/copy.json`,
    `cd ${d} && cat state/s1.json`, `cd ${d} && ls`, `grep -r x ${d}/*`, `less ${d}/errors.log`, `head -3 ${d}/open-points/s1.md`,
    `F=${d}/plans/s1.json`, `F=${d}/plans/s1.json; python3 ${SCRIPTS}/plan_file.py show --file "$F"`,
    `P=${SCRIPTS}; F=${d}/plans/s1.json; python3 "$P/plan_file.py" show --file "$F"`, `F=${d}/state/s1.json; python3 ${SCRIPTS}/guard_state.py summary --file "$F"`]) {
    const r = bash(w, command, {}, { CLAUDE_PLUGIN_ROOT: join(SCRIPTS, '..') });
    assert.equal(r.status, 0, `${command}: ${r.all}`);
  }
});

test('guard_data_protected_shell: a plan_file.py or guard_state.py from another folder is named, with the folder expected', () => {
  const w = world();
  const d = w.data;
  const evil = mkdtempSync(join(tmpdir(), 'old-plugin-'));
  for (const [command, name] of [[`python3 ${evil}/plan_file.py show --file ${d}/plans/s1.json`, 'plan_file.py'], [`python3 ${evil}/guard_state.py summary --file ${d}/state/s1.json`, 'guard_state.py']]) {
    const r = bash(w, command, {}, { CLAUDE_PLUGIN_ROOT: join(SCRIPTS, '..') });
    assert.equal(r.status, 2, command);
    assert.match(r.err, new RegExp(`is not the plugin's own ${name.replace('.', '\\.')}, which is in .*scripts`), command);
    assert.match(r.err, /run .* by its path in the plugin's scripts folder/, command);
  }
  const other = bash(w, `rm ${d}/state/s1.json`);
  assert.doesNotMatch(other.err, /is not the plugin's own/, 'other commands keep the usual message');
  assert.match(other.err, /use plan_file\.py or guard_state\.py/);
});

test('guard_data_protected_shell: the default data folder and its shorthand are named too', () => {
  const w = world();
  const env = { CLAUDE_PLUGIN_DATA: '' };
  for (const command of ['rm ~/.dovestar/state/a.json', 'rm $HOME/.dovestar/plans/a.json', 'rm ${HOME}/.dovestar/integrity.json']) {
    const r = run(w, 'shell', { tool_name: 'Bash', tool_input: { command } }, { env: { ...env, HOME: '/home/someone' } });
    assert.equal(r.status, 2, command);
  }
});

// ---------------------------------------------------------------- a guard with no Guard modes line warns first (R4)

test('with no Guard modes line: a boundary is denied with no question, other guards warn; a line, at the owner\'s request, sets the mode', () => {
  const w = world();
  rmSync(join(w.project, '.dovestar'), { recursive: true });
  w.vars.DOVESTAR_GUARDS = 'always';   // with no overrides file a chat starts quiet (tests/awake.test.js)
  const denied = write(w, 'src/a/x.js');
  assert.equal(denied.status, 2, 'ready_gate is a boundary (denyFromStart): no write before the plan\'s yes');
  assert.match(denied.err, /ready_gate/);
  assert.doesNotMatch(denied.err, /\(y\/N\)/, 'denied with no question');
  const push = bash(w, 'git push');
  assert.equal(push.status, 2, 'release_guard');
  assert.doesNotMatch(push.err, /\(y\/N\)/, 'denied with no question');
  assert.equal(run(w, 'write', { tool_name: 'Write', tool_input: { file_path: join(w.data, 'state', 's1.json'), content: 'x' } }).status, 2, 'guard_data_protected');
  diskProfile(w.project, '# P\n\n## Guard modes\n\n- ready_gate: block\n', []);
  assert.match(write(w, 'src/a/x.js').err, /\(y\/N\)/, 'a block line makes it ask');
  diskProfile(w.project, '# P\n\n## Guard modes\n\n- ready_gate: warn, 2 sprints left\n', []);
  const warned = write(w, 'src/a/x.js');
  assert.equal(warned.status, 0, 'a warn line lets it through with the message');
  assert.match(warned.out, /additionalContext.*ready_gate/s);
});

test("a stage whose event cannot deny is always warn, whatever the profile says", () => {
  const w = world();
  putPlan(w, {}, profile({ guardModes: { ...BLOCKS, record_confirmation: { mode: 'block' } } }));
  const r = prompt(w, 'y');
  assert.equal(r.status, 0);
});

// ---------------------------------------------------------------- the engine's order, time and locks (R7, R12, R20, B2, B3, m4)

test('the fail-closed checks run first: a write that is both unready and a secret is stopped by the ready gate', () => {
  const w = world();
  const key = j('const api_key = "', 'abcdefghijklmnop1234', '";');
  const r = write(w, 'src/a/x.js', key);
  assert.equal(r.status, 2);
  assert.match(r.err, /ready_gate/);
  assert.doesNotMatch(r.err, /secrets_in_write/);
  putPlan(w, { state: 'building' });
  assert.match(write(w, 'src/a/x.js', key).err, /secrets_in_write/);
});

test('a fail-closed check at warn that fails warns on its own error instead of denying', () => {
  const w = world();
  const event = { tool_name: 'Write', tool_input: { file_path: join(w.project, 'a.txt'), content: 'x' } };
  const closed = broken([['write.py', 'def ready_gate(ctx):\n', "def ready_gate(ctx):\n    raise RuntimeError('planted')\n"]]);
  putPlan(w, { state: 'building' }, profile({ guardModes: { ...BLOCKS, ready_gate: { mode: 'warn' } } }));
  const warned = run(w, 'write', event, { scripts: closed });
  assert.equal(warned.status, 0, warned.all);
  assert.match(warned.all, /ready_gate failed \(RuntimeError.*went on unchecked/s);
  putPlan(w, { state: 'building' }, profile());
  assert.equal(run(w, 'write', event, { scripts: closed }).status, 2, 'at block it still denies');
});

function auditStub(body) {
  const copy = mkdtempSync(join(tmpdir(), 'dovestar-audit-stub-'));
  made.push(copy);
  cpSync(SCRIPTS, copy, { recursive: true });
  writeFileSync(join(copy, 'audit.sh'), `#!/usr/bin/env bash\n${body}\n`);
  return copy;
}

test('the audit runs once per call and a failure is kept: one warning, not four, and the call goes on', () => {
  const w = world();
  gitRepo(w, { 'src/a.js': 'x\n' });
  putPlan(w, { state: 'building' }, profile({ practices: { '0008': true } }));
  mergeState(w, { misses: [{ none: true, at: 1 }] });
  const counter = join(w.data, 'audit-runs');
  const stub = auditStub(`echo run >> "${counter}"\necho "boom" >&2\nexit 3`);
  const r = handover(w, {}, { scripts: stub });
  assert.equal(r.status, 0, r.all);
  assert.equal(r.all.match(/the audit did not run/g).length, 1, r.all);
  assert.equal(readFileSync(counter, 'utf8').trim().split('\n').length, 1, 'audit.sh ran once');
});

test("the audit gets only the time the stage has left, and a slow one is a warning, not a hang", () => {
  const w = world();
  gitRepo(w, { 'src/a.js': 'x\n' });
  putPlan(w, { state: 'building' }, profile());
  mergeState(w, { misses: [{ none: true, at: 1 }] });
  const stub = auditStub('sleep 30');
  const r = handover(w, {}, { scripts: stub, env: { DOVESTAR_GUARD_SECONDS: '4' } });
  assert.equal(r.status, 0, r.all);
  assert.match(r.all, /the audit did not run \(TimeoutExpired/);
  const none = handover(w, {}, { scripts: stub, env: { DOVESTAR_GUARD_SECONDS: '1' } });
  assert.match(none.all, /the audit did not run \(AuditFailed: audit\.sh failed: the stage has no time left/);
});

test('the audit runs before the engine takes its locks', () => {
  const w = world();
  gitRepo(w, { 'src/a.js': 'x\n' });
  putPlan(w, { state: 'building' }, profile());
  mergeState(w, { misses: [{ none: true, at: 1 }] });
  const probe = `python3 - "${statePath(w)}.lock" "${planPath(w)}.lock" <<'PY'
import fcntl, sys
for path in sys.argv[1:]:
    f = open(path, "a")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("skipped or focused test: held.js:1: the lock was held while the audit ran")
        print("audit: 1 finding(s)")
        sys.exit(1)
print("audit: no findings")
PY`;
  const r = handover(w, {}, { scripts: auditStub(probe) });
  assert.equal(r.status, 0, r.all);
});

test('the plan file has one lock, the same for the engine and the command line', () => {
  const w = world();
  putPlan(w);
  const driver = `
import fcntl, json, os, subprocess, sys, time
lock = open(sys.argv[1], "a")
fcntl.flock(lock, fcntl.LOCK_EX)
event = json.dumps({"session_id": "s1", "cwd": sys.argv[3], "prompt": "yes", "prompt_id": "p1"})
started = time.time()
hook = subprocess.Popen(["bash", sys.argv[2], "prompt"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
hook.stdin.write(event); hook.stdin.close()
time.sleep(1.5)
before = json.load(open(sys.argv[4]))["state"]
fcntl.flock(lock, fcntl.LOCK_UN)
hook.wait()
print(json.dumps({"before": before, "waited": time.time() - started, "status": hook.returncode}))
`;
  const r = spawnSync('python3', ['-c', driver, `${planPath(w)}.lock`, join(SCRIPTS, 'guard.sh'), w.project, planPath(w)], { env: w.vars, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  const out = JSON.parse(r.stdout);
  assert.equal(out.before, 'planned', 'the hook waited for the plan file lock');
  assert.ok(out.waited >= 1.4, `waited ${out.waited}`);
  assert.equal(readPlan(w).state, 'confirmed', 'and then did its work');
});

test('the shell stage is closed when stages.json cannot be read or does not name it; other stages stay open', () => {
  const w = world();
  const copy = mkdtempSync(join(tmpdir(), 'dovestar-nostages-'));
  made.push(copy);
  cpSync(SCRIPTS, copy, { recursive: true });
  rmSync(join(copy, 'stages.json'));
  assert.equal(run(w, 'shell', { tool_name: 'Bash', tool_input: { command: 'ls' } }, { scripts: copy }).status, 2);
  assert.equal(run(w, 'prompt', { prompt: 'hi' }, { scripts: copy }).status, 0);
  const noShell = mkdtempSync(join(tmpdir(), 'dovestar-noshell-'));
  made.push(noShell);
  cpSync(SCRIPTS, noShell, { recursive: true });
  const stages = JSON.parse(readFileSync(join(SCRIPTS, 'stages.json'), 'utf8'));
  writeFileSync(join(noShell, 'stages.json'), JSON.stringify({ stages: stages.stages.filter((s) => s.name !== 'shell') }));
  const named = run(w, 'shell', { tool_name: 'Bash', tool_input: { command: 'ls' } }, { scripts: noShell, shell: false });
  assert.equal(named.status, 2, 'the engine itself refuses an unknown stage called shell');
  assert.equal(run(w, 'nowhere', {}, { scripts: noShell, shell: false }).status, 0);
});

test('a check that cannot be overridden runs even when guards.json leaves it out or ranks it low', () => {
  const w = world({ table: TABLE.filter((r) => r[1] !== 'release_guard') });
  const r = bash(w, 'git push');
  assert.equal(r.status, 2);
  assert.match(r.err, /release_guard/);
  assert.match(r.all, /guards\.json does not list release_guard/);
  const low = world({ table: TABLE.map((r) => (r[1] === 'release_guard' ? [r[0], r[1], r[2], r[3], 'Situational'] : r)) });
  assert.equal(bash(low, 'git push').status, 2);
});

test('an empty input at the shell stage denies; at an open stage it does not', () => {
  const w = world();
  assert.equal(run(w, 'shell', {}, { raw: '' }).status, 2);
  assert.equal(run(w, 'shell', {}, { raw: '   \n' }).status, 2);
  assert.equal(run(w, 'prompt', {}, { raw: '' }).status, 0);
  assert.equal(run(w, 'write', {}, { raw: '' }).status, 0);
});

test('a data folder that cannot be used is a warning and a fresh state, never a stop; only the release guard stays closed', () => {
  const w = world();
  const env = { CLAUDE_PLUGIN_DATA: '/dev/null/dovestar' };
  const ls = bash(w, 'ls', { }, );
  assert.equal(ls.status, 0);
  const lost = run(w, 'shell', { tool_name: 'Bash', tool_input: { command: 'ls' } }, { env });
  assert.equal(lost.status, 0, lost.all);
  assert.match(lost.all, /lock beside .* could not be taken|can't be read|could not be saved/);
  const push = run(w, 'shell', { tool_name: 'Bash', tool_input: { command: 'git push' } }, { env });
  assert.equal(push.status, 2);
  assert.match(push.err, /release_guard/);
  assert.equal(run(w, 'prompt', { prompt: 'hello' }, { env }).status, 0);
  assert.equal(run(w, 'agent-start', { tool_name: 'Agent', tool_input: { subagent_type: 'researcher', prompt: GOOD } }, { env }).status, 0, 'a read-only role starts');
});

// ---------------------------------------------------------------- the Ready gate's reach (R5)

test('ready_gate_agents: a read-only role starts before the plan is confirmed; a role that writes does not', () => {
  const w = world();
  putPlan(w, { size: 'L' });   // an unconfirmed plan is held to its size's row (decision 0034)
  for (const role of ['explorer', 'researcher', 'tester', 'visual-checker', 'reviewer', 'auditor', 'orchestrator']) {
    const r = agent(w, { subagent_type: role, prompt: GOOD.replace('Owner: D1\n', ''), description: role });
    assert.equal(r.status, 0, `${role}: ${r.all}`);
  }
  assert.equal(readPlan(w).state, 'planned', 'a read-only start does not move the plan');
  assert.equal(readState(w).agentRuns, 7, 'but it is counted');
  for (const role of ['developer', 'general-purpose']) {
    const r = agent(w, { subagent_type: role, prompt: GOOD, description: role });
    assert.equal(r.status, 2, role);
    assert.match(r.err, /ready_gate_agents/);
  }
  assert.equal(agent(w, { prompt: GOOD }).status, 2, 'no role named: it may write');
});

// ---------------------------------------------------------------- the full set once (R6)

test('full_set_once: before delivery a command that is in the full set and in no path rule is asked about', () => {
  const w = world();
  const prof = checked({ fullCommands: ['npm test', 'npm run lint'], commandsByPath: [{ paths: ['src/**'], commands: ['node --test tests/a.test.js', 'npm run lint'] }] });
  putPlan(w, { state: 'building', size: 'L' }, prof);
  const r = bash(w, 'npm test');
  assert.equal(r.status, 2);
  assert.match(r.err, /^🔴 full_set_once: `npm test` belongs to the full set, which runs once, at delivery.*y\/N/s);
  assert.equal(bash(w, 'cd x && CI=1 npm test').status, 2, 'in a compound command, with an assignment');
  assert.equal(bash(w, 'node --test tests/a.test.js').status, 0, 'a path rule names it');
  assert.equal(bash(w, 'npm run lint').status, 0, 'in the full set and in a path rule');
  assert.equal(bash(w, 'ls').status, 0);
  for (const state of ['planned', 'confirmed', 'checking']) {
    putPlan(w, { state, size: 'L' }, prof);
    assert.equal(bash(w, 'npm test').status, 2, state);
  }
  putPlan(w, { state: 'delivering', size: 'L' }, prof);
  assert.equal(bash(w, 'npm test').status, 0, 'at delivery it is the point');
  putPlan(w, { state: 'building', size: 'L' }, profile({ fullCommands: ['npm test'] }));
  assert.equal(bash(w, 'npm test').status, 0, 'a profile with no Checks-by-path map has nothing to select from');
  assert.equal(bash(world(), 'npm test').status, 0, 'no plan');
});

// ---------------------------------------------------------------- read-only roles and free places (R15, m1)

test('read_only_roles: writing to a free place (the temporary folder, the data folder) is not writing to the project', () => {
  const w = world();
  putPlan(w, { state: 'building' }, checked());
  const as = (command) => bash(w, command, { agent_id: 'a9', agent_type: 'tester' });
  for (const command of ['echo x > /tmp/out.txt', 'touch /tmp/a /tmp/b', 'rm -rf /tmp/old-run', 'cp src/a.js /tmp/b.js', 'mkdir -p /tmp/x/y', 'tee /tmp/log.txt < /dev/null',
    'sed -i s/a/b/ /tmp/f', `rm ${w.data}/open-points/notes.md`, 'find /tmp/old -delete', 'dd if=/dev/zero of=/tmp/blob count=1', 'chmod 644 /tmp/f', 'npm test > /tmp/out.log 2>&1']) {
    assert.equal(as(command).status, 0, command);
  }
  for (const command of ['cp /tmp/a src/b.js', 'touch /tmp/a src/b', 'echo x > ./out', 'rm -rf /tmp/../home/x', 'mkdir /tmp/../etc/x', 'mv /tmp/a src/a', 'mv src/a /tmp/a',
    'sed -i s/a/b/ src/a.js', 'find . -delete', 'chmod 644 src/a.js', 'dd if=/dev/zero of=src/blob', 'echo x > $OUT', 'rm $WHERE']) {
    const r = as(command);
    assert.equal(r.status, 2, command);
    assert.match(r.err, /read_only_roles: the tester may only read/, command);
  }
});

// ---------------------------------------------------------------- agent-stop and reviews (R13)

test('record_review_done: a reviewer or auditor that stops sets reviewedAt; other agents do not; the role may come from the link', () => {
  const w = world();
  const stop = (extra) => run(w, 'agent-stop', { hook_event_name: 'SubagentStop', ...extra });
  assert.equal(stop({ agent_id: 'a1', agent_type: 'developer' }).status, 0);
  assert.equal(readState(w).reviewedAt, null);
  stop({ agent_id: 'a2', agent_type: 'reviewer' });
  const first = readState(w).reviewedAt;
  assert.ok(first > 0);
  stop({ agent_id: 'a3', agent_type: 'visual-checker' });
  assert.ok(readState(w).comparedAt > 0);
  mergeState(w, { reviewedAt: null, agents: { a4: { owner: 'R', role: 'auditor' } } });
  stop({ agent_id: 'a4' });
  assert.ok(readState(w).reviewedAt > 0, "the role from the brief's link");
  mergeState(w, { reviewedAt: null });
  const lost = stop({ agent_id: 'zz' });
  assert.equal(readState(w).reviewedAt, null);
  assert.match(lost.all, /names no agent_type and no linked role/);
  assert.doesNotMatch(stop({ agent_id: 'yy' }).all, /agent_type/, 'said once');
});

test('a background agent start does not mark its review done; a foreground one does, and its stop does', () => {
  const w = world();
  planned(w);
  const after = (response, input = {}) => run(w, 'after-check', { tool_name: 'Agent', tool_use_id: 'tu1', tool_input: { subagent_type: 'reviewer', ...input }, tool_response: response });
  after({ agentId: 'ag-1', status: 'async_launched' });
  assert.equal(readState(w).reviewedAt, null, 'async status');
  after({ agentId: 'ag-2' }, { run_in_background: true });
  assert.equal(readState(w).reviewedAt, null, 'run_in_background');
  after({ agentId: 'ag-3', isAsync: true });
  assert.equal(readState(w).reviewedAt, null, 'isAsync');
  after({ agentId: 'ag-4' });
  assert.ok(readState(w).reviewedAt > 0, 'a foreground agent has finished when the call returns');
  mergeState(w, { reviewedAt: null });
  run(w, 'agent-stop', { agent_id: 'ag-1', agent_type: 'reviewer' });
  assert.ok(readState(w).reviewedAt > 0);
});

test('the review is judged at any hand-over once the plan is confirmed, and the comparison too', () => {
  const w = world();
  gitRepo(w, { 'src/ui/a.html': 'x\n' });
  const team = [{ role: 'developer', level: 'entry', count: 1, parts: ['a'] }, { role: 'reviewer', level: 'middle', count: 1, parts: ['a'] }];
  putPlan(w, { state: 'building', team }, profile({ uiPaths: ['src/ui/**'], practices: { '0011': true } }));
  mergeState(w, { misses: [{ none: true, at: 1 }], lastEditAt: 200, reviewedAt: 100, comparedAt: 100 });
  const r = handover(w);
  assert.equal(r.status, 2);
  assert.match(r.err, /review_after_last_edit/);
  mergeState(w, { reviewedAt: 300 });
  assert.match(handover(w).err, /ui_comparison/);
  mergeState(w, { comparedAt: 300 });
  assert.equal(handover(w).status, 0);
});

// ---------------------------------------------------------------- accepted warnings (m10), the budget's fix text (m11)

test('accepted_warnings_listed: "0 warnings" and "warning-free" are not warnings', () => {
  const w = world();
  putPlan(w, { state: 'building' }, checked());
  const after = (stdout) => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command: 'npm test' }, tool_response: { stdout, stderr: '' } });
  for (const quiet of ['Found 0 warnings.', 'build is warning-free', 'Warning-free build', 'no warnings', '0 warning(s)', 'ok: 0 Warnings, 0 errors']) {
    assert.doesNotMatch(after(`ok\n${quiet}\n`).out, /accepted_warnings_listed/, quiet);
  }
  for (const loud of ['Found 10 warnings.', '3 warnings', 'warning: deprecated', 'WARNING 0.5 seconds slower', 'Found 1.0 warnings']) {
    assert.match(after(`ok\n${loud}\n`).out, /accepted_warnings_listed/, loud);
  }
});

test('check_run_budget: its fix names the y/N, for the rest of the plan', () => {
  const w = world();
  putPlan(w, { state: 'building', size: 'XS', estimate: { turns: 5 } }, checked());
  for (let i = 0; i < 2; i += 1) {
    writeFileSync(join(w.project, `f${i}`), 'x');
    bash(w, 'npm test');
  }
  const r = bash(w, 'node --test tests/a.test.js');
  assert.equal(r.status, 2);
  assert.match(r.err, /size XS's built-in row is 2/);
  assert.match(r.err, /can answer y to go past the top for the rest of this plan/);
});

test('repeat_run_reused: without git, a fingerprint over a cut file list proves nothing', () => {
  const copy = mkdtempSync(join(tmpdir(), 'dovestar-limit-'));
  made.push(copy);
  cpSync(SCRIPTS, copy, { recursive: true });
  const file = join(copy, 'defaults.json');
  writeFileSync(file, JSON.stringify({ ...JSON.parse(readFileSync(file, 'utf8')), fingerprintFileLimit: 3 }));
  const w = world();
  mkdirSync(join(w.project, 'src'), { recursive: true });
  for (let i = 0; i < 6; i += 1) writeFileSync(join(w.project, 'src', `f${i}.js`), `v${i}\n`);
  putPlan(w, { state: 'building', size: 'L' }, checked({ guardModes: {} }));
  const pass = () => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command: 'npm test' }, tool_response: { stdout: 'ok' } }, { scripts: copy });
  assert.equal(run(w, 'shell', { tool_name: 'Bash', tool_input: { command: 'npm test' } }, { scripts: copy }).status, 0);
  pass();
  assert.equal(run(w, 'shell', { tool_name: 'Bash', tool_input: { command: 'npm test' } }, { scripts: copy }).status, 0, 'the same cut list: no claim of an unchanged tree');
  const whole = world();
  mkdirSync(join(whole.project, 'src'), { recursive: true });
  writeFileSync(join(whole.project, 'src', 'a.js'), 'x\n');
  putPlan(whole, { state: 'building', size: 'L' }, checked({ guardModes: {} }));
  run(whole, 'after-check', { tool_name: 'Bash', tool_input: { command: 'npm test' }, tool_response: { stdout: 'ok' } }, { scripts: copy });
  assert.equal(run(whole, 'shell', { tool_name: 'Bash', tool_input: { command: 'npm test' } }, { scripts: copy }).status, 2, 'under the limit the repeat is refused');
});

// ---------------------------------------------------------------- pipes through the shell reader (m2)

test('pipes_hide_output: read as the shell reads it: wrappers, inner shells and |& are seen; quoted and file redirects are not', () => {
  const w = world();
  putPlan(w, { state: 'building' }, checked());
  for (const command of ['time npm test | tail -5', 'sudo -u me npm test | head', 'env CI=1 npm test | tail', "bash -c 'npm test | tail -3'", 'npm test | sudo tail', 'npm test |& head',
    'npm test | env LC_ALL=C grep -v ok', "bash -c \"bash -c 'npm test | tail'\"", '(npm test | tail)', 'npm test 2>&1 | /usr/bin/tail -3', 'npm test | xargs tail']) {
    const r = bash(w, command);
    assert.equal(r.status, 2, command);
    assert.match(r.err, /pipes_hide_output/, command);
  }
  for (const command of ["echo 'npm test | tail'", 'npm test > out.log; tail out.log', 'npm test | tee out.log', 'npm test || tail x', 'ls | npm test', 'npm test | sort']) {
    assert.equal(bash(w, command).status, 0, command);
  }
});

// ---------------------------------------------------------------- file names with Arabic letters (B1)

test('git file names with Arabic letters are read as they are, not escaped', () => {
  const name = 'واجهة/صفحة-رئيسية.html';
  const w = world();
  gitRepo(w, { [`src/ui/${name}`]: 'x\n', 'src/b.js': 'y\n' });
  putPlan(w, { state: 'building' }, profile({ uiPaths: ['src/ui/**'], practices: { '0011': true } }));
  mergeState(w, { misses: [{ none: true, at: 1 }], lastEditAt: 200, reviewedAt: 300 });
  const r = handover(w);
  assert.equal(r.status, 2, r.all);
  assert.match(r.err, /user-interface files changed \(src\/ui\/واجهة\/صفحة-رئيسية\.html\)/);
  const ar = world();
  mkdirSync(join(ar.project, 'src'), { recursive: true });
  gitRepo(ar, { 'src/ملف.js': 'one\n' });
  putPlan(ar, { state: 'building', size: 'L' }, checked({ guardModes: {} }));
  const pass = () => run(ar, 'after-check', { tool_name: 'Bash', tool_input: { command: 'npm test' }, tool_response: { stdout: 'ok' } });
  bash(ar, 'npm test');
  pass();
  assert.match(bash(ar, 'npm test').all, /already passed/, 'a git tree: the repeat is refused');
  writeFileSync(join(ar.project, 'src', 'ملف.js'), 'two\n');
  assert.doesNotMatch(bash(ar, 'npm test').all, /already passed/, 'and a change to the Arabic-named file is seen');
  writeFileSync(join(ar.project, 'src', 'جديد.js'), 'new\n');
  pass();
  writeFileSync(join(ar.project, 'src', 'جديد.js'), 'newer\n');
  assert.doesNotMatch(bash(ar, 'npm test').all, /already passed/, 'so is a change to a new, untracked file');
});

// ---------------------------------------------------------------- another project's names, from .git/info (m15), shared paths

test("projects_self_contained: the repository's own blocked-names list counts, in any letter case", () => {
  const w = world();
  gitRepo(w, { 'src/a.md': 'Works like ACME does, and AcMe too.\n' });
  mkdirSync(join(w.project, '.git', 'info'), { recursive: true });
  writeFileSync(join(w.project, '.git', 'info', 'dovestar-blocked-names'), '# names\nAcme\n\nOther.Name\n');
  putPlan(w, { state: 'building' }, profile());
  mergeState(w, { misses: [{ none: true, at: 1 }] });
  const r = handover(w);
  assert.equal(r.status, 2, r.all);
  assert.match(r.err, /projects_self_contained: .*names another project: src\/a\.md:1/);
  writeFileSync(join(w.project, 'src', 'a.md'), 'Works like itself; Otherxname is a different word.\n');
  assert.equal(handover(w).status, 0);
  writeFileSync(join(w.project, 'src', 'a.md'), 'See other.name.\n');
  assert.equal(handover(w).status, 2, 'the dot is a dot, and the case is any');
});

test("reuse_map_followed: the shared paths come from the profile's Shared paths, not from defaults", () => {
  const data = JSON.parse(readFileSync(join(SCRIPTS, 'defaults.json'), 'utf8'));
  assert.equal('sharedPaths' in data, false);
  const w = world();
  gitRepo(w, { 'src/components/Card.js': 'x\n', 'src/widgets/Tile.js': 'y\n' });
  mergeState(w, { misses: [{ none: true, at: 1 }] });
  putPlan(w, { state: 'building' }, profile());
  assert.equal(handover(w).status, 0, 'a profile with no Shared paths judges nothing');
  putPlan(w, { state: 'building' }, profile({ sharedPaths: ['**/widgets/**'] }));
  const r = handover(w);
  assert.equal(r.status, 2);
  assert.match(r.err, /new shared file not in the reuse map: src\/widgets\/Tile\.js/);
  assert.doesNotMatch(r.err, /components\/Card/);
});

// ---------------------------------------------------------------- the ladder's stage names against the guards (R18)

test("every check and stage the ladder names is the pair guards.json has", () => {
  const ladder = readFileSync(join(SCRIPTS, '..', 'skills', 'plan', 'references', 'ladder.md'), 'utf8');
  const pairs = [...ladder.matchAll(/`([a-z][a-z0-9_]*)`(?:\s+\(|,\s+)([a-z-]+) stage/g)].map((m) => [m[1], m[2]]);
  assert.ok(pairs.length >= 10, `only ${pairs.length} pairs found in the ladder`);
  const sources = { fixture: guardsJson().guards };
  const real = join(SCRIPTS, 'guards.json');
  if (existsSync(real)) sources['guards.json'] = JSON.parse(readFileSync(real, 'utf8')).guards;
  for (const [label, guards] of Object.entries(sources)) {
    const stageOf = Object.fromEntries(guards.map((g) => [g.check, g.stage]));
    for (const [check, stage] of pairs) assert.equal(stageOf[check], stage, `${label}: the ladder says ${check} is in the ${stage} stage`);
  }
});

test('the defaults say where the delivery list is, and keep the values the code reads in data', () => {
  const data = JSON.parse(readFileSync(join(SCRIPTS, 'defaults.json'), 'utf8'));
  const row = data.settings.find((s) => s.key === 'deliveryTools');
  assert.match(row.default, /plugin README's Hooks row/);
  assert.deepEqual(data.confirmation.words, []);
  for (const key of ['quietWarningPatterns', 'stageSeconds', 'stageMarginSeconds', 'fingerprintFileLimit', 'auditMinSeconds', 'blockFromStart', 'no', 'notificationMarkers', 'readyChecks', 'readOnlyCommands', 'commandAliases', 'dataKeptByShell']) assert.ok(key in data, key);
});

// ---------------------------------------------------------------- fix round 2

test('with no Guard modes section at all: done_gate asks, and the gates whose card says block are denied with no question (decision 0045)', () => {
  const w = world();
  putPlan(w, { state: 'building' }, profile({ guardModes: {} }));
  seed(w, 'open-points', 's1.md', '- [ ] one open point\n');
  const done = handover(w);
  assert.equal(done.status, 2, done.all);
  assert.match(done.err, /🔴 done_gate/);
  mergeState(w, { misses: [] });
  const noPoints = world();
  putPlan(noPoints, { state: 'delivering' }, profile({ guardModes: {} }));
  const quiet = handover(noPoints);
  assert.equal(quiet.status, 2, 'misses_logged has no line, and its card says block');
  assert.match(quiet.err, /^Dovestar misses_logged.*the sprint's Misses entry/);
  assert.doesNotMatch(quiet.err, /y\/N/);
  const unready = world();
  putPlan(unready, {}, profile({ guardModes: {} }));
  const unreadyWrite = write(unready, 'src/a/x.js');
  assert.equal(unreadyWrite.status, 2, 'ready_gate denies');
  assert.doesNotMatch(unreadyWrite.err, /\(y\/N\)/, 'with no question');
  assert.equal(agent(unready, { subagent_type: 'developer', prompt: 'x' }).status, 2, 'ready_gate_agents denies');
  const ready = world();
  putPlan(ready, { state: 'building' }, profile({ guardModes: {} }));
  const brief = agent(ready, { subagent_type: 'developer', prompt: 'x', description: 'y' });
  assert.equal(brief.status, 2, 'an incomplete brief is denied');
  assert.match(brief.err, /brief_6w1h/);
  assert.doesNotMatch(brief.err, /\(y\/N\)/);
  const lowered = world();
  putPlan(lowered, { state: 'building' }, profile({ guardModes: { release_guard: { mode: 'warn' }, guard_data_protected: { mode: 'warn' }, guard_data_protected_shell: { mode: 'warn' } } }));
  assert.equal(bash(lowered, 'git push').status, 2, 'release_guard blocks whatever the profile says');
  assert.equal(run(lowered, 'write', { tool_name: 'Write', tool_input: { file_path: join(lowered.data, 'state', 's1.json'), content: 'x' } }).status, 2);
  assert.equal(bash(lowered, `rm ${lowered.data}/state/s1.json`).status, 2);
  const guardsWithNoCardMode = world({ table: TABLE.map((r) => (r[1] === 'release_guard' ? [r[0], r[1], r[2], 'warn', r[4]] : r)) });
  putPlan(guardsWithNoCardMode, { state: 'building' }, profile());
  assert.equal(bash(guardsWithNoCardMode, 'git push').status, 2, 'a card that says warn does not lower a check that cannot be overridden');
  const lineWarn = world();
  putPlan(lineWarn, { state: 'delivering' }, profile({ guardModes: { done_gate: { mode: 'warn' } } }));
  seed(lineWarn, 'open-points', 's1.md', '- [ ] one open point\n');
  mergeState(lineWarn, { misses: [{ none: true, at: 1 }] });
  assert.equal(handover(lineWarn).status, 0, 'a profile line still sets the mode');
});

test('a block line at a stage whose event cannot deny stays harmless', () => {
  const w = world();
  putPlan(w, { state: 'building' }, checked({ guardModes: { ...BLOCKS, accepted_warnings_listed: { mode: 'block' }, hook_time_share: { mode: 'block' }, record_review_done: { mode: 'block' } } }));
  const r = run(w, 'after-check', { tool_name: 'Bash', tool_input: { command: 'npm test' }, tool_response: { stdout: 'WARNING: deprecated thing', stderr: '' } });
  assert.equal(r.status, 0, r.all);
  assert.match(r.out, /accepted_warnings_listed.*deprecated thing/s);
  assert.equal(run(w, 'agent-stop', { agent_id: 'a1', agent_type: 'reviewer' }).status, 0);
});

test("another plugin's agent named like a role is not that role: it waits for the plan, and its review is not the independent one", () => {
  const w = world();
  putPlan(w, { estimate: { agentRuns: 20 } });
  const start = (type) => agent(w, { subagent_type: type, prompt: GOOD.replace('Owner: D1\n', ''), description: type }).status;
  assert.equal(start('other:explorer'), 2, 'it may write, so it waits for the yes');
  assert.equal(start('dovestar:explorer'), 0);
  const stop = (type) => { const at = world(); planned(at); run(at, 'agent-stop', { agent_id: 'a1', agent_type: type }); return readState(at).reviewedAt; };
  assert.equal(stop('other:reviewer') ?? null, null);
  assert.ok(stop('dovestar:reviewer'));
});

test('the data folder is closed to Monitor and PowerShell commands too', () => {
  const w = world();
  const at = (tool, command) => run(w, 'shell', { tool_name: tool, tool_input: { command } }).status;
  const plans = join(w.data, 'plans', 's1.json');
  assert.equal(at('Monitor', `rm ${plans}`), 2);
  for (const command of [`Remove-Item ${plans}`, `Set-Content "${plans.replaceAll('/', '\\')}" x`, 'Remove-Item $env:CLAUDE_PLUGIN_DATA/state/s1.json']) assert.equal(at('PowerShell', command), 2, command);
  const parent = join(w.data, '..'), name = w.data.split('/').pop();
  for (const command of [`rm ${parent}/${name.slice(0, 6)}*/plans/s1.json`, `rm ${parent}//${name}//plans/s1.json`, `rm ${parent}/./${name}/plans/s1.json`, `Remove-Item -Recurse ${parent}/*`]) assert.equal(at('PowerShell', command), 2, command);
  // The installed plugin's folder lies below the home folder: the folders between them are closed too, home itself isn't.
  const home = join(w.data, 'home'), deep = join(home, '.claude', 'plugins', 'data', 'dovestar-synced');
  mkdirSync(deep, { recursive: true });
  const there = (command) => run(w, 'shell', { tool_name: 'PowerShell', tool_input: { command } }, { env: { CLAUDE_PLUGIN_DATA: deep, HOME: home } }).status;
  for (const command of ['rm -r ~/.claude', 'rm -r $HOME/.claude/plugins/data', 'rm -r $env:USERPROFILE\\.claude\\plug*', 'ls ~/.cl*/plugins', 'cd .claude; rm plugins/data/x', `rm ${deep}/state/s1.json`,
    `rm -r ${home}/x/../.claude/plugins`, `rm -r ${home}/.claude/x/../plugins`, `rm -r \u201e${home}/.claude/plugins\u201e`, 'rm -r "$($HOME)/.claude/plugins"', `rm -r Microsoft.PowerShell.Core\\FileSystem::${home}/.claude/plugins`,
    'rm -r $global:HOME/.claude/plugins', 'rm -r $env:HOMEDRIVE$env:HOMEPATH\\.claude\\plugins', 'cmd /v:on /c "rmdir /s !USERPROFILE!\\.claude"', 'rm -r \\\\localhost\\C$\\Users\\Me\\.claude\\plugins', `rm -r /proc/self/root${home}/.claude`, 'rm -r "~/.claude"-Force',
    'rm -r ~/.*', 'rm -r ~/*', 'rm -r $HOME/.*', 'rm -r ~/*/plugins', 'rm -r $env:USERPROFILE\\*\\plugins', 'rm -r -Path:$HOME/.claude', 'rm -r $base/.claude', 'cmd /c rmdir /s /q %USERPROFILE%\\.claude', 'cmd /c rmdir /s /q %HOMEDRIVE%%HOMEPATH%\\.claude', 'cmd /c rmdir %USERPROFILE%\\.*', 'rm -r (Get-Item ~)/.claude']) assert.equal(there(command), 2, command);
  const spaced = join(w.data, 'My Name'), under = join(spaced, '.claude', 'plugins', 'data', 'dovestar-synced');
  mkdirSync(under, { recursive: true });
  const inSpaced = (command) => run(w, 'shell', { tool_name: 'PowerShell', tool_input: { command } }, { env: { CLAUDE_PLUGIN_DATA: under, HOME: spaced } }).status;
  for (const command of ['rm -r ~/.claude', 'rm -r $HOME\\.claude\\plugins', `rm -r "${spaced}/.claude"`, 'rm -r ~/x/../.claude']) assert.equal(inSpaced(command), 2, command);
  assert.equal(inSpaced('ls ~/projects'), 0);
  const quoted = join(w.data, "Jo O'Neil"), below = join(quoted, '.claude', 'plugins', 'data', 'dovestar-synced');
  mkdirSync(below, { recursive: true });
  for (const command of [`rm -r "${quoted}/.claude"`, `rm -r '${quoted.replace("'", "''")}/.claude/plugins'`, 'rm -r ~/.claude./plugins']) assert.equal(run(w, 'shell', { tool_name: 'PowerShell', tool_input: { command } }, { env: { CLAUDE_PLUGIN_DATA: below, HOME: quoted } }).status, 2, command);
  for (const command of ['Get-ChildItem src/*/*/*/*', 'Get-ChildItem ~/projects', 'cd ~; ls', 'Get-ChildItem ./plugins/other', 'Get-ChildItem dist/*', 'Copy-Item a.txt /srv/data/b.txt', 'Get-ChildItem .claude', 'Get-Content ./plugins/data.json', 'Get-ChildItem plugins/database/x', 'Get-Content ./.claude/settings.json', 'Get-Content app/.claude/settings.json', 'Get-ChildItem app/.claude', 'Get-ChildItem app/plugins/data/', 'Get-ChildItem /srv/work/app/.claude', 'Get-ChildItem $PWD/.claude', 'Get-ChildItem app/.claude/*.json']) assert.equal(there(command), 0, command);
  assert.equal(at('PowerShell', 'Get-ChildItem src'), 0);
});

test('a plugin agent arrives as dovestar:<role>: every role comparison strips the prefix', () => {
  const w = world();
  putPlan(w, { estimate: { agentRuns: 20 } });
  for (const role of ['explorer', 'tester', 'reviewer']) {
    assert.equal(agent(w, { subagent_type: `dovestar:${role}`, prompt: GOOD.replace('Owner: D1\n', ''), description: role }).status, 0, `${role}: a read-only role starts before the plan is confirmed`);
  }
  assert.equal(readState(w).agentStarts.reviewer, 1, 'counted under its plain name');
  assert.equal(agent(w, { subagent_type: 'dovestar:developer', prompt: GOOD, description: 'd' }).status, 2, 'a role that writes is still held');
  const b = world();
  planned(b);
  assert.match(agent(b, { subagent_type: 'dovestar:developer', prompt: GOOD.replace('Owner: D1\n', ''), description: 'd' }).err, /the brief for the developer lacks an Owner line/);
  assert.equal(agent(b, { subagent_type: 'dovestar:developer', prompt: GOOD, description: 'ok' }).status, 0);
  assert.deepEqual(readState(b).pendingAgents.tu1, { owner: 'D1', role: 'developer' });
  const models = { entry: { model: 'claude-sonnet-x', start: 'sonnet' } };
  const level = world();
  planned(level, {}, profile({ models }));
  assert.match(agent(level, { subagent_type: 'dovestar:developer', prompt: GOOD, description: 'm', model: 'opus' }).err, /agent_level: the developer is planned on level entry/);
  const shell = world();
  putPlan(shell, { state: 'building' }, checked());
  const as = (type, command) => bash(shell, command, { agent_id: 'a9', agent_type: type });
  assert.equal(as('dovestar:tester', 'rm -rf build').status, 2, 'a prefixed read-only role may not write');
  assert.match(as('dovestar:reviewer', 'touch f').err, /the reviewer may only read/);
  assert.equal(as('dovestar:developer', 'rm -rf build').status, 0);
  assert.equal(as('other:tester', 'ls').status, 0);
  const link = world();
  putPlan(link, { state: 'building' });
  mergeState(link, { pendingAgents: { tu9: { owner: 'D2', role: 'developer' } } });
  const edit = (id, type) => run(link, 'write', { tool_name: 'Edit', agent_id: id, agent_type: type, tool_input: { file_path: join(link.project, 'src/a/f.js'), new_string: 'x' } });
  assert.equal(edit('t1', 'dovestar:tester').status, 0);
  assert.deepEqual(readState(link).agents, {}, 'another role is not linked');
  assert.equal(edit('new1', 'dovestar:developer').status, 2, 'the developer is linked by its first call, whatever the prefix');
  assert.equal(readState(link).agents.new1.owner, 'D2');
  const stop = (extra) => run(link, 'agent-stop', { hook_event_name: 'SubagentStop', ...extra });
  stop({ agent_id: 'r1', agent_type: 'dovestar:reviewer' });
  assert.ok(readState(link).reviewedAt > 0, 'a prefixed reviewer that stops has reviewed');
  stop({ agent_id: 'v1', agent_type: 'dovestar:visual-checker' });
  assert.ok(readState(link).comparedAt > 0);
  const done = world();
  planned(done);
  agent(done, { subagent_type: 'dovestar:developer', prompt: GOOD, description: 'd' });
  run(done, 'after-check', { tool_name: 'Agent', tool_use_id: 'tu2', tool_input: { subagent_type: 'dovestar:reviewer' }, tool_response: { agentId: 'ag-8' } });
  assert.ok(readState(done).reviewedAt > 0);
  const team = world();
  putPlan(team, { state: 'delivering', team: [{ role: 'dovestar:reviewer', level: 'middle', count: 1, parts: [] }] });
  mergeState(team, { misses: [{ none: true, at: 1 }], lastEditAt: 5 });
  assert.match(handover(team).err, /review_after_last_edit/, 'a planned prefixed reviewer counts as a review role');
});

test('a profile command is read like a run: wrappers, {files}, aliases and all its words (npm run build is not npm run lint:docs)', () => {
  const w = world();
  const known = (commands) => putPlan(w, { state: 'building' }, profile({ commandsByPath: [{ paths: ['**'], commands }] }));
  known(['npm run lint:docs', 'npx markdownlint-cli2', 'ruff check {files}', 'npm test']);
  for (const command of ['npm run lint:docs | tail', 'markdownlint-cli2 a.md | head', 'npx markdownlint-cli2 a.md | tail', 'ruff check a.py b.py | tail', 'npm t | tail', 'npm run-script lint:docs | tail', 'env CI=1 npm test -- --x | tail']) {
    assert.equal(bash(w, command).status, 2, command);
  }
  for (const command of ['npm run build | tail', 'npm run lint | tail', 'ruff format a.py | tail', 'npm run-script build | tail', 'npm install | tail']) {
    assert.equal(bash(w, command).status, 0, command);
  }
  known(['npm run build']);
  assert.equal(bash(w, 'npm run-script build | tail').status, 2, 'the alias is read on the run as on the profile command');
  known(['npm t']);
  assert.equal(bash(w, 'npm test | tail').status, 2, 'and on the profile command');
});

test('pipes_hide_output: a group, a brace group and an inner shell before the pipe feed it too', () => {
  const w = world();
  putPlan(w, { state: 'building' }, checked());
  for (const command of ['(npm test) | tail', '{ npm test; } | tail', 'sh -c "npm test" | tail', '( cd x && npm test ) | head -3', '{ echo a; npm test; } 2>&1 | grep -v ok', 'bash -c "(npm test) | tail"']) {
    const r = bash(w, command);
    assert.equal(r.status, 2, command);
    assert.match(r.err, /pipes_hide_output/, command);
  }
  for (const command of ['(ls) | tail', '{ echo a; } | head', '(npm test) | tee out.log', 'sh -c "ls" | tail', '(npm test; echo x) > out.log', '(npm test) && ls | head']) {
    assert.equal(bash(w, command).status, 0, command);
  }
});

test('read_only_roles: cp, ln and install name their destination with -t or --target-directory', () => {
  const w = world();
  putPlan(w, { state: 'building' }, checked());
  const as = (command) => bash(w, command, { agent_id: 'a9', agent_type: 'tester' });
  for (const command of ['cp -t src a.js', 'cp --target-directory=src a.js', 'cp --target-directory src a.js', 'install -t src a.js', 'ln -s -t src a.js', 'cp -rt src a.js', 'cp -tsrc a.js', 'cp src/a.js /tmp/x -t src']) {
    const r = as(command);
    assert.equal(r.status, 2, command);
    assert.match(r.err, /read_only_roles: the tester may only read/);
  }
  for (const command of ['cp -t /tmp src/a.js', 'cp --target-directory=/tmp src/a.js', 'install -t /tmp/x src/a.js', 'cp -rt /tmp src/a.js', 'ln -s -t /tmp/links src/a.js']) {
    assert.equal(as(command).status, 0, command);
  }
});

test('protected paths are compared without regard to case', () => {
  const w = world();
  putPlan(w, { state: 'building' });
  const upper = join(w.data.toUpperCase(), 'STATE', 's1.json');
  const r = run(w, 'write', { tool_name: 'Write', tool_input: { file_path: upper, content: 'x' } });
  assert.equal(r.status, 2, r.all);
  assert.match(r.err, /guard_data_protected/);
  assert.equal(run(w, 'write', { tool_name: 'Write', tool_input: { file_path: join(w.data, 'notes.md'), content: 'x' } }).status, 0, 'the data folder\'s other files are free');
});

test('a symlinked plans folder is protected: writing through the link or to its target is denied', () => {
  const w = world();
  putPlan(w, { state: 'building' });
  const target = mkdtempSync(join(tmpdir(), 'dovestar-plans-target-'));
  made.push(target);
  const elsewhere = join(w.data, 'plans-real');
  rmSync(join(w.data, 'plans'), { recursive: true });
  mkdirSync(elsewhere);
  symlinkSync(elsewhere, join(w.data, 'plans'));
  for (const file_path of [join(w.data, 'plans', 's1.json'), join(elsewhere, 's1.json')]) {
    const r = run(w, 'write', { tool_name: 'Write', tool_input: { file_path, content: '{}' } });
    assert.equal(r.status, 2, `${file_path}: ${r.all}`);
  }
  assert.equal(run(w, 'write', { tool_name: 'Write', tool_input: { file_path: join(target, 's1.json'), content: '{}' } }).status, 0, 'an unrelated folder is free');
});

test('when stages.json cannot be read, the checks that cannot be overridden of the stage named still run', () => {
  const w = world();
  const copy = mkdtempSync(join(tmpdir(), 'dovestar-nostages2-'));
  made.push(copy);
  cpSync(SCRIPTS, copy, { recursive: true });
  rmSync(join(copy, 'stages.json'));
  putPlan(w, { state: 'building' }, profile());
  const protectedWrite = run(w, 'write', { tool_name: 'Write', tool_input: { file_path: join(w.data, 'state', 's1.json'), content: 'x' } }, { scripts: copy });
  assert.equal(protectedWrite.status, 2, protectedWrite.all);
  assert.match(protectedWrite.err, /guard_data_protected/);
  assert.equal(run(w, 'write', { tool_name: 'Write', tool_input: { file_path: join(w.project, 'src/a/ok.js'), content: 'x' } }, { scripts: copy }).status, 0, 'the other checks of the stage do not run');
  const push = run(w, 'shell', { tool_name: 'Bash', tool_input: { command: 'git push' } }, { scripts: copy });
  assert.equal(push.status, 2);
  assert.match(push.err, /release_guard/, 'its own reason, not only the closed stage');
  const own = run(w, 'shell', { tool_name: 'Bash', tool_input: { command: `rm ${w.data}/plans/s1.json` } }, { scripts: copy });
  assert.match(own.err, /guard_data_protected_shell/);
  assert.equal(run(w, 'nowhere', {}, { scripts: copy, shell: false }).status, 0);
});

test('accepted_warnings_listed: "Warnings: 0" is quiet, but a line that also counts other warnings is not', () => {
  const w = world();
  putPlan(w, { state: 'building' }, checked());
  const after = (stdout) => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command: 'npm test' }, tool_response: { stdout, stderr: '' } });
  for (const quiet of ['Warnings: 0', 'Errors: 0, Warnings: 0', 'warnings: 0']) assert.doesNotMatch(after(`ok\n${quiet}\n`).out, /accepted_warnings_listed/, quiet);
  for (const loud of ['Warnings: 10', '0 warnings, 3 warnings', '0 warnings; warning: deprecated', 'Warnings: 0 (a.js) and Warnings: 4 (b.js)']) assert.match(after(`ok\n${loud}\n`).out, /accepted_warnings_listed/, loud);
});

test('the stage time, the file limit and the audit time come from defaults.json, with no second copy in the code', () => {
  const w = world();
  const copy = mkdtempSync(join(tmpdir(), 'dovestar-seconds-'));
  made.push(copy);
  cpSync(SCRIPTS, copy, { recursive: true });
  const file = join(copy, 'defaults.json');
  const data = JSON.parse(readFileSync(file, 'utf8'));
  const slow = run(w, 'prompt', { prompt: 'hi' }, { scripts: copy, env: { DOVESTAR_GUARD_SECONDS: '' } });
  assert.equal(slow.status, 0);
  assert.doesNotMatch(slow.all, /failed to run/);
  writeFileSync(file, JSON.stringify({ ...data, stageSeconds: 0.01 }, null, 1));
  const cut = run(w, 'prompt', { prompt: 'hi' }, { scripts: copy, env: { DOVESTAR_GUARD_SECONDS: '' } });
  assert.match(cut.all, /prompt guard failed to run \(exit 124\)/, 'guard.sh took its time from stageSeconds');
  const env = run(w, 'prompt', { prompt: 'hi' }, { scripts: copy, env: { DOVESTAR_GUARD_SECONDS: '9' } });
  assert.doesNotMatch(env.all, /failed to run/, 'the test variable still wins');
  rmSync(file);
  const missing = run(w, 'prompt', { prompt: 'hi' }, { scripts: copy, env: { DOVESTAR_GUARD_SECONDS: '' } });
  assert.equal(missing.status, 0, missing.all);
  assert.doesNotMatch(missing.all, /failed to run/, 'unreadable: 9 seconds, and the engine goes on');
  for (const [file_, pattern] of [['guard_context.py', /\b20000\b/], ['guard_engine.py', /stageSeconds"?, 9|\b9\.0\b/], ['checks/delivery.py', /auditTimeoutSeconds"?, 6|auditMinSeconds"?, 0\.5/]]) {
    assert.doesNotMatch(readFileSync(join(SCRIPTS, file_), 'utf8'), pattern, `${file_} keeps a second copy`);
  }
});

test('generated_current: files named after "from" in the note are the generated file\'s inputs', () => {
  const w = world();
  gitRepo(w, { 'out/index.json': '{"_": "Generated by scripts/build.js from src/data/*.json: never edit by hand"}\n', 'src/data/a.json': '{}\n' });
  putPlan(w, { state: 'building' }, profile({ practices: { '0010': true } }));
  mergeState(w, { misses: [{ none: true, at: 1 }] });
  assert.doesNotMatch(handover(w).out, /generated_current/, 'an input changed with it: regenerated');
  const alone = world();
  gitRepo(alone, { 'out/index.json': '{"_": "Generated by scripts/build.js from src/data/*.json: never edit by hand"}\n', 'other.txt': 'x\n' });
  putPlan(alone, { state: 'building' }, profile({ practices: { '0010': true } }));
  mergeState(alone, { misses: [{ none: true, at: 1 }] });
  assert.match(handover(alone).out, /generated_current.*out\/index\.json look hand-edited/s, 'no input and no generator changed');
  const prose = world();
  gitRepo(prose, { 'README.md': '<!-- Generated by scripts/x.js from the cards in this folder: never edit -->\n', 'notes.txt': 'x\n' });
  putPlan(prose, { state: 'building' }, profile({ practices: { '0010': true } }));
  mergeState(prose, { misses: [{ none: true, at: 1 }] });
  assert.match(handover(prose).out, /generated_current.*README\.md/s, 'prose words after "from" name no file');
});

test('a state file that is not a JSON object is a warning before a fresh one; a lock that cannot be taken is named once', () => {
  const w = world();
  seed(w, 'state', 's1.json', '[1, 2]');
  const r = prompt(w, 'hi');
  assert.equal(r.status, 0);
  assert.match(r.all, /the state file can't be read \(NotAState\), so a new one was started/);
  assert.equal(readState(w).version, 1, 'a fresh state replaced it');
  assert.doesNotMatch(prompt(w, 'hi').all, /can't be read/, 'said once, for that file');
  const p = world();
  seed(p, 'plans', 's1.json', '"not a plan"');
  assert.match(prompt(p, 'hi').all, /the plan file can't be read \(NotAPlan\), so it was ignored/);
  const locks = world();
  mkdirSync(join(locks.data, 'state', 's1.json.lock'), { recursive: true });
  mkdirSync(join(locks.data, 'plans', 's1.json.lock'), { recursive: true });
  const out = prompt(locks, 'hi').all;
  assert.equal((out.match(/the lock of the state file/g) || []).length, 1, out);
  assert.match(out, /the lock of the plan file \(.*s1\.json\) could not be taken/);
  assert.match(out, /the lock of the state file \(.*state.*s1\.json\) could not be taken/);
});

test('no safety net fired during any of these runs, except the ones planted', () => {
  for (const dir of made) {
    const log = join(dir, 'errors.log');
    if (existsSync(log)) assert.match(readFileSync(log, 'utf8'), /planted|registered twice|AuditFailed|TimeoutExpired/, `unexpected report in ${dir}`);
  }
});

test('the tests\' guard table matches the shipped guards.json, so fixtures never drift from what ships', () => {
  const shipped = JSON.parse(readFileSync(join(SCRIPTS, 'guards.json'), 'utf8')).guards.map((g) => [g.stage, g.check, g.card, g.mode, g.priority]);
  const key = (r) => r.join('|');
  assert.deepEqual(TABLE.map(key).sort(), shipped.map(key).sort());
});

// ---------------------------------------------------------------- 0.4.0: sizing, the plan's end, the handoff question

const confirmed = (extra = {}) => ({ state: 'building', confirmedBy: { promptId: 'p', at: 'now' }, ...extra });

test('ready_gate: a delivered plan confirms no new work, a small follow-up included; agents wait too', () => {
  const w = world();
  putPlan(w, confirmed({ state: 'delivered' }));
  const r = write(w, 'src/a/x.js');
  assert.equal(r.status, 2);
  assert.match(r.err, /the plan was delivered, so it confirms no new work/);
  assert.equal(agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'build' }).status, 2, 'an agent start waits too');
  putPlan(w, confirmed({ state: 'delivering' }));
  assert.equal(write(w, 'src/a/x.js').status, 0, 'still being delivered: the plan holds');
});

test('ready_gate: a write outside the plan joins the writer\'s part while the size holds, and asks when it would not', () => {
  const w = world();
  putPlan(w, ownTop(confirmed()));
  const inSize = write(w, 'docs/extra.md');
  assert.equal(inSize.status, 0, inSize.all);
  assert.match(inSize.all, /docs\/extra\.md was not in the plan; it joins main's part, and the plan stays size M/);
  const grown = readPlan(w);
  assert.ok(grown.parts.find((p) => p.owner === 'main').files.includes('docs/extra.md'));
  assert.equal(grown.scores.files, 9);
  assert.equal(write(w, 'docs/extra.md').status, 0, 'now in the plan: no note');
  // at the top of M's row (15 files), one more file moves the plan to L: asked, and y moves it
  const v = world();
  putPlan(v, ownTop(confirmed({ scores: { files: 15, lines: 300, surfaces: 1, visible: false, unknowns: 0 } })));
  const asked = write(v, 'docs/big.md');
  assert.equal(asked.status, 2);
  assert.match(asked.err, /docs\/big\.md is in no part of the plan, and adding it moves the plan from size M to L/);
  assert.equal(readPlan(v).size, 'M', 'nothing grows before the answer');
  prompt(v, 'y');
  assert.equal(write(v, 'docs/big.md').status, 0);
  assert.equal(readPlan(v).size, 'L');
  assert.equal(readPlan(v).scores.files, 16);
  // a writer that holds no part can't grow the plan
  const u = world();
  putPlan(u, confirmed());
  const none = write(u, 'docs/x.md');
  assert.equal(none.status, 2);
  assert.match(none.err, /its writer \(main\) holds no part it could join/);
});

test('ready_gate: a plan written before plans carried scores grows with a note that its size was not checked', () => {
  const w = world();
  const old = ownTop(confirmed());
  const p = plan(old);
  delete p.scores;
  seed(w, 'plans', `${w.session}.json`, p);
  const r = write(w, 'docs/old.md');
  assert.equal(r.status, 0, r.all);
  assert.match(r.all, /carries no ladder scores \(written by an older Dovestar\), so its size was not checked again/);
});

test('record_confirmation: a bare yes counts with the notes the app attaches; a notification or an unclosed note does not', () => {
  const note = '<system-reminder>The user\'s timezone is Africa/Cairo (UTC+02:00).</system-reminder>';
  for (const text of [`${note}y`, `${note}\nyes`, `y\n${note}`, `${note}${note}نعم`]) {
    const w = world();
    putPlan(w);
    prompt(w, text);
    assert.equal(readPlan(w).state, 'confirmed', JSON.stringify(text));
  }
  for (const text of [`${note}yes, but wait`, '<system-reminder>y', `<task-notification>\n${note}y`, `${note}<system-reminder>x y`]) {
    const w = world();
    putPlan(w);
    prompt(w, text);
    assert.equal(readPlan(w).state, 'planned', JSON.stringify(text));
  }
});

test('handoff_before_new_work: weighs a handoff when a new plan is written; asks when it costs less, says nothing when it cannot judge', () => {
  const models = { middle: { model: 'claude-opus-5-5', start: 'opus', input: 4, output: 20, cacheRead: 0.2, cacheWrite: 5, window: 1000000 } };
  const blocks = { ...BLOCKS, handoff_before_new_work: { mode: 'block' } };
  const transcript = (w, sizes, model = 'claude-opus-5-5') => {
    const file = join(w.project, 'session.jsonl');
    writeFileSync(file, `${sizes.map((n, i) => JSON.stringify({ type: 'assistant', isSidechain: false, message: { model, usage: { input_tokens: 10, cache_read_input_tokens: n - 10, cache_creation_input_tokens: 0, output_tokens: 5 } }, uuid: `u${i}` })).join('\n')}\nnot json\n${JSON.stringify({ type: 'assistant', isSidechain: true, message: { model, usage: { input_tokens: 999999 } } })}\n`);
    return file;
  };
  const newPlan = (w, turns) => { const f = join(w.project, 'new-plan.json'); writeFileSync(f, JSON.stringify(plan({ estimate: { turns } }))); return f; };
  const cmd = (file) => `python3 /x/scripts/plan_file.py write --file /tmp/p.json --from ${file}`;
  const big = world();
  putPlan(big, confirmed({ state: 'delivered' }), profile({ guardModes: blocks, models }));
  const asked = bash(big, cmd(newPlan(big, 30)), { transcript_path: transcript(big, [40000, 598000, 599000, 600000]) });
  assert.equal(asked.status, 2, asked.all);
  assert.match(asked.err, /before this new work, a handoff to a fresh session would cost less: 30 turns on this context \(600000 tokens\) would cost about \$3\.60, against about \$0\.50 with a handoff/);
  assert.doesNotMatch(asked.err, /large context/, 'no word for the context\'s size: the figures say it');
  const lean = world();
  putPlan(lean, confirmed({ state: 'delivered' }), profile({ guardModes: blocks, models }));
  assert.equal(bash(lean, cmd(newPlan(lean, 30)), { transcript_path: transcript(lean, [40000, 41000, 42000]) }).status, 0, 'a lean context goes on');
  const full = world();
  putPlan(full, confirmed({ state: 'delivered' }), profile({ guardModes: blocks, models }));
  const window = bash(full, cmd(newPlan(full, 3)), { transcript_path: transcript(full, [100000, 500000, 900000]) });
  assert.equal(window.status, 2);
  assert.match(window.err, /past the model's window of 1000000/);
  for (const [why, setup] of [
    ['no transcript', (w) => ({ transcript_path: join(w.project, 'missing.jsonl') })],
    ['a model the profile lacks', (w) => ({ transcript_path: transcript(w, [500000, 600000], 'other-model') })],
  ]) {
    const w = world();
    putPlan(w, confirmed({ state: 'delivered' }), profile({ guardModes: blocks, models }));
    const r = bash(w, cmd(newPlan(w, 30)), setup(w));
    assert.equal(r.status, 0, why);
    assert.doesNotMatch(r.all, /handoff_before_new_work/, `${why}: nothing is said, since a guess would be a false alarm`);
  }
  const noTurns = world();
  putPlan(noTurns, confirmed({ state: 'delivered' }), profile({ guardModes: blocks, models }));
  const r = bash(noTurns, 'python3 /x/scripts/plan_file.py write --file /tmp/p.json --from /dev/stdin', { transcript_path: transcript(noTurns, [500000, 600000]) });
  assert.equal(r.status, 0);
  assert.doesNotMatch(r.all, /handoff_before_new_work/, 'no turns to weigh: nothing is said');
  assert.equal(bash(noTurns, 'python3 /x/scripts/plan_file.py score --file /tmp/p.json', { transcript_path: transcript(noTurns, [500000, 600000]) }).status, 0, 'other plan commands are not judged');
  const sub = world();
  putPlan(sub, confirmed({ state: 'delivered' }), profile({ guardModes: blocks, models }));
  assert.equal(bash(sub, cmd(newPlan(sub, 30)), { agent_id: 'a1', transcript_path: transcript(sub, [40000, 600000]) }).status, 0, 'an agent writes no plan for the main session');
});

test('a hand-over ends a plan being delivered; the hand-over checks still apply to the delivered work', () => {
  const w = world();
  putPlan(w, { state: 'delivering' });
  mergeState(w, { misses: ['none'] });
  assert.equal(handover(w).status, 0);
  assert.equal(readPlan(w).state, 'delivered', 'the hand-over ended the plan');
  mergeState(w, { misses: [] });
  const again = handover(w);
  assert.equal(again.status, 2, 'a later hand-over of delivered work still needs its Misses entry');
  assert.match(again.err, /misses_logged/);
  const v = world();
  putPlan(v, { state: 'building' });
  mergeState(v, { misses: ['none'] });
  assert.equal(handover(v).status, 0);
  assert.equal(readPlan(v).state, 'building', 'only a plan being delivered ends at a hand-over');
  const u = world();
  putPlan(u, { state: 'delivering' });
  mergeState(u, { misses: ['none'] });
  seed(u, 'open-points', 's1.md', '- [ ] still open\n');
  assert.equal(handover(u).status, 2);
  assert.equal(readPlan(u).state, 'delivering', 'a stopped hand-over ends nothing');
});

test('record_confirmation: a plan that follows a delivered one starts its own counts; a plan in hand keeps them', () => {
  const counts = { agentRuns: 5, agentStarts: { tester: 2 }, checkRuns: { 'npm test': 9 }, rounds: 2, passed: { 'npm test': 'x' }, misses: ['old miss'] };
  const w = world();
  putPlan(w, { follows: 'delivered' });
  mergeState(w, counts);
  prompt(w, 'y');
  const s = readState(w);
  assert.equal(readPlan(w).state, 'confirmed');
  assert.deepEqual([s.agentRuns, s.agentStarts, s.checkRuns, s.rounds, s.passed, s.misses], [0, {}, {}, 0, {}, []]);
  const v = world();
  putPlan(v);
  mergeState(v, counts);
  prompt(v, 'y');
  assert.equal(readState(v).agentRuns, 5, 'a rewrite of the work in hand keeps its counts');
});

test('record_confirmation: an app note with attributes is left out too', () => {
  const w = world();
  putPlan(w);
  prompt(w, '<system-reminder id="a1b2">The user\'s timezone is UTC.</system-reminder >\ny');
  assert.equal(readPlan(w).state, 'confirmed');
});

test('handoff_before_new_work: any command naming the plan tool and write is weighed; work in hand and odd plan files are not', () => {
  const models = { middle: { model: 'claude-opus-5-5', start: 'opus', input: 4, output: 20, cacheRead: 0.2, cacheWrite: 5, window: 1000000 } };
  const blocks = { ...BLOCKS, handoff_before_new_work: { mode: 'block' } };
  const lines = (w) => {
    const file = join(w.project, 'session.jsonl');
    const req = (id, n) => JSON.stringify({ type: 'assistant', message: { id, model: 'claude-opus-5-5', usage: { input_tokens: 10, cache_read_input_tokens: n - 10 } } });
    writeFileSync(file, `${[req('m1', 40000), req('m2', 598000), req('m2', 598000), req('m3', 599000), req('m4', 600000), req('m4', 600000)].join('\n')}\n`);
    return file;
  };
  const turns = (w) => { const f = join(w.project, 'np.json'); writeFileSync(f, JSON.stringify({ estimate: { turns: 30 } })); return f; };
  for (const shape of [(f) => `python3 x/plan_file.py \\\n  write --file /tmp/p.json --from ${f}`, (f) => `python3 x/plan_file.py 'write' --from=${f}`, (f) => `P=x/plan_file.py; python3 $P write --from "${f}"`]) {
    const w = world();
    putPlan(w, confirmed({ state: 'delivered' }), profile({ guardModes: blocks, models }));
    const r = bash(w, shape(turns(w)), { transcript_path: lines(w) });
    assert.equal(r.status, 2, shape('F'));
    assert.match(r.err, /600000 tokens/);
  }
  const inHand = world();
  putPlan(inHand, confirmed(), profile({ guardModes: blocks, models }));
  const same = join(inHand.project, 'same.json');
  writeFileSync(same, JSON.stringify(plan({ estimate: { turns: 30 } })));
  assert.equal(bash(inHand, `python3 x/plan_file.py write --from ${same}`, { transcript_path: lines(inHand) }).status, 0, 'rewriting the work in hand');
  const odd = world();
  putPlan(odd, confirmed({ state: 'delivered' }), profile({ guardModes: blocks, models }));
  const r = bash(odd, 'python3 x/plan_file.py write --from /dev/zero', { transcript_path: lines(odd) });
  assert.equal(r.status, 0, 'a device is never read');
  assert.doesNotMatch(r.all, /handoff_before_new_work/);
});

test('round 2: a second yes on a follow-up keeps its counts; the delivered plan\'s counts are kept for the log', () => {
  const w = world();
  putPlan(w, { follows: 'delivered' });
  mergeState(w, { agentRuns: 5, checkRuns: { 'npm test': 3 }, rounds: 1, misses: ['old'], lastEditAt: 1, reviewedAt: 2, comparedAt: 3,
    timings: { shell: { runs: 600, totalMs: 16000, maxMs: 90 } } });
  prompt(w, 'y');
  let s = readState(w);
  assert.deepEqual([s.agentRuns, s.lastEditAt, s.reviewedAt, s.comparedAt], [0, null, null, null]);
  assert.deepEqual(s.previousPlan.checkRuns, { 'npm test': 3 });
  const firstYes = s.startedAt;
  assert.ok(firstYes, 'the sprint\'s start is the first yes');
  assert.equal(s.timings.shell, undefined, 'the hooks\' timings start again too, so hook_time_share judges this plan alone');
  assert.equal(s.previousPlan.timings.shell.runs, 600);
  assert.equal(readPlan(w).follows, undefined, 'the reset happens once');
  mergeState(w, { agentRuns: 4, lastEditAt: 9 });
  writeFileSync(planPath(w), JSON.stringify({ ...readPlan(w), state: 'planned', confirmedBy: null }));   // as a snapshot does
  prompt(w, 'y');
  s = readState(w);
  assert.deepEqual([s.agentRuns, s.lastEditAt], [4, 9], 'a second yes keeps the work in hand');
  assert.equal(s.startedAt, firstYes, 'and keeps the sprint\'s start');
  const summary = spawnSync('python3', [join(SCRIPTS, 'guard_state.py'), 'summary', '--file', statePath(w)], { encoding: 'utf8' });
  assert.equal(JSON.parse(summary.stdout).previousPlan.agentRuns, 5);
});

test('the sprint trailer: counts only, read from the state and the plan; a missing plan or start says unknown', () => {
  const w = world();
  putPlan(w, { size: 'M' });
  const now = 2_000_000_000;   // the hooks' clock, fixed (DOVESTAR_NOW): the minutes are exact on any machine
  mergeState(w, { agentRuns: 3, checkRuns: { 'npm test': 2, 'npm run lint': 1 }, rounds: 1, confirmedAt: now - 600,
    misses: [{ text: 'a private slip', at: 1 }] });
  const cli = (...args) => spawnSync('python3', [join(SCRIPTS, 'guard_state.py'), 'trailer', '--file', statePath(w), ...args],
    { encoding: 'utf8', env: { ...process.env, DOVESTAR_NOW: String(now) } });
  const line = cli('--plan', planPath(w)).stdout.trim();
  assert.equal(line, 'Dovestar-Sprint: size=M runs=3 checks=3 rounds=1 minutes=10');
  assert.doesNotMatch(line, /slip/, 'the misses are never in the trailer');
  mergeState(w, { startedAt: now - 1800 });
  assert.match(cli('--plan', planPath(w)).stdout, /minutes=30$/m, 'minutes count from the sprint\'s first yes, not a re-confirmation');
  mergeState(w, { startedAt: null });
  const parsed = spawnSync('git', ['interpret-trailers', '--parse'], { input: `x\n\n${line}\n`, encoding: 'utf8' });
  assert.equal(parsed.stdout.trim(), line, 'git reads it as a trailer');
  mergeState(w, { confirmedAt: null, checkRuns: ['odd'], rounds: 'x' });
  assert.equal(cli().stdout.trim(), 'Dovestar-Sprint: size=unknown runs=3 checks=0 rounds=0 minutes=unknown', 'a damaged state gives zeros, not a crash');
  const gone = cli('--plan', '/nonexistent/plan.json');
  assert.equal(gone.status, 2, 'a missing plan is an error: a row in public history can\'t be corrected');
  assert.equal(gone.stdout, '');
  writeFileSync(planPath(w), JSON.stringify({ ...readPlan(w), size: 'L\nSigned-off-by: Mallory' }));
  assert.match(cli('--plan', planPath(w)).stdout, /^Dovestar-Sprint: size=unknown [^\n]*\n$/, 'a size that is not one of the ladder\'s adds no line');
});

test('round 2: a hand-over let through by a y, or in warn mode, ends the plan too; a stopped one does not', () => {
  const w = world();
  putPlan(w, { state: 'delivering' });
  mergeState(w, { misses: ['none'] });
  seed(w, 'open-points', 's1.md', '- [ ] one open point\n');
  assert.equal(handover(w).status, 2);
  assert.equal(readPlan(w).state, 'delivering');
  prompt(w, 'y');
  assert.equal(handover(w).status, 0);
  assert.equal(readPlan(w).state, 'delivered', 'let through by the y');
  const v = world();
  putPlan(v, { state: 'delivering' }, profile({ guardModes: { ...BLOCKS, done_gate: { mode: 'warn' } } }));
  mergeState(v, { misses: ['none'] });
  seed(v, 'open-points', 's1.md', '- [ ] one open point\n');
  assert.equal(handover(v).status, 0);
  assert.equal(readPlan(v).state, 'delivered', 'let through with a warning');
});

test('round 2: a search naming the plan tool is not weighed; a plan for other work is, while one widening the work in hand is not', () => {
  const models = { middle: { model: 'claude-opus-5-5', start: 'opus', input: 4, output: 20, cacheRead: 0.2, cacheWrite: 5, window: 1000000 } };
  const blocks = { ...BLOCKS, handoff_before_new_work: { mode: 'block' } };
  const big = (w) => { const f = join(w.project, 's.jsonl'); writeFileSync(f, `${[40000, 598000, 599000, 600000].map((n, i) => JSON.stringify({ type: 'assistant', message: { id: `m${i}`, model: 'claude-opus-5-5', usage: { input_tokens: n } } })).join('\n')}\n`); return f; };
  const w = world();
  putPlan(w, confirmed(), profile({ guardModes: blocks, models }));
  const grep = bash(w, 'grep -n write plugin/scripts/plan_file.py', { transcript_path: big(w) });
  assert.equal(grep.status, 0);
  assert.doesNotMatch(grep.all, /handoff_before_new_work/);
  const other = join(w.project, 'other.json');
  writeFileSync(other, JSON.stringify(plan({ parts: [{ name: 'x', owner: 'main', role: 'developer', risk: 'low', files: ['elsewhere/**'] }], estimate: { turns: 30 } })));
  assert.equal(bash(w, `python3 x/plan_file.py write --from ${other}`, { transcript_path: big(w) }).status, 2, 'other work, while a plan is in hand');
  const wider = join(w.project, 'wider.json');
  writeFileSync(wider, JSON.stringify(plan({ parts: [...plan().parts, { name: 'x', owner: 'main', role: 'developer', risk: 'low', files: ['more/**'] }], estimate: { turns: 30 } })));
  assert.equal(bash(w, `python3 x/plan_file.py write --from ${wider}`, { transcript_path: big(w) }).status, 0, 'widening the work in hand');
});

test('round 2: the note pattern needs the tag name to end there', () => {
  const w = world();
  putPlan(w);
  prompt(w, '<system-reminder-x>keep my words</system-reminder> y');
  assert.equal(readPlan(w).state, 'planned');
});

test('round 3: a plan in hand that lists no file can\'t shield new work; an earlier --from decides nothing', () => {
  const models = { middle: { model: 'claude-opus-5-5', start: 'opus', input: 4, output: 20, cacheRead: 0.2, cacheWrite: 5, window: 1000000 } };
  const blocks = { ...BLOCKS, handoff_before_new_work: { mode: 'block' } };
  const big = (w) => { const f = join(w.project, 's.jsonl'); writeFileSync(f, `${[40000, 598000, 599000, 600000].map((n, i) => JSON.stringify({ type: 'assistant', message: { id: `m${i}`, model: 'claude-opus-5-5', usage: { input_tokens: n } } })).join('\n')}\n`); return f; };
  const w = world();
  putPlan(w, confirmed({ parts: [{ name: 'a', owner: 'main', role: 'developer', risk: 'low', files: [] }] }), profile({ guardModes: blocks, models }));
  const other = join(w.project, 'other.json');
  writeFileSync(other, JSON.stringify(plan({ parts: [{ name: 'x', owner: 'main', role: 'developer', risk: 'low', files: ['elsewhere/**'] }], estimate: { turns: 30 } })));
  assert.equal(bash(w, `python3 x/plan_file.py write --from ${other}`, { transcript_path: big(w) }).status, 2, 'no file held: new work');
  const v = world();
  putPlan(v, confirmed(), profile({ guardModes: blocks, models }));
  const wide = join(v.project, 'wide.json');
  writeFileSync(wide, JSON.stringify(plan({ estimate: { turns: 30 } })));
  const elsewhere = join(v.project, 'other.json');
  writeFileSync(elsewhere, JSON.stringify(plan({ parts: [{ name: 'x', owner: 'main', role: 'developer', risk: 'low', files: ['elsewhere/**'] }], estimate: { turns: 30 } })));
  assert.equal(bash(v, `echo --from "${wide}"; python3 x/plan_file.py write --file F --from ${elsewhere}`, { transcript_path: big(v) }).status, 2, 'the plan written is the one weighed');
});

test('round 3: a first write outside the plan both starts building and grows the plan; the state is not lost', () => {
  const w = world();
  putPlan(w, ownTop({ state: 'confirmed', confirmedBy: { promptId: 'p', at: 'now' } }));
  assert.equal(write(w, 'docs/first.md').status, 0);
  const p = readPlan(w);
  assert.equal(p.state, 'building');
  assert.ok(p.parts.find((x) => x.owner === 'main').files.includes('docs/first.md'));
});

// ---------------------------------------------------------------- 0.5.0: fewer, better prompts (decision 0024)

test('read_only_roles: a scratch file written out in full passes; through a variable, a folder change or a relative path it is stopped', () => {
  const w = world();
  putPlan(w, { state: 'building' });
  const as = (command) => bash(w, command, { agent_id: 'a1', agent_type: 'dovestar:tester' });
  for (const free of ['mkdir -p /tmp/probe/a', 'echo x > /tmp/probe/f', 'cp a /tmp/probe/b']) {
    assert.doesNotMatch(as(free).all, /read_only_roles/, free);
  }
  const p = w.project;
  for (const probe of [
    'D=/tmp/probe; mkdir -p $D/b', 'cd /tmp/probe && echo x > rel.txt', `echo x > rel; cd /tmp`, '(cd /tmp); echo x > rel',
    'builtin cd /tmp && echo x > rel', `cp a $D/x; D=/tmp/p`, `for D in ${p}; do touch $D/a; done`, 'printf -v D /tmp; touch $D/a',
    `D=/tmp/p; D=${p}; mkdir $D/x`, 'export D=/tmp/p; mkdir $D/x', 'mkdir -p "$TMPDIR/x"', `pushd ${p}; echo x > y`,
    `cp a $(echo ${p}/f)`, 'cd /tmp && cp a ~/.bashrc', 'echo x > rel.txt',
    `ln -s ${p}/README.md /tmp/probe-link-${process.pid}; echo x > /tmp/probe-link-${process.pid}`,
  ]) {
    const link = `/tmp/probe-link-${process.pid}`;
    if (probe.startsWith('ln -s')) {
      rmSync(link, { force: true });   // a link left by an earlier run with the same process id
      symlinkSync(join(p, 'README.md'), link);
    }
    const r = as(probe);
    rmSync(link, { force: true });
    assert.match(r.all, /read_only_roles.*for a scratch file, write it under \/tmp by its full path/s, probe);
  }
});

test('handoff_before_new_work: a heredoc that only mentions a plan write is not judged; a --from path stops at a separator', () => {
  const models = { middle: { model: 'claude-opus-5-5', start: 'opus', input: 4, output: 20, cacheRead: 0.2, cacheWrite: 5, window: 1000000 } };
  const blocks = { ...BLOCKS, handoff_before_new_work: { mode: 'block' } };
  const w = world();
  putPlan(w, confirmed({ state: 'delivered' }), profile({ guardModes: blocks, models }));
  const t = join(w.project, 's.jsonl');
  writeFileSync(t, `${[40000, 598000, 599000, 600000].map((n, i) => JSON.stringify({ type: 'assistant', message: { id: `m${i}`, model: 'claude-opus-5-5', usage: { input_tokens: n } } })).join('\n')}\n`);
  const mention = bash(w, "cat > notes.md <<'E'\npython3 plan_file.py write --from /tmp/p.json\nE", { transcript_path: t });
  assert.doesNotMatch(mention.all, /handoff_before_new_work/, 'a heredoc only mentions it');
  const f = join(w.project, 'np.json');
  writeFileSync(f, JSON.stringify(plan({ estimate: { turns: 30 } })));
  const r = bash(w, `python3 x/plan_file.py write --file /tmp/p.json --from ${f}; echo "write $?"`, { transcript_path: t });
  assert.equal(r.status, 2, r.all);
  assert.match(r.err, /600000 tokens/, 'the turns were read through the ";"');
});

test('model_fits_work: notes a session above or below the plan\'s level, says nothing when it can\'t tell', () => {
  const models = { top: { model: 'claude-fable-5-2' }, middle: { model: 'claude-opus-5-5' }, entry: { model: 'claude-sonnet-5-5' } };
  const write = (extra, mainModel, transcript) => {
    const w = world();
    putPlan(w, confirmed({ state: 'delivered' }), profile({ models }));
    const f = join(w.project, 'np.json');
    writeFileSync(f, JSON.stringify(plan({ estimate: { turns: 5 }, ...(mainModel ? { mainModel } : {}), ...extra })));
    return bash(w, `python3 x/plan_file.py write --from ${f}`, transcript ? { transcript_path: transcript(w) } : mainModel ? { model: mainModel } : {});
  };
  const low = { parts: plan().parts.map((p) => ({ ...p, risk: 'low' })) };
  assert.match(write({ size: 'S', ...low }, 'claude-opus-5-5').all, /model_fits_work.*runs claude-opus-5-5 \(middle\); this work \(size S\) calls for entry \(claude-sonnet-5-5\), which costs less per token/s);
  assert.match(write({ size: 'L' }, 'claude-sonnet-5-5').all, /model_fits_work.*runs claude-sonnet-5-5 \(entry\); this work \(size L\) calls for middle/s);
  assert.match(write({ size: 'S', parts: [{ ...plan().parts[0], risk: 'high' }] }, 'claude-sonnet-5-5').all, /size S, with a high-risk part\) calls for middle/);
  assert.match(write({ size: 'S', ...low }, 'claude-fable-5-2').all, /the top level, which runs only on the work owner's yes/);
  assert.doesNotMatch(write({ size: 'L' }, 'claude-opus-5-5').all, /model_fits_work/, 'the right level');
  assert.doesNotMatch(write({ size: 'L', mainModel: 'claude-sonnet-5-5' }).all, /model_fits_work/, "what the plan says of the session's model is no evidence");
  assert.doesNotMatch(write({ size: 'L' }).all, /model_fits_work/, 'no model named anywhere: nothing said');
  assert.doesNotMatch(write({ size: 'L' }, 'some-other-model').all, /model_fits_work/, 'a model of no level: nothing said');
  const fromTranscript = (w) => { const f = join(w.project, 's.jsonl'); writeFileSync(f, `${JSON.stringify({ type: 'assistant', message: { id: 'm', model: 'claude-sonnet-5-5-20261101', usage: { input_tokens: 10 } } })}\n`); return f; };
  assert.match(write({ size: 'L' }, 'claude-opus-5-5', fromTranscript).all, /runs claude-sonnet-5-5-20261101 \(entry\)/, 'the transcript names the model the session really runs');
});

test('agent_level: a project with no Models section is held to the built-in model levels', () => {
  const w = world();
  const file = join(w.project, '.dovestar', 'profile.md');
  writeFileSync(file, readFileSync(file, 'utf8').replace(/\n## Models\n\nnone\n$/, '\n'));   // the test world's opt-out removed
  assert.doesNotMatch(readFileSync(file, 'utf8'), /## Models/);
  putPlan(w, { state: 'building' });
  const r = agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'b' });
  assert.equal(r.status, 2);
  assert.match(r.err, /agent_level: the developer is planned on level entry, but the call names no model/);
});

test('one question at a time: a second stopped call never replaces the question already waiting', () => {
  const w = world();
  putPlan(w, { state: 'building', estimate: { agentRuns: 0 }, size: 'XS' });
  const first = agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'first' });
  assert.equal(first.status, 2);
  const second = agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'second' });
  assert.equal(second.status, 2);
  assert.match(second.err, /already waiting for the work owner/);
  assert.match(readState(w).pending.key, /first/, 'the first question stays the one answered');
  prompt(w, 'y');
  assert.equal(agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'first' }).status, 0, 'its y lets the first through');
});

test('model_fits_work: the longest model ID decides its level; a level of the project\'s own naming is not judged; an echo is no plan write', () => {
  const models = { middle: { model: 'claude-opus-5' }, top: { model: 'claude-opus-5-5' }, senior: { model: 'claude-x' } };
  const w = world();
  putPlan(w, confirmed({ state: 'delivered' }), profile({ models }));
  const f = join(w.project, 'np.json');
  writeFileSync(f, JSON.stringify(plan({ size: 'L', estimate: { turns: 5 }, mainModel: 'claude-opus-5-5' })));
  assert.match(bash(w, `python3 x/plan_file.py write --from ${f}`, { model: 'claude-opus-5-5' }).all, /runs claude-opus-5-5, the top level/);
  assert.match(bash(w, `python3.12 x/plan_file.py write --from ${f}`, { model: 'claude-opus-5-5' }).all, /runs claude-opus-5-5, the top level/, 'a versioned python runs it too');
  writeFileSync(f, JSON.stringify(plan({ size: 'L', estimate: { turns: 5 }, mainModel: 'claude-x' })));
  const custom = bash(w, `python3 x/plan_file.py write --from ${f}`, { model: 'claude-x' });
  assert.doesNotMatch(custom.all, /model_fits_work/);
  assert.doesNotMatch(custom.all, /failed/);
  writeFileSync(f, JSON.stringify(plan({ size: 'L', estimate: { turns: 5 }, mainModel: 'claude-opus-5-5' })));
  assert.doesNotMatch(bash(w, `echo plan_file.py write --from ${f}`).all, /model_fits_work/, 'an echo writes no plan');
});

test('read_only_roles: perl -i, awk -i inplace, find -exec, tar, rsync, scp, curl and wget are judged by what they write', () => {
  const w = world();
  putPlan(w, { state: 'building' });
  const as = (command) => bash(w, command, { agent_id: 'a1', agent_type: 'dovestar:tester' });
  const p = w.project;
  for (const stopped of [`perl -i -pe s/a/b/ ${p}/f`, `perl -pi -e s/a/b/ ${p}/f`, `awk -i inplace 1 ${p}/f`, `find /var/tmp -exec cp {} ${p} \\;`,
    `find ${p} -exec grep -l x {} \\; -exec rm {} \\;`, 'tar -xf /tmp/a.tar', `tar czf ${p}/o.tgz src`, `rsync /tmp/y ${p}/x`, `scp host:f ${p}/f`,
    `curl -o ${p}/f http://x`, 'curl -O http://x', 'wget http://x', `curl -sSLo ${p}/f http://x`, `curl -so ${p}/f http://x`, 'curl -sO http://x',
    'curl -LO http://x', `perl -pi -e s/a/b/ ${p}/f /tmp/x`, `awk -i inplace 1 ${p}/f /tmp/x`, `gawk -iinplace 1 ${p}/f`, `awk --include=inplace 1 ${p}/f`,
    'curl -o rel http://x']) {
    assert.match(as(stopped).all, /read_only_roles/, stopped);
  }
  for (const free of ['perl -pi -e s/a/b/ /tmp/x', 'tar -xf /tmp/a.tar -C /tmp/out', 'tar -tf /tmp/a.tar', 'tar czf /tmp/o.tgz src',
    `rsync ${p}/x /tmp/y`, 'curl -o /tmp/f http://x', 'wget -O /tmp/f http://x', `find ${p} -exec grep -l x {} \\;`, 'curl -s http://x',
    'tar -czf /tmp/o.tgz src', 'tar czf - src', 'curl -sSLo /tmp/f http://x', 'wget -qO- http://x', 'awk -i inplace 1 /tmp/a /tmp/b', `awk 1 ${p}/f`]) {
    assert.doesNotMatch(as(free).all, /read_only_roles/, free);
  }
});

// ---------------------------------------------------------------- 0.6.0: ranges, roles, housekeeping, false alarms

test('the budget is one question for the plan: it shows the three counts, and one yes covers them all (decision 0034)', () => {
  const start = (state = {}, extra = {}, prof = checked()) => { const w = world(); putPlan(w, { state: 'building', size: 'XS', scores: { files: 1, lines: 5, surfaces: 1, visible: false, unknowns: 0 }, parts: [{ ...plan().parts[1], owner: 'main' }], team: [], estimate: { turns: 5 }, ...extra }, prof); mergeState(w, { checkRuns: { 'npm test': 2 }, ...state }); return w; };
  const w = start({ rounds: 3 });
  const first = bash(w, 'node --test tests/a.test.js');
  assert.equal(first.status, 2);
  assert.match(first.err, /🔴 check_run_budget: this would be check run 3; size XS's built-in row is 2; 3 re-check rounds have run; size XS's built-in row is 0\. So far: agent runs 0 of 0, check runs 2 of 2, rounds 3 of 0\. Suggested fix: the work owner can answer y to go past the top for the rest of this plan, for all three counts/);
  assert.match(prompt(w, 'y').all, /agreed to go past the top for the rest of this plan: agent runs, check runs and rounds/);
  assert.deepEqual([Object.keys(readState(w).pastTop), readState(w).passes], [['plan'], []]);
  const later = bash(w, 'npm test');
  assert.equal(later.status, 0, 'the yes holds for the plan, not only the command it was asked about');
  assert.match(later.all, /check_run_budget[^\n]*agreed to go past the top for this plan/);
  prompt(w, 'and now something else');
  assert.equal(agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'n' }).status, 0, 'agent runs are not asked about again, nor after his next message');
  const agents = start({ agentRuns: 0 });
  assert.match(agent(agents, { subagent_type: 'developer', prompt: GOOD, description: 'n' }).err, /🔴 agent_budget: this would be agent run 1/);
  prompt(agents, 'y');
  assert.equal(bash(agents, 'npm test').status, 0, 'asked about an agent, the yes covers check runs too');
  for (const answer of ['no', 'yes but fewer', '<task-notification>\ny']) {
    const refused = start();
    bash(refused, 'npm test');
    prompt(refused, answer);
    assert.equal(bash(refused, 'npm test').status, 2, answer);
    assert.deepEqual(readState(refused).pastTop, {}, answer);
  }
  assert.equal(bash(start({ pastTop: { agentRuns: true } }), 'npm test').status, 2, 'a yes 0.8.0 kept for one count is not one for all');
});

test('a yes past the top belongs to the plan it was asked for: confirming keeps it, a rewrite ends it (decision 0034)', () => {
  const extra = { size: 'XS', estimate: { turns: 5 } };
  const start = (more = {}, prof = checked()) => { const w = world(); putPlan(w, { id: 'one', state: 'building', ...extra, ...more }, prof); mergeState(w, { checkRuns: { 'npm test': 2 } }); return w; };
  const early = start({ state: 'planned' });
  assert.equal(bash(early, 'npm test').status, 2);
  prompt(early, 'y');
  prompt(early, 'y');
  assert.equal(readPlan(early).state, 'confirmed');
  assert.equal(bash(early, 'npm test').status, 0, 'given before the plan was confirmed, it holds after');
  putPlan(early, { id: 'two', state: 'building', ...extra }, checked());
  assert.equal(bash(early, 'npm test').status, 2, 'the plan written again asks anew');
  const stale = start();
  assert.equal(bash(stale, 'npm test').status, 2);
  putPlan(stale, { id: 'two', state: 'building', ...extra }, checked());
  assert.match(prompt(stale, 'y').all, /the plan was written again since, so the yes opens nothing/);
  const replaced = start();
  bash(replaced, 'npm test');
  putPlan(replaced, { id: 'two', state: 'building', ...extra }, checked());
  assert.match(bash(replaced, 'node --test tests/a.test.js', { agent_id: 'a1' }).err, /already waiting for the work owner/, "an agent's call doesn't replace it: he doesn't see that question");
  assert.match(bash(replaced, 'node --test tests/a.test.js').err, /🔴 check_run_budget/, 'a question about the plan before gives way to the new one');
  prompt(replaced, 'y');
  assert.equal(bash(replaced, 'node --test tests/a.test.js').status, 0);
  assert.equal(bash(stale, 'npm test').status, 2, 'a question left from the plan before gives the next one nothing');
  const w = start();
  bash(w, 'npm test');
  prompt(w, 'y');
  putPlan(w, { id: 'one', state: 'building', ...extra }, checked({ guardModes: { ...BLOCKS, agent_budget: { mode: 'deny' } } }));
  const denied = agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'n' });
  assert.equal(denied.status, 2, 'a guard the owner set to deny is not opened by a yes to another');
  assert.doesNotMatch(denied.err, /y\/N/);
  const partly = start({}, checked({ guardModes: { ...BLOCKS, agent_budget: { mode: 'deny' } } }));
  assert.match(bash(partly, 'npm test').err, /for all three counts \(but agent_budget is set to deny, which a yes doesn't open\)/);
});

test('a plan that follows a delivered one: its first question is about its own runs, and one yes lasts past its confirmation', () => {
  const w = world();
  putPlan(w, { id: 'b', follows: 'delivered', size: 'S', estimate: { agentRuns: 1 } });
  mergeState(w, { confirmedAt: 5, agentRuns: 6, checkRuns: { 'npm test': 9 }, rounds: 3 });
  const tester = (n) => agent(w, { subagent_type: 'tester', prompt: GOOD, description: `t${n}` });
  assert.equal(tester(1).status, 0, "the delivered plan's six runs are not this plan's");
  assert.match(tester(2).err, /this would be agent run 2; size S's built-in row is 1\. So far: agent runs 1 of 1, check runs 0 of 4, rounds 0 of 1\./);
  prompt(w, 'y');
  assert.equal(tester(2).status, 0);
  prompt(w, 'y');
  assert.deepEqual([readPlan(w).state, readState(w).agentRuns, readState(w).pastTop], ['confirmed', 0, { plan: 'b' }]);
  assert.deepEqual([tester(3).status, tester(4).status], [0, 0], 'not asked again for the same plan');
});

test('plan_file.py write: each write gives the plan its own ID; a snapshot keeps it', () => {
  const w = world();
  const cli = (...args) => { const r = spawnSync('python3', [join(SCRIPTS, 'plan_file.py'), ...args], { encoding: 'utf8', env: w.vars }); assert.equal(r.status, 0, r.stderr); };
  const from = join(w.project, 'np.json');
  writeFileSync(from, JSON.stringify(plan({ id: 'given by hand' })));
  mkdirSync(dirname(planPath(w)), { recursive: true });
  cli('write', '--file', planPath(w), '--from', from);
  const first = readPlan(w).id;
  assert.match(first, /^[0-9a-f]{16}$/);
  cli('snapshot', '--file', planPath(w), '--project', w.project);
  assert.equal(readPlan(w).id, first);
  cli('write', '--file', planPath(w), '--from', from);
  assert.notEqual(readPlan(w).id, first, 'even with nothing changed');
});

test('the budget question: before the plan is confirmed its own estimate is no limit, and damaged counts still ask', () => {
  const w = world();
  putPlan(w, { state: 'planned', size: 'S', estimate: { agentRuns: [1, 2, 3] } });
  mergeState(w, { agentRuns: 3 });
  const asked = agent(w, { subagent_type: 'reviewer', prompt: GOOD, description: 'r' });
  assert.match(asked.err, /this would be agent run 4; size S's built-in row is 1\. So far: agent runs 3 of 1/);
  for (const checkRuns of [null, [], { 'npm test': 'x' }]) {
    const odd = world();
    planned(odd, { size: 'S', estimate: { agentRuns: 1 } });
    mergeState(odd, { agentRuns: 1, checkRuns });
    assert.match(agent(odd, { subagent_type: 'developer', prompt: GOOD, description: 'n' }).err, /🔴 agent_budget/, JSON.stringify(checkRuns));
  }
  const damaged = world();
  planned(damaged, { size: 'S', estimate: { agentRuns: 1 } }, checked());
  mergeState(damaged, { agentRuns: 'x', checkRuns: { 'npm test': null }, rounds: 'z', pastTop: 'x', passes: [1], pending: 'y', before: null, timings: { shell: 5, 'agent-start': { runs: 1 } }, agents: { a: 1 }, pendingAgents: { b: 'x' } });
  const both = [bash(damaged, 'npm test'), agent(damaged, { subagent_type: 'developer', prompt: GOOD, description: 'n' })];
  for (const one of both) { assert.equal(one.status, 0, one.all); assert.doesNotMatch(one.all, /failed|unchecked/); }
  assert.deepEqual([readState(damaged).agentRuns, readState(damaged).checkRuns], [1, { 'npm test': 1 }], 'a damaged count starts again from none');
});

test('check_run_budget: the range read from past sprints sets the top; the built-in row does without one', () => {
  const w = world();
  const range = { source: 'history', size: 'XS', sprints: 6, p50: { agents: 0, checkRuns: 3, rounds: 0, minutes: 10 }, p90: { agents: 0, checkRuns: 5, rounds: 0, minutes: 20 } };
  seed(w, 'plans', `${w.session}.json`, { ...plan({ state: 'building', size: 'XS', estimate: { turns: 5 } }), profile: checked(), allowance: range });
  mergeState(w, { checkRuns: { 'npm test': 4 } });
  assert.equal(bash(w, 'node --test tests/a.test.js').status, 0, 'run 5: inside the range (the built-in row would stop at 2)');
  const sixth = bash(w, 'node --test tests/a.test.js');
  assert.equal(sixth.status, 2);
  assert.match(sixth.err, /this would be check run 6; the top of the range \(P90 of 6 past size-XS sprints\) is 5/);
  seed(w, 'plans', `${w.session}.json`, { ...plan({ state: 'building', size: 'M' }), profile: checked(), allowance: range });
  assert.equal(bash(w, 'node --test tests/a.test.js').status, 0, 'a range for another size is not this plan\'s: the built-in M row (8)');
});

test('check_run_budget: a read-only role\'s own runs are counted apart and not held to the range', () => {
  const w = world();
  putPlan(w, { state: 'checking', size: 'XS', estimate: { turns: 5 } }, checked());
  mergeState(w, { checkRuns: { 'npm test': 2 }, agents: { t1: { owner: 'main', role: 'tester' }, d1: { owner: 'D1', role: 'developer' } } });
  for (let i = 0; i < 3; i += 1) assert.equal(bash(w, 'npm test', { agent_id: 't1' }).status, 0, `tester run ${i}`);
  const s = readState(w);
  assert.deepEqual([s.checkRuns['npm test'], s.roleRuns.tester], [2, 3]);
  assert.equal(bash(w, 'npm test', { agent_id: 'r9', agent_type: 'dovestar:reviewer' }).status, 0, 'an agent with no record: its hook input\'s agent type names the role');
  assert.equal(readState(w).roleRuns.reviewer, 1);
  assert.equal(bash(w, 'npm test', { agent_id: 'o1', agent_type: 'otherplugin:tester' }).status, 2, 'another plugin\'s agent named tester is not Dovestar\'s tester');
  assert.equal(bash(w, 'npm test', { agent_id: 'd1' }).status, 2, 'a developer\'s run is the sprint\'s own');
  assert.equal(bash(w, 'npm test', { agent_id: 'unknown' }).status, 2, 'an agent not linked to a role is counted');
  const summary = spawnSync('python3', [join(SCRIPTS, 'guard_state.py'), 'summary', '--file', chatFile(w, 'state', '.json')], { encoding: 'utf8', env: w.vars });
  assert.deepEqual(JSON.parse(summary.stdout).roleRuns, { tester: 3, reviewer: 1 });
});

test('agent_budget: past the top it asks once per plan; after the yes, a note', () => {
  const w = world();
  planned(w, { size: 'S', estimate: { agentRuns: 1 } });
  mergeState(w, { agentRuns: 1 });
  const second = agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'n2' });
  assert.equal(second.status, 2);
  assert.match(second.err, /this would be agent run 2; size S's built-in row is 1/);
  prompt(w, 'y');
  assert.equal(agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'n2' }).status, 0);
  const third = agent(w, { subagent_type: 'developer', prompt: GOOD, description: 'n3' });
  assert.equal(third.status, 0, 'asked once');
  assert.match(third.all, /agreed to go past the top for this plan/);
  const worst = world();
  planned(worst, { size: 'S', estimate: { agentRuns: [1, 2, 3] } });
  mergeState(worst, { agentRuns: 2 });
  assert.equal(agent(worst, { subagent_type: 'developer', prompt: GOOD, description: 'w3' }).status, 0, 'the confirmed worst case (3) is past the row: held to it');
  assert.equal(agent(worst, { subagent_type: 'developer', prompt: GOOD, description: 'w4' }).status, 2);
});

test('housekeeping_in_plan: a plan written without its housekeeping review is denied with no question', () => {
  const w = world();
  putPlan(w, confirmed({ state: 'delivered' }), profile({ guardModes: {} }));
  const without = { ...plan() };
  delete without.housekeeping;
  const file = (name, value) => { const f = join(w.project, name); writeFileSync(f, JSON.stringify(value)); return f; };
  const denied = bash(w, `python3 /x/scripts/plan_file.py write --file /tmp/p.json --from ${file('np.json', without)}`);
  assert.equal(denied.status, 2);
  assert.match(denied.err, /^Dovestar housekeeping_in_plan \(card 0020\): the plan has no complete housekeeping review: housekeeping must be a list/);
  assert.doesNotMatch(denied.err, /y\/N/, 'no question: Claude adds the review');
  assert.equal(bash(w, `python3 /x/scripts/plan_file.py write --file /tmp/p.json --from ${file('ok.json', plan())}`).status, 0, 'with the review ([] when none)');
  const incomplete = plan({ housekeeping: [{ kind: 'unused', where: 'src/a/old.js', finding: 'dead', route: 'tidy-first' }] });
  assert.match(bash(w, `python3 /x/scripts/plan_file.py write --from ${file('half.json', incomplete)}`).err, /housekeeping\[0\]\.source must be a non-empty text/);
  assert.equal(bash(w, `grep housekeeping ${file('np2.json', without)}`).status, 0, 'reading a plan writes none');
  assert.equal(bash(w, `python3 /x/scripts/plan_file.py write --from ${file('np3.json', without)}`, { agent_id: 'a1' }).status, 0, 'an agent writes no plan');
});

test('assumptions_in_plan: a plan written without its assumptions is denied with no question', () => {
  const w = world();
  putPlan(w, confirmed({ state: 'delivered' }), profile({ guardModes: {} }));
  const file = (name, value) => { const f = join(w.project, name); writeFileSync(f, JSON.stringify(value)); return f; };
  const writing = (name, value, extra) => bash(w, `python3 /x/scripts/plan_file.py write --file /tmp/p.json --from ${file(name, value)}`, extra);
  const denied = writing('a1.json', plan({ assumptions: undefined }));
  assert.equal(denied.status, 2);
  assert.match(denied.err, /^Dovestar assumptions_in_plan \(card 0022\): the plan has no complete list of its assumptions: assumptions must be a list/);
  assert.doesNotMatch(denied.err, /y\/N/, 'no question: Claude adds the list');
  assert.match(writing('a2.json', plan({ assumptions: [{ assumed: 'x', where: 'y' }] })).err, /assumptions\[0\] must be .*exactly one of checked and risk/);
  for (const [i, given] of [[], [{ assumed: 'x', where: 'y', checked: 'z' }], [{ assumed: 'x', where: 'y', risk: 'z' }]].entries()) assert.equal(writing(`a3${i}.json`, plan({ assumptions: given })).status, 0);
  assert.equal(writing('a4.json', plan({ assumptions: undefined }), { agent_id: 'a1' }).status, 0, 'an agent writes no plan');
  // A line that puts the file right first is not judged by the file as it was; plan_file.py refuses what is still incomplete.
  const stale = file('stale.json', plan({ assumptions: undefined, housekeeping: undefined }));
  for (const first of [`cat > ${stale} <<'E'\n${JSON.stringify(plan())}\nE\n`, `cp ${file('good.json', plan())} ${stale} && `, `python3 - <<'E'\nimport json\nd = json.load(open("${stale}"))\nd["assumptions"] = []\nE\n`]) assert.doesNotMatch(bash(w, `${first}python3 /x/scripts/plan_file.py write --file /tmp/p.json --from ${stale}`).all, /_in_plan/, first);
  assert.equal(bash(w, `python3 /x/scripts/plan_file.py write --file /tmp/p.json --from ${stale}`).status, 2);
  const many = writing('a5.json', plan({ assumptions: Array(3000).fill(5) })).err;
  assert.ok(many.length < 2000 && /and 2992 more/.test(many), many.slice(0, 300));
});

test('full_set_once: a full set run in another folder is still flagged before delivery; delivering, it is the rehearsal\'s', () => {
  const w = world();
  const prof = checked({ fullCommands: ['npm test', 'npm run lint'], commandsByPath: [{ paths: ['src/**'], commands: ['node --test tests/a.test.js'] }] });
  putPlan(w, { state: 'checking', size: 'L' }, prof);
  const clone = mkdtempSync(join(tmpdir(), 'dovestar-rehearsal-'));
  made.push(clone);
  for (const command of [`cd ${clone} && npm test`, `(cd ${clone}); npm test`, 'cd /nonexistent; npm test']) {
    assert.equal(bash(w, command).status, 2, `${command}: no way past it by moving elsewhere first`);
  }
  putPlan(w, { state: 'delivering', size: 'L' }, prof);
  assert.equal(bash(w, `cd ${clone} && npm test`).status, 0, 'the rehearsal, while delivering');
});

test('accepted_warnings_listed: a test\'s name that says "warn" is not a warning; a warning a test prints is', () => {
  const w = world();
  putPlan(w, { state: 'building' }, checked());
  const after = (stdout) => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command: 'npm test' }, tool_response: { stdout, stderr: '' } });
  for (const name of ['ok 12 - check_run_budget: a repeat warns, not asks', 'not ok 3 - warn_only lets it through', '# Subtest: warnings are listed', '✔ hook warns once (3.1ms)', '▶ warnings', 'tests/test_x.py::test_warns PASSED']) {
    assert.doesNotMatch(after(`${name}\n`).out, /accepted_warnings_listed/, name);
  }
  for (const loud of ['# warning: deprecated API', '(node:1) Warning: something', 'ok 1 - x\nWARNING: slow disk']) {
    assert.match(after(`${loud}\n`).out, /accepted_warnings_listed/, loud);
  }
});

test('ready_gate: a plan names files from its repository\'s root, which may sit inside the session\'s folder', () => {
  const w = world();
  mkdirSync(join(w.project, 'repo', '.git'), { recursive: true });
  mkdirSync(join(w.project, 'repo', 'src', 'a'), { recursive: true });
  putPlan(w, confirmed({ size: 'M', parts: [{ name: 'a', owner: 'main', role: 'developer', risk: 'normal', files: ['src/a/**'] }] }), profile({ guardModes: {} }));
  const inRepo = write(w, 'repo/src/a/x.js');
  assert.equal(inRepo.status, 0, inRepo.err);
  assert.doesNotMatch(inRepo.all, /was not in the plan|in no part of the plan/, 'repo/src/a/x.js is the plan\'s src/a/x.js');
  assert.equal(readPlan(w).parts[0].files.length, 1, 'the plan did not grow');
  const outside = write(w, 'repo/lib/y.js');
  assert.match(outside.all, /lib\/y\.js was not in the plan; it joins main's part/, 'a new file joins in the repository\'s form');
  assert.ok(readPlan(w).parts.some((p) => p.files.includes('lib/y.js')));
  const same = world();
  putPlan(same, confirmed({ size: 'M', parts: [{ name: 'a', owner: 'main', role: 'developer', risk: 'normal', files: ['repo/src/a/**'] }] }), profile({ guardModes: {} }));
  mkdirSync(join(same.project, 'repo', '.git'), { recursive: true });
  assert.doesNotMatch(write(same, 'repo/src/a/x.js').all, /was not in the plan/, 'a plan that names the session\'s form is matched too');
});

test('check_run_budget: the delivery rehearsal in a fresh clone is one delivery step; any doubtful line is counted', () => {
  const w = world();
  putPlan(w, { state: 'delivering', size: 'XS', estimate: { turns: 5 } }, checked());
  mergeState(w, { checkRuns: { 'npm test': 2 } });
  const clone = mkdtempSync(join(tmpdir(), 'dovestar-rehearsal-'));
  made.push(clone);
  for (const command of [`cd ${clone} && npm test`, `cd ${clone} && npm run lint && npm test`]) assert.equal(bash(w, command).status, 0, command);
  assert.equal(bash(w, 'npm test', { cwd: clone }).status, 0, 'started in the clone');
  const s = readState(w);
  assert.equal(s.checkRuns['npm test'], 2, 'not counted as check runs');
  assert.equal(s.rehearsalRuns, 3, 'one delivery step per rehearsal line');
  assert.deepEqual(s.roleRuns, {}, 'not a role');
  for (const command of [`(cd ${clone}); npm test`, 'cd /nonexistent && npm test', `cd ${clone} & npm test`, `cd ${clone} | true; npm test`, `cd ${clone} && cd - && npm test`,
    `cd ${clone} && cd "$OLDPWD" && npm test`, `cd ${clone} && npm test; cd ${w.project} && npm test`, `cd ${clone} && npm test --prefix ${w.project}`, `cd "${clone}" && npm test`,
    `cd ${clone} && env --chdir=../x npm test`, `cd ${dirname(w.project)} && env --chdir=${w.project.split('/').pop()} npm test`, `cd ${clone} && env -C x npm test`,
    `cd ${clone} && env -Cx npm test`]) {
    assert.equal(bash(w, command).status, 2, `${command}: counted, and past the top`);
  }
  const beside = `${w.project}-clone`;
  mkdirSync(beside, { recursive: true });
  made.push(beside);
  assert.equal(bash(w, `cd ${beside} && npm test`).status, 0, 'a clone beside the project, named after it: not the project');
  const building = world();
  putPlan(building, { state: 'building', size: 'XS', estimate: { turns: 5 } }, checked());
  mergeState(building, { checkRuns: { 'npm test': 2 } });
  assert.equal(bash(building, `cd ${clone} && npm test`).status, 2, 'before delivery, a run elsewhere is a run');
});

test('check_run_budget: the confirmed worst case raises the top; a run past the likely estimate, inside it, gets a note', () => {
  const w = world();
  putPlan(w, { state: 'building', size: 'XS', estimate: { checkRuns: [2, 3, 4], rounds: 1, turns: 5 } }, checked());
  mergeState(w, { checkRuns: { 'npm test': 3 } });
  const fourth = bash(w, 'node --test tests/a.test.js');
  assert.equal(fourth.status, 0, 'run 4: inside the confirmed worst case, past XS\'s row of 2');
  assert.match(fourth.all, /check run 4 goes past the plan's estimate of 3/);
  const fifth = bash(w, 'node --test tests/a.test.js');
  assert.equal(fifth.status, 2);
  assert.match(fifth.err, /this would be check run 5; the confirmed plan's worst case is 4/);
  const unconfirmed = world();
  putPlan(unconfirmed, { state: 'planned', size: 'XS', estimate: { checkRuns: [2, 3, 9], turns: 5 } }, checked());
  mergeState(unconfirmed, { checkRuns: { 'npm test': 2 } });
  assert.match(bash(unconfirmed, 'npm test').all, /size XS's built-in row is 2/, 'a worst case not yet confirmed raises nothing');
});

test('check_run_budget: a one-file check counts once per line, however many files it checks', () => {
  const w = world();
  const prof = checked({ commandsByPath: [{ paths: ['**/*.sh'], commands: ['bash -n {file}'] }], fullCommands: ['npm test'] });
  putPlan(w, { state: 'building', size: 'XS', estimate: { turns: 5 } }, prof);
  mergeState(w, { checkRuns: { 'npm test': 1 } });
  assert.equal(bash(w, 'bash -n a.sh && bash -n b.sh && bash -n c.sh && bash -n d.sh').status, 0, 'one run, the second of 2');
  assert.equal(Object.values(readState(w).checkRuns).reduce((a, b) => a + b, 0), 2);
});

test('the budgets\' fix text follows the guard\'s mode: a y only where a question is asked', () => {
  for (const [mode, re, not] of [['block', /can answer y to go past the top/, null], ['warn', /write the plan again at a larger size for the work owner's yes/, /answer y/], ['deny', /write the plan again at a larger size/, /answer y/]]) {
    const w = world();
    putPlan(w, { state: 'building', size: 'XS', estimate: { turns: 5 } }, checked({ guardModes: { check_run_budget: { mode } } }));
    mergeState(w, { checkRuns: { 'npm test': 2 } });
    const r = bash(w, 'npm test');
    assert.match(r.all, re, mode);
    if (not) assert.doesNotMatch(r.all, not, mode);
  }
});

test('ready_gate and one_owner_per_file: the repository\'s form only for the one repository in the session\'s folder', () => {
  const nested = world();
  mkdirSync(join(nested.project, '.git'), { recursive: true });
  mkdirSync(join(nested.project, 'vendor', 'sub', '.git'), { recursive: true });
  mkdirSync(join(nested.project, 'vendor', 'sub', 'src'), { recursive: true });
  const parts = [{ name: 'a', owner: 'D1', role: 'developer', risk: 'normal', files: ['src/**'] }, { name: 'b', owner: 'D2', role: 'developer', risk: 'low', files: ['vendor/sub/**'] }];
  putPlan(nested, confirmed({ size: 'M', parts }), profile({ guardModes: {} }));
  mergeState(nested, { agents: { d1: { owner: 'D1', role: 'developer' }, d2: { owner: 'D2', role: 'developer' } } });
  assert.doesNotMatch(write(nested, 'vendor/sub/src/z.js', 'x', { agent_id: 'd2' }).all, /belongs to D1/, 'a submodule\'s file is the outer tree\'s');
  assert.match(write(nested, 'vendor/sub/src/z.js', 'x', { agent_id: 'd1' }).all, /D2/, 'and D1 writing it is still caught');
  const two = world();
  for (const r of ['repoA', 'repoB']) mkdirSync(join(two.project, r, '.git'), { recursive: true });
  putPlan(two, confirmed({ size: 'M', parts: [{ name: 'a', owner: 'main', role: 'developer', risk: 'normal', files: ['src/a/**'] }] }), profile({ guardModes: {} }));
  assert.match(write(two, 'repoB/src/a/x.js').all, /repoB\/src\/a\/x\.js was not in the plan/, 'two repositories: which one the plan means is unknown');
});

test('read_only_roles: a here-document\'s body is data, not a redirection; a real redirect is still caught', () => {
  const w = world();
  putPlan(w, { state: 'checking' }, checked());
  mergeState(w, { agents: { t1: { owner: 'main', role: 'tester' } } });
  const body = "cat > /tmp/probe.mjs <<'EOF'\nconst f = (r) => r[3] > { a: 1 };\nEOF\nnode /tmp/probe.mjs";
  assert.doesNotMatch(bash(w, body, { agent_id: 't1' }).all, /read_only_roles/);
  assert.match(bash(w, `${body}\necho x > notes.txt`, { agent_id: 't1' }).all, /read_only_roles[^\n]*redirects output into notes\.txt/);
  assert.match(bash(w, 'echo "<<EOF"\necho a > f.txt\nEOF', { agent_id: 't1' }).all, /redirects output into f\.txt/, 'a marker inside quotes starts no here-document');
  assert.match(bash(w, 'cat <<EOF\nx\necho a > g.txt', { agent_id: 't1' }).all, /redirects output into g\.txt/, 'a body with no terminator is judged whole');
  for (const [why, command] of [['a shift', 'echo $((1<<X))\necho hi > notes.txt\nX'], ['a comment', 'true # <<X\necho hi > notes.txt\nX'],
    ['a quote spanning lines', 'echo "a\ncat <<X\n" ; echo hi > notes.txt\nX'], ['a substitution', 'echo "$(echo hi > notes.txt)"']]) {
    assert.match(bash(w, command, { agent_id: 't1' }).all, /redirects output into notes\.txt/, `${why}: no here-document, a real redirect`);
  }
  assert.doesNotMatch(bash(w, 'echo "a > b" \'c > d\' 2>&1', { agent_id: 't1' }).all, /read_only_roles/, 'quoted > and 2>&1 redirect nothing');
});

test('repeat_run_reused: a check is the same only in the same folder, with the same words and environment', () => {
  const w = world();
  gitRepo(w, { 'pa/x.js': '1\n', 'pb/x.js': '2\n' });
  putPlan(w, { state: 'building', size: 'L' }, checked({ guardModes: {} }));
  const pass = (command, extra = {}) => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command }, tool_response: { stdout: 'ok' }, ...extra });
  pass('cd pa && npm test');
  assert.equal(bash(w, 'cd pa && npm test').status, 2, 'the same folder: refused');
  assert.equal(bash(w, 'cd pb && npm test').status, 0, 'another package: it runs');
  assert.equal(bash(w, 'npm test', { cwd: join(w.project, 'pb') }).status, 0, 'started in another folder: it runs');
  assert.equal(bash(w, 'npm test', { cwd: join(w.project, 'pa') }).status, 2, 'started in the same folder: refused');
  assert.equal(bash(w, 'cd pa && CI=1 npm test').status, 0, 'another environment: another check');
  pass('npm test; echo done');
  assert.equal(bash(w, 'npm test').status, 0, 'a line whose status may not be the check\'s own records nothing');
  pass('npm test', { tool_input: { command: 'npm test', run_in_background: true } });
  pass('npm test', { tool_response: { stdout: '', backgroundTaskId: 'b1' } });
  assert.equal(bash(w, 'npm test').status, 0, 'a check started in the background has not run yet');
  pass('npm test > out.log 2>&1');
  assert.equal(bash(w, 'npm test > out.log 2>&1').status, 2, 'a redirection changes no status: recorded and refused');
  assert.equal(bash(w, '(npm test)').status, 0, 'more than a plain && chain: not judged');
});

test('repeat_run_reused: only the files the profile\'s command takes are sub-checks; quoting is kept', () => {
  const w = world();
  gitRepo(w, { 'tests/a b.test.js': 'a\n', 'tests/c.test.js': 'c\n', 'eslint.config.js': 'x\n', 'strict.config.js': 'y\n', 'src/a.js': 'z\n', 'out.txt': '' });
  const prof = checked({ guardModes: {}, commandsByPath: [{ paths: ['tests/**'], commands: ['node --test {files}'] }, { paths: ['src/**'], commands: ['npx eslint -c eslint.config.js {files}'] }], fullCommands: ['npm test'] });
  putPlan(w, { state: 'building', size: 'L' }, prof);
  const pass = (command) => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command }, tool_response: { stdout: 'ok' } });
  pass("node --test 'tests/a b.test.js' tests/c.test.js");
  assert.equal(bash(w, 'node --test tests/c.test.js').status, 2);
  const spaced = bash(w, "node --test 'tests/a b.test.js'");
  assert.equal(spaced.status, 2, 'a file name with a space is one sub-check');
  assert.match(spaced.err, /names tests\/a b\.test\.js/);
  writeFileSync(join(w.project, 'tests', 'new.test.js'), 'n\n');
  pass('node --test tests/new.test.js');
  const partly = bash(w, "node --test tests/new.test.js 'tests/a b.test.js'");
  assert.equal(partly.status, 2, 'new passed on this tree; a b passed on the tree before it was added');
  assert.match(partly.err, /run only `node --test 'tests\/a b\.test\.js'`/, 'the fix keeps the quoting');
  pass('node --test --test-reporter-destination out.txt tests/c.test.js');
  assert.equal(bash(w, 'node --test --test-reporter-destination out.txt tests/c.test.js tests/new.test.js').status, 0, 'an option\'s file value is no sub-check: a different shape, not refused');
  pass('npx eslint -c eslint.config.js src/a.js');
  assert.equal(bash(w, 'npx eslint -c strict.config.js src/a.js').status, 0, 'another config is another check');
  assert.equal(bash(w, 'npx eslint -c eslint.config.js src/a.js').status, 2);
});

test('repeat_run_reused: changes the tree holds anywhere are seen: a nested repository, a renamed source, a project inside a repository, odd names', () => {
  const nested = world();
  gitRepo(nested, { 'src/a.js': '1\n' });
  mkdirSync(join(nested.project, 'nested', '.git'), { recursive: true });
  writeFileSync(join(nested.project, 'nested', 'lib.js'), 'one\n');
  putPlan(nested, { state: 'building', size: 'L' }, checked({ guardModes: {} }));
  const pass = (w) => run(w, 'after-check', { tool_name: 'Bash', tool_input: { command: 'npm test' }, tool_response: { stdout: 'ok' } });
  pass(nested);
  writeFileSync(join(nested.project, 'nested', 'lib.js'), 'two\n');
  assert.equal(bash(nested, 'npm test').status, 0, 'a change inside a nested repository');
  const moved = world();
  gitRepo(moved, { 'a.js': 'same\n', 'c.js': 'same\n' });
  putPlan(moved, { state: 'building', size: 'L' }, checked({ guardModes: {} }));
  const git = (...args) => spawnSync('git', ['-C', moved.project, '-c', 'user.name=t', '-c', 'user.email=t@t', ...args], { encoding: 'utf8' });
  git('add', 'a.js', 'c.js');
  git('commit', '-q', '-m', 'two files');
  git('mv', 'a.js', 'b.js');
  pass(moved);
  git('mv', 'b.js', 'a.js');
  git('mv', 'c.js', 'b.js');
  assert.equal(bash(moved, 'npm test').status, 0, 'a rename from another source is another tree');
  const outer = world();
  gitRepo(outer, { 'app/src/a.js': '1\n', 'other.txt': 'o\n' });
  const inner = { ...outer, project: join(outer.project, 'app'), vars: { ...outer.vars, CLAUDE_PROJECT_DIR: join(outer.project, 'app') } };
  diskProfile(inner.project, '', TABLE);
  putPlan(inner, { state: 'building', size: 'L' }, checked({ guardModes: {} }));
  writeFileSync(join(inner.project, 'src', 'a.js'), '2\n');
  pass(inner);
  writeFileSync(join(inner.project, 'src', 'a.js'), '3\n');
  assert.equal(run(inner, 'shell', { tool_name: 'Bash', tool_input: { command: 'npm test' }, cwd: inner.project }).status, 0, 'a project inside a repository: its edits are seen');
  const odd = world();
  gitRepo(odd, { 'a.js': '1\n' });
  putPlan(odd, { state: 'building', size: 'L' }, checked({ guardModes: {} }));
  writeFileSync(Buffer.from(join(odd.project, 'bad\xff.js'), 'latin1'), 'x\n');
  pass(odd);
  assert.equal(bash(odd, 'npm test').status, 2, 'a name that is not UTF-8 is read, not a crash');
  writeFileSync(Buffer.from(join(odd.project, 'bad\xff.js'), 'latin1'), 'y\n');
  assert.equal(bash(odd, 'npm test').status, 0, 'and its change is seen');
  const many = world();
  writeFileSync(join(many.project, 'notes.json'), '1\n');
  mkdirSync(join(many.project, 'repo', '.git'), { recursive: true });
  putPlan(many, { state: 'building', size: 'L' }, checked({ guardModes: {} }));
  pass(many);
  writeFileSync(join(many.project, 'notes.json'), '2\n');
  assert.equal(bash(many, 'npm test').status, 0, 'a folder that is no repository itself: every file counts, the one repository\'s and the rest');
});

// Approval (decision 0029): a bare go-ahead word confirms the plan in hand as a bare yes does; the owner's own
// confirmation of a plan may approve the work that follows it ahead, and the ready gates confirm that work with no
// question while every criterion holds.
const GRANTED = 1_000;
const ahead = (extra = {}) => ({ name: '0.8.0', maxSize: 'L', worst: { agentRuns: 9, checkRuns: 30, rounds: 3, minutes: 480 }, paths: ['src/**'], from: '0.7.0', grantedAt: GRANTED, openAtGrant: [], ...extra });
const nextPlan = (extra = {}) => ({ state: 'planned', follows: 'delivered', name: '0.8.0', size: 'M', questions: [],
  estimate: { agentRuns: [2, 3, 4], checkRuns: 10, rounds: 1, minutes: [60, 90, 120], turns: 20 }, ...extra });
const approvedAhead = (w, entry = ahead(), extra = {}) => mergeState(w, { approvedAhead: [entry], confirmedAt: GRANTED, ...extra });
const openPoints = (w, text) => seed(w, 'open-points', `${w.session}.md`, text);

test('record_confirmation: a bare go-ahead word confirms a planned plan; with a question or other words it does not', () => {
  for (const text of ['go ahead', 'Go ahead.', 'proceed', 'start please', 'go', 'GO', 'ابدأ', 'إبدأ', 'موافق', 'approved, thanks!']) {
    const w = world();
    putPlan(w, {}, checked());
    prompt(w, text);
    assert.equal(readPlan(w).state, 'confirmed', text);
  }
  for (const text of ['go ahead?', 'go ahead but wait', "don't go ahead", 'start building 0.7.0 then 0.8.0', 'go go', 'pRoCeEd', 'ok', 'ابدا']) {   // ابدا without the hamza is "never"
    const w = world();
    putPlan(w, {}, checked());
    prompt(w, text);
    assert.equal(readPlan(w).state, 'planned', text);
  }
});

test('approval ahead: the owner\'s yes to a plan that lists work ahead keeps it, tied to that yes, and says so', () => {
  const w = world();
  const then = [{ name: '0.8.0', maxSize: 'L', worst: { agentRuns: 9, checkRuns: 30, rounds: 3, minutes: 480 }, paths: ['src/**'] }];
  putPlan(w, { then, title: '0.7.0' }, checked());
  openPoints(w, '- [ ] install the plugin\n- [x] done\n');
  const r = prompt(w, 'yes');
  const state = readState(w);
  assert.equal(readPlan(w).state, 'confirmed');
  assert.equal(state.approvedAhead.length, 1);
  assert.equal(state.approvedAhead[0].grantedAt, state.confirmedAt, 'tied to this confirmation');
  assert.equal(state.approvedAhead[0].openAtGrant.length, 1, 'the open points of that moment, as digests');
  assert.match(r.all, /approves ahead: 0\.8\.0 up to size L, worst case 9 agentRuns, 30 checkRuns, 3 rounds, 480 minutes, within src\/\*\*/);
  const again = world();
  putPlan(again, { title: '0.7.0 rewritten' }, checked());
  approvedAhead(again);
  prompt(again, 'yes');
  assert.deepEqual(readState(again).approvedAhead, [], 'a confirmation that approves nothing ahead replaces what came before');
});

test('approval ahead: the next plan that meets every criterion starts with no question, once, and grants nothing', () => {
  const w = world();
  putPlan(w, nextPlan({ then: [{ name: '0.9.0', maxSize: 'L', worst: { agentRuns: 99, checkRuns: 999, rounds: 9, minutes: 9999 }, paths: ['**'] }] }), checked());
  approvedAhead(w, ahead({ openAtGrant: [] }));
  openPoints(w, '- [x] all settled\n');
  const r = write(w, 'src/a/x.js');
  assert.equal(r.status, 0, r.all);
  assert.match(r.all, /0\.8\.0 is confirmed by the approval given ahead with 0\.7\.0.*approves nothing ahead of its own/s);
  assert.equal(readPlan(w).confirmedBy.approvedAhead, '0.7.0');
  assert.deepEqual(readState(w).approvedAhead, [], 'used up, and a plan confirmed this way grants no approval of its own');
  const a = world();
  putPlan(a, nextPlan(), checked());
  approvedAhead(a);
  assert.match(agent(a, { subagent_type: 'developer', prompt: GOOD }).all, /confirmed by the approval given ahead/, 'an agent start confirms it too');
});

test('approval ahead: a criterion that fails keeps the gate shut and names it', () => {
  const cases = [
    [nextPlan({ size: 'L' }), ahead({ maxSize: 'M' }), /its size L is larger than the M approved/],
    [nextPlan({ questions: ['which host?'] }), ahead(), /asks 1 question/],
    [nextPlan({ questions: undefined }), ahead(), /does not say that it asks nothing/],
    [nextPlan({ estimate: { agentRuns: [2, 3, 12], checkRuns: 10, rounds: 1, minutes: 60, turns: 20 } }), ahead(), /worst case of 12 agentRuns is past the 9 approved/],
    [nextPlan({ estimate: { agentRuns: 3, checkRuns: 10, rounds: 1, turns: 20 } }), ahead(), /gives no minutes/],
    [nextPlan({ follows: 'planned' }), ahead(), /does not follow a delivered one/],
    [nextPlan({ name: '0.9.0' }), ahead(), /no approval ahead names '0\.9\.0'/],
    [nextPlan(), ahead({ grantedAt: 999 }), /not granted by the plan that was just delivered/],
    [nextPlan(), ahead({ paths: ['src/a/**'] }), /touches files outside those approved: src\/b\/\*\*/],
    [nextPlan(), ahead({ worst: {} }), /malformed, so it approves nothing/],
    [nextPlan(), ahead({ from: { x: 1 } }), /malformed, so it approves nothing/],
    [nextPlan(), ahead({ openAtGrant: [{}] }), /malformed, so it approves nothing/],
    [nextPlan({ housekeeping: [{ where: 'src/a/x.js', finding: 'f', source: 's', reason: 'r', kind: 'standard', route: 'decision' }] }), ahead(), /routes 1 finding\(s\) to the work owner's decision/],
    [nextPlan({ assumptions: [{ assumed: 'a', where: 'b', risk: 'c' }, { assumed: 'a', where: 'b', checked: 'c' }] }), ahead(), /leaves 1 assumption\(s\) unchecked/],
  ];
  for (const [given, entry, why] of cases) {
    const w = world();
    putPlan(w, given, checked());
    approvedAhead(w, entry);
    const r = write(w, 'src/a/x.js');
    assert.equal(r.status, 2, String(why));
    assert.match(r.all, why);
    assert.equal(readPlan(w).state, 'planned', String(why));
  }
  const w = world();
  putPlan(w, nextPlan(), checked());
  approvedAhead(w);
  openPoints(w, '- [ ] which host goes second?\n');
  assert.match(write(w, 'src/a/x.js').all, /1 open point\(s\) raised since the approval/, 'a point raised since then is a question');
});

test('approval ahead: a plan started on it stays inside the files approved; a stopped call still says it started', () => {
  const w = world();
  putPlan(w, nextPlan(), checked());
  approvedAhead(w, ahead({ paths: ['src/a/**', 'src/b/**'] }));
  assert.equal(write(w, 'src/a/x.js').status, 0);
  const outside = write(w, 'lib/evil.js');
  assert.equal(outside.status, 2, 'outside the approved files, whatever the size');
  assert.match(outside.all, /lib\/evil\.js is outside the files the work owner approved ahead for this plan \(src\/a\/\*\*, src\/b\/\*\*\)/);
  assert.equal(write(w, 'src/b/new.js').status, 0, 'inside them, a new file joins as before');
  const anchored = world();
  putPlan(anchored, nextPlan(), checked());
  approvedAhead(anchored, ahead({ paths: ['/src/**'] }));
  assert.equal(write(anchored, 'src/a/x.js').status, 0, 'an approval anchored at the root reads the same');
  const a = world();
  putPlan(a, nextPlan(), checked());
  approvedAhead(a);
  const stopped = agent(a, { subagent_type: 'developer', prompt: 'Owner: D1\nbuild it' });
  assert.equal(stopped.status, 2, 'the brief is incomplete');
  assert.match(stopped.all, /0\.8\.0 is confirmed by the approval given ahead/, 'the plan started all the same, and the call says so');
});

test("approval ahead: the owner's bare no takes it back", () => {
  const w = world();
  putPlan(w, nextPlan(), checked());
  approvedAhead(w);
  assert.match(prompt(w, 'no').all, /takes back the work approved ahead/);
  assert.deepEqual(readState(w).approvedAhead, []);
  assert.equal(write(w, 'src/a/x.js').status, 2);
});

test('approval ahead: then and questions are checked when the plan is written', () => {
  const w = world();
  const source = join(w.project, 'plan.json');
  const tryWrite = (extra) => {
    writeFileSync(source, JSON.stringify(plan(extra)));
    return spawnSync('python3', [join(SCRIPTS, 'plan_file.py'), 'write', '--file', planPath(w), '--from', source], { encoding: 'utf8', env: w.vars });
  };
  const bad = tryWrite({ then: [{ name: '0.8.0', maxSize: 'XL', worst: { agentRuns: 1 } }] });
  assert.equal(bad.status, 2);
  assert.match(bad.stderr, /then\[0\]\.maxSize must be one of XS, S, M, L/);
  assert.match(bad.stderr, /then\[0\]\.worst must give a whole number for each of agentRuns, checkRuns, rounds, minutes/);
  assert.match(bad.stderr, /then\[0\]\.paths must list the files it may touch/);
  const good = { maxSize: 'L', worst: { agentRuns: 1, checkRuns: 1, rounds: 1, minutes: 1 }, paths: ['src/**'] };
  assert.match(tryWrite({ then: [{ name: '0.8.0', ...good }, { name: '0.9.0', ...good }] }).stderr, /then names one piece of work/, 'only the next plan');
  assert.match(tryWrite({ questions: 'none' }).stderr, /questions must be a list/, 'with no then too');
});

// The write gates for command lines and for paths through links (decision 0029): a file in the project that a command
// writes waits for the plan as an edit does, and a plan started on approval ahead keeps to the files approved there too.
test('ready_gate_shell: a command that writes a project file waits for the plan; a free place does not', () => {
  const w = world();
  putPlan(w, {}, checked());
  for (const command of ['echo x > src/a/x.js', 'printf x | tee src/a/x.js', "sed -i 's/a/b/' src/a/x.js", 'cp /tmp/x src/a/x.js', 'touch src/a/new.js']) {
    const r = bash(w, command);
    assert.equal(r.status, 2, command);
    assert.match(r.all, /ready_gate_shell.*this command writes src\/a\/(x|new)\.js before the work is ready/s, command);
  }
  for (const command of ['echo x > /tmp/scratch.txt', 'echo x > "/tmp/quoted.txt"', 'ls src > /dev/null', 'cat src/a/x.js', 'grep -n x src']) {
    assert.doesNotMatch(bash(w, command).all, /ready_gate_shell/, command);
  }
  const c = world();
  putPlan(c, { state: 'confirmed' }, checked());
  assert.equal(bash(c, 'echo x > src/a/x.js').status, 0, 'a confirmed plan writes');
  assert.match(bash(world(), 'touch src/a/x.js').all, /writes src\/a\/x\.js before the work is ready: there is no plan file/, 'no plan at all');
  for (const command of ['rm -rf .', 'cp /tmp/a .', 'sed -Ei s/a/b/ src/a/x.js', 'sed -ni s/a/b/p src/a/x.js', 'sed --in-place=.bak s/a/b/ src/a/x.js', "touch '\\/tmp/evil'", 'touch /tmp/$D/x', 'echo x > /tmp/$(printf x)']) {
    assert.equal(bash(w, command).status, 2, command);
  }
  const escape = `echo x > "/tmp/a ../..${w.project}/src/a/x.js"`;
  assert.match(bash(w, escape).all, /a name that can't be read whole/, 'a quoted name cut at a space is judged as a project file');
});

test('ready_gate_shell: every way a line can write a project file waits; a comparison, a read and a free place do not', () => {
  const w = world();
  putPlan(w, {}, checked());
  mkdirSync(join(w.project, 'src', 'a'), { recursive: true });
  const stopped = (command) => /ready_gate_shell/.test(bash(w, command).all);
  const p = w.project;
  for (const c of ['echo x >& src/a/x.js', 'echo x &> src/a/x.js', 'echo x >| src/a/x.js', "bash -c 'echo x > src/a/x.js'", "bash -lc 'echo x > src/a/x.js'", "eval 'echo x > src/a/x.js'",
    "sed -e s/a/b/ -i src/a/x.js", 'find src -name x -delete', 'find . -delete', 'find src -exec rm {} \\;', 'find src -ok rm {} \\;', 'find src -fprint src/list', 'ls | xargs rm', 'ls src | xargs -I{} cp /tmp/x {}', 'ls | xargs touch /tmp/a',
    'git checkout main', 'git checkout -- src/a/x.js', 'git restore src/a/x.js', 'git reset --hard', 'git stash', 'git clean -fd', 'git rm src/a/x.js', 'git mv a b', 'git apply /tmp/x.diff', 'git apply --stat --app /tmp/x.diff', 'git switch main',
    `git -C ${p} checkout main`, 'patch -p1 < /tmp/x.diff', 'patch src/a/x.js /tmp/x.diff', 'tar xf /tmp/a.tar', 'unzip /tmp/a.zip', 'unzip -q /tmp/a.zip -d src', '7z x /tmp/a.7z', 'gunzip src/a.gz', 'cpio -i < /tmp/a',
    `ln -s ${p}/src /tmp/dv-l; echo x > /tmp/dv-l/a.js`, `ln -sfn ${p} /tmp/dv-l && touch /tmp/dv-l/a.js`, 'cd src && touch ../../x.js', 'cd src; echo x > a/x.js', '(( a > b )); echo x > src/a/x.js', 'echo [[ > src/a/x.js',
    '((echo a > src/a/x.js); (echo b))', '[[ a > b ]] > src/a/x.js']) assert.ok(stopped(c), c);
  for (const c of ['(( a > b ))', '[[ a > b ]] && ls', 'if (( n > 3 )); then ls; fi', 'while [[ $a > $b ]]; do ls; done', 'echo x >&2', 'echo x 2>&1', 'ls >&-', 'cd src && ls', 'cd src && echo x > /tmp/dv-free',
    'git status', 'git checkout -b topic', 'git switch -c topic', 'git reset HEAD', 'git restore --staged a', 'git stash list', 'git clean -nd', 'git apply --check /tmp/x.diff', 'git pull', 'git -C /tmp/elsewhere checkout main',
    'patch --dry-run -p1 < /tmp/x.diff', 'unzip -l /tmp/a.zip', 'unzip /tmp/a.zip -d /tmp/out', 'gunzip -c src/a.gz', 'ls | xargs grep x', 'ls | xargs -I{} cp {} /tmp/out/', 'find src -name x', 'find src -fprint /tmp/list', 'tar xf /tmp/a.tar -C /tmp/out',
    'ln -s /tmp/a /tmp/b; echo x > /tmp/b', "bash -c 'echo x > /tmp/f'", 'echo a | tee', "bash -nc 'echo x > src/a/x.js'"]) assert.ok(!stopped(c), c);
});

test('read_only_roles: git by a list of reads: every other command, and a read that writes a file or runs a program, is stopped', () => {
  const w = world();
  putPlan(w, { state: 'building' });
  const stopped = (command) => bash(w, command, { agent_id: 'a1', agent_type: 'dovestar:reviewer' }).status === 2;   // the release guard stops some first
  for (const c of ['git log -3', 'git diff --stat HEAD~1', 'git show HEAD:a', 'git blame a', 'git branch', 'git branch -a', 'git branch --contains HEAD', 'git branch --list "x*"', 'git tag', 'git tag -l "v*"', 'git branch --sort -committerdate', 'git branch --format %(refname)', 'git diff --text', 'git stash list', 'git remote -v',
    'git worktree list', 'git config --get user.name', 'git config user.name', 'git config --list', 'git -c core.quotePath=false diff', 'git -C /tmp/x log', 'git submodule status', 'git reflog', 'git apply --check x', 'git ls-remote', 'git interpret-trailers --parse', 'git -c diff.external= diff', 'git', 'git --version'])
    assert.ok(!stopped(c), c);
  for (const c of ['git add .', 'git branch x', 'git branch -d x', 'git branch -f x HEAD', 'git tag v1', 'git tag -d v1', 'git stash', 'git stash pop', 'git remote add a b', 'git worktree add /tmp/x', 'git config user.name x', 'git config --unset a.b',
    'git config set a b', 'git update-index --assume-unchanged a', 'git gc', 'git replace a b', 'git filter-branch', 'git maintenance run', 'git notes add', 'git bisect start', 'git some-new-command', 'git diff --output=x', 'git log --output=x',
    'git diff --ext-diff', 'git grep -O x', 'git ls-remote --upload-pack=x r', 'git ls-remote --upload-p=x r', 'git fsck --lost', 'git branch --edit-desc', 'git branch --del x', 'git -c core.pager=evil log', 'git -c diff.external=evil diff', 'git -c alias.st=!evil st', 'git fetch', 'git hash-object -w a', 'git reflog expire --all', 'git archive -o x HEAD',
    'git symbolic-ref HEAD refs/heads/x']) assert.ok(stopped(c), c);
});

test('read_only_roles: a scratch path beside a link made on the line, or a name xargs adds, is not taken as free', () => {
  const w = world();
  putPlan(w, { state: 'building' });
  const stopped = (command) => /read_only_roles/.test(bash(w, command, { agent_id: 'a1', agent_type: 'dovestar:tester' }).all);
  for (const c of [`ln -s ${w.project} /tmp/dv-r; touch /tmp/dv-r/x`, `ln -s ${w.project} /tmp/dv-r; echo x > /tmp/dv-r/x`, 'ls | xargs touch /tmp/a', 'ls | xargs rm', 'patch -p1 < /tmp/d', 'git clean -fd', "bash -c 'echo x > a'"]) assert.ok(stopped(c), c);
  for (const c of ['ls | xargs grep x', 'touch /tmp/a', '[[ a > b ]]', 'patch --dry-run -p1 < /tmp/d']) assert.ok(!stopped(c), c);
});

test('ready_gate_shell: a plan started on approval ahead writes only inside the files approved', () => {
  const w = world();
  putPlan(w, nextPlan(), checked());
  approvedAhead(w, ahead({ paths: ['src/a/**', 'src/b/**'] }));
  const inside = bash(w, 'echo x > src/a/x.js');
  assert.equal(inside.status, 0, inside.all);
  assert.match(inside.all, /0\.8\.0 is confirmed by the approval given ahead/);
  const outside = bash(w, 'echo x > lib/evil.js');
  assert.equal(outside.status, 2);
  assert.match(outside.all, /this command writes lib\/evil\.js, outside the files the work owner approved ahead/);
  const sub = world();
  putPlan(sub, nextPlan(), checked());
  approvedAhead(sub, ahead({ paths: ['src/**'] }));
  mkdirSync(join(sub.project, 'src'), { recursive: true });
  const fromSrc = (command) => run(sub, 'shell', { tool_name: 'Bash', tool_input: { command }, cwd: join(sub.project, 'src') });
  assert.equal(fromSrc('echo x > a/x.js').status, 0, 'a path read once from the call\'s folder: src/a/x.js');
  for (const command of ['echo x > ../lib/evil.js', 'touch ../lib/evil.js', 'cp /tmp/x ../package.json']) {
    assert.match(fromSrc(command).all, /this command writes (lib\/evil\.js|package\.json), outside the files/, command);
  }
  assert.equal(bash(sub, 'echo x > "src/a/x.js"').status, 0, 'a quoted target is read without its quotes');
  assert.match(bash(sub, 'echo x > "src/a ../../lib/evil.js"').all, /outside the files the work owner approved ahead/, 'a name that climbs after a space');
  const dotted = world();
  putPlan(dotted, nextPlan(), checked());
  approvedAhead(dotted, ahead({ paths: ['./src/**'] }));
  openPoints(dotted, '- [x] settled\n');
  assert.equal(write(dotted, 'src/a/x.js').status, 0, 'an approval written with ./ reads the same for a plain file');
});

test('a path through a symbolic link is judged where it leads', () => {
  const w = world();
  putPlan(w, nextPlan(), checked());
  approvedAhead(w, ahead({ paths: ['src/**'] }));
  mkdirSync(join(w.project, 'lib'), { recursive: true });
  mkdirSync(join(w.project, 'src', 'a'), { recursive: true });
  symlinkSync(join(w.project, 'lib'), join(w.project, 'src', 'link'));
  const outsideRoot = mkdtempSync(join(tmpdir(), 'dv-link-'));
  symlinkSync(join(w.project, 'lib'), join(outsideRoot, 'lib'));
  try {
    assert.equal(write(w, 'src/a/x.js').status, 0);
    assert.match(write(w, 'src/link/evil.js').all, /: lib\/evil\.js is outside the files the work owner approved ahead/, 'a link inside the project');
    const writeAt = (world, file) => run(world, 'write', { tool_name: 'Write', tool_input: { file_path: file, content: 'x' } });
    assert.match(writeAt(w, join(outsideRoot, 'lib', 'evil.js')).all, /: lib\/evil\.js is outside the files the work owner approved ahead/, 'a link from outside into the project');
    const u = world();
    putPlan(u, {}, checked());
    const linkIn = mkdtempSync(join(tmpdir(), 'dv-link-'));
    mkdirSync(join(u.project, 'src', 'a'), { recursive: true });
    symlinkSync(join(u.project, 'src'), join(linkIn, 'src'));
    assert.match(writeAt(u, join(linkIn, 'src', 'a', 'x.js')).all, /writing src\/a\/x\.js before the work is ready/, 'an unconfirmed plan, through a link from outside');
  } finally {
    rmSync(outsideRoot, { recursive: true, force: true });
  }
});
