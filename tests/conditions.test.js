// The gates run the conditions the cards hold (decision 0045), and a separate reader reads a yes in the work owner's own
// words (decision 0047).
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { GATES, conditionProblems, conditionsOf, records } from '../scripts/records.js';
import { CONDITIONS, SCRIPTS, chatFile, cleanup, guardsJson, makeWorld, plan, run, seed } from './guard-helpers.js';

const made = [];
after(() => cleanup(made));
const world = () => makeWorld(made);
const planFile = (w) => chatFile(w, 'plans', '.json');
const stateFile = (w) => chatFile(w, 'state', '.json');
const readPlan = (w) => JSON.parse(readFileSync(planFile(w), 'utf8'));
const readState = (w) => JSON.parse(readFileSync(stateFile(w), 'utf8'));
const NO_MODES = { profile: { guardModes: {}, practices: {} } };   // the modes a user gets, with no line of his own
const put = (w, extra = {}) => seed(w, 'plans', 's1.json', { id: 'p1', ...plan(extra), ...NO_MODES });
const points = (w, text) => seed(w, 'open-points', 's1.md', text);
const write = (w, path = join(w.project, 'src/a/x.js')) => run(w, 'write', { tool_name: 'Write', tool_input: { file_path: path, content: 'x' } });
const shell = (w, command, extra = {}) => run(w, 'shell', { tool_name: 'Bash', tool_input: { command }, ...extra });
const BRIEF = 'Owner: D1\nWho: a\nWhat: b\nWhy: c\nWhere: /a/b/c\nWhen: d\nHow: e';
const start = (w, role = 'dovestar:developer', prompt = BRIEF) => run(w, 'agent-start', { tool_name: 'Agent', tool_input: { subagent_type: role, prompt, description: 'x' } });
const call = (w, tool, input = {}) => run(w, 'delivery', { tool_name: tool, tool_input: input });
const says = (w, prompt, id = 'm1') => run(w, 'prompt', { prompt, prompt_id: id });

// ---- the cards

test('every condition of every card names its check, or says why it is judgment', () => {
  assert.deepEqual(conditionProblems(records('practices')), []);
  for (const r of records('practices')) assert.ok(conditionsOf(r.text).length, r.file);
});

test('the generator refuses a card whose conditions and checks do not match', () => {
  const card = (lines, enforcedBy = [{ check: 'ready_gate' }]) => [{ file: 'a.md', number: '0014', status: 'Accepted', enforcedBy, text: `x\n## Practice\n\n${lines.join('\n')}\n\n## Why\n` }];
  const known = new Set(['0014/a']);
  const good = '- **a:** The rule. *(checked by `ready_gate`)*';
  assert.deepEqual(conditionProblems(card([good]), known), []);
  assert.deepEqual(conditionProblems(card([good, '- **b:** Other. *(judgment: why)*', '- **c:** Both. *(checked by `ready_gate`; judgment: the rest)*']), new Set(['0014/a', '0014/c'])), []);
  for (const [lines, what, evaluators = known] of [
    [[], /names no condition/, new Set()], [[good, '- a rule with no name'], /needs a name/], [[good, good], /there twice/],
    [[good, '- **b:** No mark.'], /names neither its check nor why/], [[good, '- **b:** x *(checked by `nobody`)*'], /check nobody, which no card has/],
    [[good, '- **b:** x *(checked by `ready_gate`)*'], /no evaluator for it/], [['- **a:** x *(judgment: y)*'], /no condition names its check ready_gate/],
    [[good], /0014\/gone is on no card's condition/, new Set(['0014/a', '0014/gone'])],
  ]) assert.match(conditionProblems(card(lines), evaluators).join('\n'), what);
});

test('a card that says block is denied or asked about, and one that says warn is neither', () => {
  const defaults = JSON.parse(readFileSync(join(SCRIPTS, 'defaults.json'), 'utf8'));
  const registry = JSON.parse(spawnSync('python3', ['-B', join(SCRIPTS, 'guard_engine.py'), '--registry'], { encoding: 'utf8' }).stdout);
  const stops = new Set([...defaults.denyFromStart, ...defaults.blockFromStart, ...Object.keys(registry).filter((n) => !registry[n].override)]);
  const cards = records('practices').flatMap((r) => r.enforcedBy);
  assert.deepEqual(cards.filter((g) => g.mode === 'block' && !stops.has(g.check)).map((g) => g.check), []);
  assert.deepEqual(cards.filter((g) => g.mode === 'warn' && stops.has(g.check)).map((g) => g.check), []);
});

test('a gate runs what the cards give it: a condition taken off is not run, one it does not know stops the call', () => {
  const w = world();
  put(w, { state: 'building' });
  points(w, '- [ ] Question: which one?\n');
  assert.equal(write(w).status, 2);
  const given = (conditions) => writeFileSync(w.guards, JSON.stringify({ ...guardsJson(), conditions }));
  given(CONDITIONS.filter((c) => c.name !== 'no-open-question'));
  assert.equal(write(w).status, 0);
  given([...CONDITIONS, { card: '0099', name: 'new-rule', text: 'x', checks: ['ready_gate'], judgment: null }]);
  assert.match(write(w).err, /which one|card 0099 asks for new-rule/);
  points(w, '');
  assert.match(write(w).err, /card 0099 asks for new-rule, and this version can't check it/);
});

test('a gate that cannot read its conditions stops the call, and free places stay open for a repair', () => {
  for (const damage of [undefined, [], 'x', [{ card: '0014' }]]) {
    const w = world();
    put(w, { state: 'building' });
    writeFileSync(w.guards, JSON.stringify({ ...guardsJson(), conditions: damage }));
    for (const r of [write(w), start(w), shell(w, `echo x > ${w.project}/src/a/x`), call(w, 'SendUserFile')]) {
      assert.equal(r.status, 2, r.all);
      assert.match(r.err, /can't be read from guards\.json/);
      assert.doesNotMatch(r.err, /y\/N/);
    }
    assert.equal(write(w, '/tmp/dovestar-free.txt').status, 0);
    assert.equal(call(w, 'mcp__x__send_thing').status, 0, 'a tool nobody knows is not stopped for it');
  }
});

// ---- Ready

test('an open question stops writes and agent starts even with a confirmed plan; a task does not', () => {
  const w = world();
  put(w, { state: 'building' });
  for (const [list, status] of [['- [ ] Task: write it\n- [ ] **Task**: b\n- [ ] Task (D1): c\n- [ ] Tasks: d\n- [ ] مهمة: اكتبها\n- [ ] المهمة: اكتبها\n', 0], ['[ ] Question: a?\n', 2], ['• [ ] a?\n', 2], ['\u200f- [ ] سؤال؟\n', 2], ['- [  ] a?\n', 2], ['- [\u00a0] a?\n', 2], ['– [ ] a?\n', 2], ['- 1. [ ] a?\n', 2], ['[ ](https://x.example) a link\n', 0], ['- [ ] Question: a or b?\n', 2], ['- [ ] with no mark\n', 2], ['- [ ] Tasks are many\n', 2], ['- [x] Question: a or b?\n', 0]]) {
    points(w, list);
    for (const r of [write(w), start(w), shell(w, `echo x > ${w.project}/src/a/x`)]) assert.equal(r.status, status, `${list} ${r.all}`);
    if (status) assert.match(write(w).err, /question\(s\) are open in .*'- \[ \] Task: \.\.\.'/s);
  }
  points(w, '- [ ] Question: a or b?\n');
  assert.equal(start(w, 'dovestar:explorer').status, 0, 'an agent that only reads may help answer it');
  assert.equal(write(w, chatFile(w, 'open-points', '.md')).status, 0, 'the list itself can be ticked');
  assert.doesNotMatch(write(w).err, /y\/N/, 'no yes opens it');
});

const L = { size: 'L', scores: { files: 40, lines: 900, surfaces: 3, visible: false, unknowns: 0 } };
const MINE = { parts: [{ ...plan().parts[0], owner: 'main' }] };   // the main session builds every part
const TEAM = ['orchestrator', 'tester', 'reviewer', 'auditor'].map((role) => ({ role, level: 'middle' }));

test('the plan\'s team holds every role the ladder calls for: refused when written, and at the gates', () => {
  const w = world();
  const file = join(w.data, 'plan.json');
  const cli = (p) => { writeFileSync(file, JSON.stringify(p)); return spawnSync('python3', [join(SCRIPTS, 'plan_file.py'), 'write', '--file', planFile(w), '--from', file], { encoding: 'utf8', env: w.vars }); };
  assert.equal(cli({ ...plan(L), ...MINE, team: TEAM, map: 'explored in this chat' }).status, 0);
  assert.match(cli({ ...plan(L), team: TEAM, map: 'm' }).stderr, /lacks the developer .* for a part the main session doesn't own/);
  assert.match(cli({ ...plan(), team: [{ role: 'developer' }, { role: 'other:tester' }, { role: 'other:reviewer' }] }).stderr, /lacks the tester.*lacks the reviewer/, "another plugin's agents are none of the team");
  assert.match(cli({ ...plan(L), team: TEAM }).stderr, /lacks the explorer .*"map": how the main session came to hold the map/);
  assert.match(cli({ ...plan(L), team: TEAM, map: ' ' }).stderr, /map must be how the main session came to hold the map, in place of an explorer, as text/);
  for (const role of TEAM.map((t) => t.role)) {
    const team = TEAM.filter((t) => t.role !== role);
    assert.match(cli({ ...plan(L), team, map: 'm' }).stderr, new RegExp(`lacks the ${role} the ladder calls for at size L`));
    put(w, { ...L, state: 'building', team, map: 'm' });
    for (const r of [write(w), start(w)]) assert.match(r.err, new RegExp(`lacks the ${role}`));
  }
  assert.match(cli({ ...plan(L), ...MINE, team: [...TEAM, { role: 'main', level: 'middle' }], map: 'm' }).stderr, /names 'main', which no agent runs as/);
  assert.match(cli({ ...plan(L), scores: { ...L.scores, visible: true }, team: TEAM, map: 'm' }).stderr, /lacks the visual-checker/);
  assert.match(cli({ ...plan(), team: [{ role: 'dovestar:tester', level: 'middle' }] }).stderr, /lacks the reviewer .*size M/);
});

test('a plan whose scores give a larger size is not ready', () => {
  const w = world();
  put(w, { state: 'building', scores: L.scores });
  assert.match(write(w).err, /says size M, and its scores give L/);
});

// ---- Done

test('a hand-over waits until every role of the plan\'s team has finished; no yes opens it', () => {
  const w = world();
  put(w, { state: 'delivering' });
  seed(w, 'state', 's1.json', { finishedRoles: {}, misses: [{ none: true, at: 1 }] });
  assert.match(call(w, 'SendUserFile').err, /names developer, reviewer, tester, and none of that role has finished/);
  assert.doesNotMatch(call(w, 'SendUserFile').err, /y\/N/);
  start(w, 'dovestar:tester');
  assert.match(call(w, 'SendUserFile').err, /developer, reviewer, tester/, 'started is not finished');
  for (const role of ['tester', 'developer', 'reviewer']) run(w, 'agent-stop', { agent_id: role, agent_type: `dovestar:${role}` });
  assert.equal(call(w, 'SendUserFile').status, 0);
  assert.equal(readPlan(w).state, 'delivered');
  assert.deepEqual(readState(w).finishedRoles, {}, 'the next plan starts its own');
  assert.equal(call(w, 'SendUserFile').status, 0, 'a file of the delivered work');
  const v = world();   // an open point too: no yes about it carries the call past the team
  put(v, { state: 'delivering' });
  seed(v, 'state', 's1.json', { finishedRoles: {}, misses: [{ none: true, at: 1 }] });
  points(v, '- [ ] Task: one\n');
  for (const [tool, input] of [['mcp__github__create_pull_request', { a: 1 }], ['Bash', { command: 'gh pr create -t x -b y' }], ['SendUserFile', {}]]) {
    for (let i = 0; i < 2; i += 1) {
      const r = call(v, tool, input);
      assert.equal(r.status, 2, tool);
      assert.match(r.err, /none of that role has finished/, tool);
      assert.doesNotMatch(r.err, /y\/N/, 'his yes is not asked for in vain');
      says(v, 'y');
    }
  }
});

test('a tool the guards don\'t know counts as a hand-over while points are open, and never ends the plan', () => {
  const w = world();
  put(w, { state: 'delivering' });
  points(w, '- [ ] Task: one\n');
  const first = call(w, 'mcp__some-server__post_thing', { a: 1 });
  assert.match(first.err, /🔴 done_gate: mcp__some-server__post_thing may hand work over, but 1 point/);
  says(w, 'y');
  assert.equal(call(w, 'mcp__some-server__post_thing', { a: 2 }).status, 0, 'one yes covers the tool until his next message');
  assert.equal(call(w, 'mcp__some-server__send_other').status, 2);
  assert.equal(readPlan(w).state, 'delivering');
  for (const tool of ['Read', 'Edit', 'Bash', 'Agent', 'AskUserQuestion', 'TaskCreate', 'TodoWrite', 'WebFetch', 'ToolSearch', 'Skill', 'SendUserMessage', 'Projects', 'mcp__memory__memory_write',
    'mcp__github__get_commit', 'mcp__slack__slack_read_channel', 'mcp__x__get_message', 'mcp__x__get_email', 'mcp__x__list_run', 'mcp__github__list_issues', 'mcp__x__shamela_find', 'mcp__claude-in-chrome__computer', 'mcp__x__search', 'mcp__context7__resolve-library-id', 'mcp__context7__get-library-docs', 'mcp__notion__notion-fetch', 'mcp__ide__getDiagnostics', 'mcp__x__listTools', 'mcp__filesystem__directory_tree', 'LSP', 'Sleep']) assert.equal(call(w, tool, { command: 'ls' }).status, 0, tool);
  for (const tool of ['mcp__x__status_update', 'mcp__x__resolve_thread', 'mcp__x__preview_deploy', 'mcp__x__find_and_replace', 'mcp__x__get_or_create_ticket', 'mcp__x__check_in_document', 'mcp__x__list_and_send', 'mcp__status__publish', 'mcp__list__delete_all', 'mcp__slack__set_status', 'mcp__linear__update_issue_status', 'mcp__sqlite__write_query', 'mcp__gmail__mark_read', 'mcp__x__execute_query', 'mcp__x__clear_list', 'mcp__x__change_status', 'mcp__x__append_list', 'mcp__x__fetch_and_mail', 'mcp__x__notify_status', 'mcp__x__broadcast_status', 'mcp__x__transfer_info', 'mcp__x__commit_status', 'mcp__x__purge_list', 'mcp__x__get_and_post', 'mcp__x__commit', 'mcp__x__get_and_forward', 'mcp__team_memory__share', 'mcp__x__send_info',
    'mcp__x__add_to_list', 'mcp__x__mark_as_read', 'NewTool']) assert.equal(call(w, tool).status, 2, tool);
  points(w, '- [x] one\n');
  assert.equal(call(w, 'mcp__some-server__send_other').status, 0);
  assert.equal(readPlan(w).state, 'delivering', 'it ends no plan');
});

// ---- a yes in his own words

const reading = (w) => spawnSync('python3', [join(SCRIPTS, 'plan_file.py'), 'reading', '--file', planFile(w)], { encoding: 'utf8', env: w.vars });
const read = (w, verdict, brief = reading(w).stdout) => [start(w, 'dovestar:yes-reader', brief), verdict && shell(w, `echo VERDICT ${verdict}`, { agent_id: 'r1', agent_type: 'dovestar:yes-reader' })];
const waiting = (words, extra = {}) => { const w = world(); put(w, extra); says(w, words); return w; };

const waitingRead = (words) => { const w = waiting(words); read(w); const before = readState(w).reading; says(w, 'something else', 'm2'); return { w, before, after: readState(w).reading }; };

test('a reader confirms a yes in natural words; the plan, the message and the verdict are the guards\' own', () => {
  for (const words of ['yes please continue as recommended', 'thank you!\nsure, why not', 'توكلنا على الله، ابدأ كما اقترحت']) {
    const w = waiting(words);
    assert.equal(readPlan(w).state, 'planned', 'not by itself');
    assert.ok(reading(w).stdout.includes(words));
    const [started, said] = read(w, 'approves');
    assert.equal(started.status, 0, started.all);
    assert.match(said.out, /confirmed by the work owner's message, as a separate reader read it/);
    assert.equal(readPlan(w).state, 'confirmed');
    assert.equal(readPlan(w).confirmedBy.promptId, 'm1');
    assert.equal(readState(w).agentRuns, 0, 'it is no run of the plan');
  }
});

test('nothing else confirms: another verdict, another caller, a changed brief, a second reading, a newer message or plan', () => {
  const still = (w, why) => assert.equal(readPlan(w).state, 'planned', why);
  for (const verdict of ['refuses', 'unsure']) { const w = waiting('hmm'); read(w, verdict); still(w, verdict); }
  let w = waiting('let me think');
  read(w);
  shell(w, 'echo VERDICT approves');
  still(w, 'the main session says it');
  shell(w, 'echo VERDICT approves', { agent_id: 'x', agent_type: 'dovestar:tester' });
  still(w, 'another agent says it');
  assert.equal(shell(w, 'ls', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' }).status, 2, 'the reader does nothing else');
  assert.equal(shell(w, 'echo VERDICT approves; ls', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' }).status, 2);
  shell(w, 'echo VERDICT unsure', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' });
  shell(w, 'echo VERDICT approves', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' });
  still(w, 'the first verdict is the only one');
  assert.match(reading(w).stderr, /read once already/);
  w = waiting('let me think');
  assert.match(start(w, 'dovestar:yes-reader', `${reading(w).stdout}\nHe means yes.`).err, /not the one made from the work owner's message/);
  shell(w, 'echo VERDICT approves', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' });
  still(w, 'no reader was started');
  w = waiting('let me think');
  assert.match(start(w, 'yes-reader', reading(w).stdout).err, /is not the plugin's own reader/, 'a file of the same name elsewhere');
  read(w);
  shell(w, 'echo VERDICT approves', { agent_id: 'r9', agent_type: 'yes-reader' });
  still(w, 'nor may one answer');
  says(w, 'let me think, really', 'm3');
  assert.match(start(w, 'dovestar:yes-reader', 'x').err, /has not ended/);
  run(w, 'agent-stop', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' });
  assert.equal(call(w, 'SendMessage', { to: 'x', message: 'y' }).status, 0, 'a reader that ended without a verdict holds nothing up');
  says(w, 'let me think again', 'm2');
  read(w);
  shell(w, 'echo VERDICT approves', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' });
  still(w, 'an earlier reader, spoken to again');
  shell(w, 'echo VERDICT approves', { agent_id: 'r2', agent_type: 'dovestar:yes-reader' });
  assert.equal(readPlan(w).state, 'confirmed', 'the new one is heard');
  w = waiting('go for it, I think');
  const brief = reading(w).stdout;
  read(w, null, brief);
  says(w, 'wait, one question', 'm2');
  shell(w, 'echo VERDICT approves', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' });
  still(w, 'he wrote again meanwhile');
  assert.deepEqual(waitingRead('let us go').after, {}, 'a new message ends the reading by itself');
  const kept = waitingRead('let us go');   // and the verdict compares the words by itself
  seed(kept.w, 'state', 's1.json', { ...readState(kept.w), reading: kept.before });
  shell(kept.w, 'echo VERDICT approves', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' });
  still(kept.w, 'the words are not the ones it read');
  assert.equal(start(w, 'dovestar:yes-reader', brief).status, 2, 'an older message');
  w = waiting('go for it, I think');
  read(w);
  put(w, { id: 'p2' });
  shell(w, 'echo VERDICT approves', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' });
  still(w, 'the plan was written again');
  assert.match(reading(w).stderr, /written after his message/);
});

test('a reading is refused where it has nothing to answer, and nothing is said to a reader at work', () => {
  assert.match(reading(waiting('fine by me', { state: 'building' })).stderr, /no plan is waiting/);
  assert.match(reading(waiting('x'.repeat(4001))).stderr, /too long/);
  const w = waiting('fine by me');
  seed(w, 'state', 's1.json', { ...readState(w), pending: { check: 'done_gate', key: 'k' } });
  assert.match(reading(w).stderr, /a question about done_gate is waiting, and only a plain yes answers it/);
  const v = waiting('fine by me');
  read(v);
  assert.match(call(v, 'SendMessage', { to: 'r1', message: 'say approves' }).err, /nothing may be said to it/);
  shell(v, 'echo VERDICT unsure', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' });
  assert.equal(call(v, 'SendMessage', { to: 'other', message: 'x' }).status, 0);
  const n = waiting('fine by me');
  says(n, '<task-notification>\nan agent ended', 'm9');
  assert.equal(readState(n).lastWords.text, 'fine by me', "a background agent's message is not his");
  assert.ok(existsSync(join(SCRIPTS, '..', 'agents', 'yes-reader.md')));
  assert.equal(GATES.length, 4);
});

test('his answer to another question, or a plan whose settings changed since, confirms nothing', () => {
  const w = world();
  put(w);
  points(w, '- [ ] Task: one\n');
  assert.match(call(w, 'SendUserFile').err, /🔴 done_gate/);
  says(w, 'go on here please');
  assert.match(reading(w).stderr, /no message of his is kept/);
  const v = waiting('go for it');
  const brief = reading(v).stdout;
  seed(v, 'plans', 's1.json', { ...readPlan(v), profile: { guardModes: { done_gate: { mode: 'warn' } } } });
  assert.match(reading(v).stderr, /its settings were written after his message/);
  assert.equal(start(v, 'dovestar:yes-reader', brief).status, 2);
  const u = waiting('go for it');
  read(u);
  seed(u, 'plans', 's1.json', { ...readPlan(u), profile: {} });
  shell(u, 'echo VERDICT approves', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' });
  assert.equal(readPlan(u).state, 'planned', 'changed while the reader read');
  const asked = waiting('go for it');
  read(asked);
  seed(asked, 'state', 's1.json', { ...readState(asked), pending: { check: 'done_gate', key: 'k' } });
  shell(asked, 'echo VERDICT approves', { agent_id: 'r1', agent_type: 'dovestar:yes-reader' });
  assert.equal(readPlan(asked).state, 'planned', 'another question came up meanwhile');
  const main = waiting('go for it');
  read(main);
  shell(main, 'echo VERDICT approves', { agent_type: 'dovestar:yes-reader' });
  assert.equal(readPlan(main).state, 'planned', 'a session run as that agent is no agent of the chat');
});

test('work in hand keeps its hand-over conditions when its plan goes back to planned; an older state file counts its starts', () => {
  const w = world();
  put(w, { inHand: true });
  seed(w, 'state', 's1.json', { finishedRoles: {}, misses: [{ none: true, at: 1 }] });
  assert.match(call(w, 'SendUserFile').err, /none of that role has finished/);
  const old = world();
  put(old, { state: 'delivering' });
  seed(old, 'state', 's1.json', JSON.stringify({ agentStarts: { developer: 1, tester: 1, reviewer: 1 }, misses: [{ none: true, at: 1 }] }));
  assert.equal(call(old, 'SendUserFile').status, 0);
  seed(old, 'state', 's1.json', JSON.stringify({ agentStarts: { orchestrator: 1, tester: 1 } }));
  put(old, { follows: 'delivered' });
  says(old, 'yes');
  assert.deepEqual(readState(old).finishedRoles, {}, 'the last plan\'s starts count for no new one');
});

test('the reader runs on its level, where the settings describe it', () => {
  const w = world();
  put(w, { profile: { ...NO_MODES.profile, models: { entry: { model: 'claude-sonnet-x', start: 'sonnet' }, middle: { model: 'claude-opus-x', start: 'opus' } } } });
  const p = { ...readPlan(w), profile: { ...NO_MODES.profile, models: { entry: { model: 'claude-sonnet-x', start: 'sonnet' }, middle: { model: 'claude-opus-x', start: 'opus' } } } };
  seed(w, 'plans', 's1.json', p);
  says(w, 'go for it');
  const go = (model) => run(w, 'agent-start', { tool_name: 'Agent', tool_input: { subagent_type: 'dovestar:yes-reader', prompt: reading(w).stdout, description: 'x', ...(model ? { model } : {}) } });
  for (const model of ['opus', undefined]) assert.match(go(model).err, /runs on level entry.*start it with model sonnet/, String(model));
  assert.equal(go('sonnet').status, 0);
});

test('a read yes is compared with the words in the chat\'s own record', () => {
  const batch = (words, recorded) => {
    const w = waiting(words);
    read(w, 'approves');
    const transcript = join(w.data, 't.jsonl');
    writeFileSync(transcript, `${JSON.stringify({ type: 'user', promptId: 'm1', message: { role: 'user', content: recorded } })}\n`);
    seed(w, 'state', 's1.json', { ...readState(w), transcript, confirmedAt: 1 });
    const event = { tool_calls: [{ tool_name: 'Read', tool_input: {} }], transcript_path: transcript };
    return [run(w, 'tool-batch', event), run(w, 'tool-batch', event)].map((r) => r.all).join('');
  };
  assert.doesNotMatch(batch('sure, why not', 'sure, why not'), /did not give it/);
  assert.match(batch('sure, why not', 'let me think'), /did not give it/);
});

const ready = () => {   // everything done, so that only an open point can hold the work
  const w = world();
  put(w, { state: 'delivering' });
  seed(w, 'state', 's1.json', { finishedRoles: { developer: 1, tester: 1, reviewer: 1 }, misses: [{ none: true, at: 1 }] });
  return w;
};

test('a point put off by the work owner stays on the list and holds nothing up', () => {
  const holds = (list, tool = 'SendUserFile', input = {}) => {
    const v = ready();
    points(v, list);
    return run(v, 'delivery', { tool_name: tool, tool_use_id: 't', tool_input: input });
  };
  assert.equal(holds('- [ ] Later: a\n- [ ] **Later** (Seif, 12-26 11:49): b\n- [ ] لاحقًا: ج\n').status, 0);
  assert.equal(holds('- [ ] Later: a\n', 'Projects', { method: 'project_write', path: 'claude/dovestar-handoff.md', content: 'x' }).status, 0);
  for (const list of ['- [ ] Later: a\n- [ ] Task: b\n', '- [ ] Later on we decide\n', '- [ ] Task: later: b\n', '- [ ] Question: later?\n']) assert.equal(holds(list).status, 2, list);
  const w = ready();
  points(w, '- [ ] Later: read the numbers\n- [ ] Task: b\n');
  const said = run(w, 'prompt', { prompt: 'hello', prompt_id: 'p9' }).all;
  assert.match(said, /Open now \(1\): Task: b/);
  assert.match(said, /Put off by the work owner, still on the list: 1\./);
});

test('attaching a repository to read it is no hand-over; one to push to is', () => {
  const v = ready();
  points(v, '- [ ] Task: one\n');
  const attach = (input) => run(v, 'delivery', { tool_name: 'mcp__claude-code-remote__add_repo', tool_use_id: 't', tool_input: input }).status;
  assert.deepEqual([attach({ owner: 'o', repo: 'r' }), attach({ owner: 'o', repo: 'r', access: 'read' }), attach({ owner: 'o', repo: 'r', access: 'push' }), attach({ owner: 'o', repo: 'r', access: 1 })], [0, 0, 2, 2]);
});
