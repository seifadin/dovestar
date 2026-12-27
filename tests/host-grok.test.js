// The adapter of Grok Build's terminal tool (decision 0060), with the hook inputs Grok 1.0.116 was seen to give.
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, utimesSync } from 'node:fs';
import { join } from 'node:path';
import { cleanup, makeWorld, plan, seed } from './guard-helpers.js';
import { BRIEF, PUSH, SECRET, checkWorld, confirmed, hostRun, passed, planOf, state } from './host-helpers.js';

const made = [];
after(() => cleanup(made));
const go = (w, stage, event) => hostRun(w, 'grok', stage, { permissionMode: 'default', promptId: 'b127cf6d-31a0', ...event });
const call = (tool_name, tool_input, extra = {}) => ({ hook_event_name: 'PreToolUse', tool_use_id: 'call1', tool_name, tool_input, toolInputTruncated: false, ...extra });
const back = (tool_name, tool_input, toolResult, extra = {}) => ({ ...call(tool_name, tool_input, extra), hook_event_name: 'PostToolUse', toolResult, tool_response: toolResult });
const say = (prompt, extra = {}) => ({ hook_event_name: 'UserPromptSubmit', prompt, ...extra });
const agent = (id, subagentType = 'dovestar:reviewer') => ({ session_id: id, sessionId: id, subagentType });
const begin = (w, id, parent = 's1') => go(w, 'agent-began', { hook_event_name: 'SubagentStart', session_id: parent, sessionId: parent, subagentId: id, subagentType: 'dovestar:reviewer' });

test('a push is stopped in each of its shell tools, a read goes on', () => {
  const w = confirmed(made);
  for (const tool of ['run_terminal_command', 'monitor', 'Shell']) {
    const r = go(w, 'shell', call(tool, { command: PUSH, description: 'x' }));
    assert.equal(r.status, 2, tool);
    assert.match(r.err, /release_guard/);
  }
  assert.equal(go(w, 'shell', call('run_terminal_command', { command: 'git status' })).status, 0);
});

test('its file tools, also by the names that 2.0 took from Cursor, and a write by the shell wait for the yes', () => {
  for (const [stage, tool, input] of [['write', 'write', { file_path: 'src/a.py', content: 'x' }], ['write', 'search_replace', { file_path: 'src/a.py', old_string: 'a', new_string: 'b' }],
    ['write', 'hashline_edit', { file_path: 'src/a.py', edits: [] }], ['write', 'Write', { path: 'src/a.py', contents: 'x' }], ['write', 'StrReplace', { path: 'src/a.py', old_str: 'a', new_str: 'b' }], ['write', 'Delete', { path: 'src/a.py' }], ['write', 'apply_patch', { patch: '*** Begin Patch\n*** Add File: src/a.py\n+x\n*** End Patch' }], ['shell', 'run_terminal_command', { command: 'echo x > src/a.py' }]]) {
    assert.match(go(makeWorld(made), stage, call(tool, input)).err, /src\/a\.py before/, tool);
    assert.equal(go(confirmed(made), stage, call(tool, input)).status, 0, tool);
  }
});

test('what is written is read for secrets, in a file so large that its input comes cut off too', () => {
  const cut = `{"file_path":"src/a.py","content":${JSON.stringify(SECRET).slice(0, -1)}\\nx [truncated]`;
  for (const event of [call('write', { file_path: 'src/a.py', content: SECRET }), call('Write', { path: 'src/a.py', contents: SECRET }), call('hashline_edit', { file_path: 'src/a.py', edits: [{ op: 'x', text: SECRET }] }), call('write', cut, { toolInputTruncated: true }), call('hashline_edit', cut, { toolInputTruncated: true })]) {
    assert.match(go(confirmed(made), 'write', event).err, /secrets_in_write/, event.tool_name);
  }
  assert.match(go(makeWorld(made), 'write', call('write', cut, { toolInputTruncated: true })).err, /src\/a\.py before/);
});

test('the reminder waits for the result of the next call, once, and an agent does not take it', () => {
  const w = makeWorld(made);
  go(w, 'prompt', say('add a file'));
  const next = back('read_file', { target_file: 'a' }, { type: 'Text', text: 'x' });
  begin(w, 'a1');
  assert.equal(go(w, 'carried', { ...next, ...agent('a1') }).out, '');
  assert.match(go(w, 'carried', next).json.hookSpecificOutput.additionalContext, /Dovestar reminder:/);
  assert.equal(go(w, 'carried', next).out, '');
});

test('what the start says is told with the reminder', () => {
  const w = confirmed(made);
  go(w, 'session-start', { hook_event_name: 'SessionStart', source: 'new' });
  go(w, 'prompt', say('go on'));
  const told = go(w, 'carried', back('list_dir', {}, { type: 'Text', text: 'x' })).json.hookSpecificOutput.additionalContext;
  assert.match(told, /the plugin's folder is \/[\s\S]*Dovestar reminder:/);
  assert.doesNotMatch(told, /is not wired|Claude Code/);
});

test('only the work owner\'s own message confirms: not an agent\'s brief, not a message Grok wrote', () => {
  const w = makeWorld(made);
  seed(w, 'plans', 's1.json', plan());
  begin(w, 'a1');
  go(w, 'prompt', say('yes', agent('a1')));
  go(w, 'prompt', say('yes', agent('unknown')));
  for (const id of ['task-completed-1', 'subagent-completed-1', 'notifications-1', 'scheduler-fired-1', 'plan-resume-1', 'parent-agent-message-1']) go(w, 'prompt', say('yes', { promptId: id }));
  assert.equal(planOf(w).state, 'planned');
  go(w, 'prompt', say('yes'));
  assert.equal(planOf(w).state, 'confirmed');
});

test('an agent is held to its role and its files under its chat\'s plan, also one that an agent started', () => {
  const w = confirmed(made);
  begin(w, 'a1');
  begin(w, 'a2', 'a1');
  for (const id of ['a1', 'a2']) assert.match(go(w, 'shell', { ...call('run_terminal_command', { command: 'rm src/a.py' }), ...agent(id) }).err, /read_only_roles/, id);
  const start = { description: 'd', prompt: `Owner: D2\n${BRIEF}`, subagent_type: 'dovestar:developer', background: true };
  assert.equal(go(w, 'agent-start', call('spawn_subagent', start)).status, 0);
  go(w, 'after-check', back('spawn_subagent', start, { type: 'Text', text: 'Subagent started in background.\nsubagent_id: a3\ndescription: d' }));
  begin(w, 'a3');
  assert.match(go(w, 'write', { ...call('write', { file_path: 'src/a.py', content: 'x' }), ...agent('a3', 'dovestar:developer') }).err, /belongs to main, and D2/);
});

test('a long stop names the file that holds all of it, in what Grok shows of it', () => {
  const w = confirmed(made);
  seed(w, 'open-points', 's1.md', '- [ ] Task: one thing\n');
  const { err } = go(w, 'delivery', call('slack__send_message', {}));
  const path = err.slice(0, 256).match(/in full now: (\S+\.txt) It starts: .*done_gate/)[1];
  assert.match(readFileSync(path, 'utf8'), /done_gate[\s\S]*\(y\/N\)/);
});

test('of the reasons kept in files the latest twenty stay, and one that can\'t be removed changes nothing', () => {
  const w = confirmed(made);
  seed(w, 'open-points', 's1.md', '- [ ] Task: one thing\n');
  for (let i = 0; i < 25; i += 1) seed(w, 'stops', `old${i}.txt`, 'x');
  mkdirSync(join(w.data, 'stops', 'aaa-folder'));
  utimesSync(join(w.data, 'stops', 'aaa-folder'), 1, 1);
  assert.match(go(w, 'delivery', call('slack__send_message', {})).err, /in full now: \S+\.txt It starts/);
  assert.equal(readdirSync(join(w.data, 'stops')).length, 21);
});

test('an agent whose start was not kept can\'t push, also in a quiet project', () => {
  const w = makeWorld(made);
  rmSync(join(w.project, '.dovestar'), { recursive: true });
  for (let i = 0; i < 2; i += 1) assert.match(hostRun(w, 'grok', 'shell', { ...call('run_terminal_command', { command: PUSH }), ...agent('lost') }, { DOVESTAR_GUARDS: '' }).err, /release_guard/);
});

test('an agent\'s compaction leaves nothing for the chat; the same id without a type is a chat of its own', () => {
  const w = confirmed(made);
  begin(w, 'a1');
  go(w, 'compaction', { hook_event_name: 'PreCompact', trigger: 'auto', session_id: 'a1', sessionId: 'a1' });
  for (const id of ['s1', 'a1']) assert.equal(existsSync(join(w.data, 'carried', `${id}.json`)), false, id);
  assert.match(go(w, 'write', { ...call('write', { file_path: 'src/a.py', content: 'x' }), session_id: 'a1', sessionId: 'a1' }).err, /src\/a\.py before/);
});

test('a review counts when its agent has ended, waited for or not', () => {
  for (const background of [true, false]) {
    const w = confirmed(made), input = { prompt: BRIEF, subagent_type: 'dovestar:reviewer', ...(background ? {} : { background }) };
    go(w, 'agent-start', call('spawn_subagent', input));
    go(w, 'after-check', back('spawn_subagent', input, background ? { type: 'Text', text: 'subagent_id: a1' } : { type: 'SubagentCompleted', subagent_id: 'a1', output: 'done' }));
    assert.equal(Boolean(state(w).reviewedAt), !background);
    begin(w, 'a1');
    go(w, 'agent-stop', { hook_event_name: 'SubagentStop', ...agent('a1'), subagentId: 'a1', phase: 'gate' });
    assert.ok(state(w).reviewedAt);
  }
});

test('a check counts as passed by its exit code; one gone on in the background does not', () => {
  const ends = (result) => {
    const w = checkWorld(made);
    go(w, 'after-check', back('run_terminal_command', { command: 'npm test' }, result));
    return passed(w);
  };
  assert.equal(ends({ type: 'Bash', output: [111], output_for_prompt: 'exit: 0\nok', exit_code: 0 }), true);
  assert.equal(ends({ type: 'Bash', output: [], output_for_prompt: 'exit: 1\n', exit_code: 1 }), false);
  assert.equal(ends({ type: 'BackgroundTaskStarted', task_id: 't', status: 'running' }), false);
});

test('its own tools hand nothing over; a write by a GitHub server is the user\'s', () => {
  const w = confirmed(made);
  seed(w, 'open-points', 's1.md', '- [ ] Task: one thing\n');
  for (const tool of ['read_file', 'todo_write', 'Read', 'TodoWrite', 'spawn_subagent', 'get_command_or_subagent_output', 'web_search', 'github__list_issues']) assert.equal(go(w, 'delivery', call(tool, {})).status, 0, tool);
  assert.match(go(w, 'delivery', call('github__merge_pull_request', {})).err, /connector_writes/);
  assert.match(go(w, 'delivery', call('slack__send_message', {})).err, /done_gate/);
});

test('git\'s pushes are off in what a command starts; the changed input is whole', () => {
  const { out } = hostRun(confirmed(made), 'grok', 'shell', call('run_terminal_command', { command: 'make', description: 'x' }));
  const { updatedInput, permissionDecision } = JSON.parse(out).hookSpecificOutput;
  assert.equal(permissionDecision, undefined);
  assert.match(updatedInput.command, /the-user-pushes.*; make$/);
  assert.equal(updatedInput.description, 'x');
});
