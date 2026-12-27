// The Codex adapter (decision 0059), with the hook inputs Codex 0.180.0 was seen to give.
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { SCRIPTS, cleanup, makeWorld, plan, seed } from './guard-helpers.js';
import { BRIEF, PUSH, SECRET, checkWorld, confirmed, hostRun, passed, planOf, state } from './host-helpers.js';

const made = [];
after(() => cleanup(made));
const go = (w, stage, event) => hostRun(w, 'codex', stage, { turn_id: 't1', model: 'gpt-x', permission_mode: 'default', ...event });
const patch = (...lines) => ({ hook_event_name: 'PreToolUse', tool_name: 'apply_patch', tool_use_id: 'c1', tool_input: { command: ['*** Begin Patch', ...lines, '*** End Patch'].join('\n') } });
const shell = (command) => ({ hook_event_name: 'PreToolUse', tool_name: 'Bash', tool_use_id: 'c1', tool_input: { command } });

test('a push is stopped with its reason, a read goes on', () => {
  const w = confirmed(made);
  const stopped = go(w, 'shell', shell(PUSH));
  assert.equal(stopped.status, 2);
  assert.match(stopped.err, /release_guard/);
  assert.equal(go(w, 'shell', shell('git status')).status, 0);
});

test('another site\'s connector: its reads and its talk are no hand-over, its writes are the user\'s', () => {
  const w = confirmed(made);
  const ask = (tool_name) => go(w, 'delivery', { hook_event_name: 'PreToolUse', tool_name, tool_use_id: 'c1', tool_input: {} }).err;
  for (const name of ['mcp__gitlab__search', 'mcp__atlassian__search', 'mcp__atlassian__getAccessibleAtlassianResources', 'mcp__atlassian__executeRead', 'mcp__gitlab__create_issue']) assert.equal(ask(name), '', name);
  assert.match(ask('mcp__gitlab__accept_merge_request'), /connector_writes/);
});

test('a patch waits for the yes, and goes on after it', () => {
  const early = go(makeWorld(made), 'write', patch('*** Add File: src/a.py', '+x = 1'));
  assert.equal(early.status, 2);
  assert.match(early.err, /writing src\/a\.py before the work is ready/);
  assert.equal(go(confirmed(made), 'write', patch('*** Add File: src/a.py', '+x = 1')).status, 0);
});

test('every file of a patch is judged, whichever place it has', () => {
  assert.match(go(confirmed(made), 'write', patch('*** Update File: src/a.py', '@@', '+x = 1', '*** Add File: src/b.py', `+${SECRET}`)).err, /secrets_in_write/);
  const w = confirmed(made);
  const records = go(w, 'write', patch('*** Add File: src/a.py', '+x', `*** Update File: ${w.data}/plans/s1.json`, '@@', '+{}'));
  assert.equal(records.status, 2);
  assert.match(records.err, /guard_data_protected/);
  const v = confirmed(made);
  assert.match(go(v, 'write', patch('*** Update File: src/a.py', `*** Move to: ${v.data}/plans/s1.json`)).err, /guard_data_protected/, 'where a file is moved to counts');
});

test('two files outside the plan both join it', () => {
  const w = confirmed(made);
  const r = go(w, 'write', patch('*** Add File: lib/a.py', '+x', '*** Add File: lib/b.py', '+y'));
  assert.equal(r.status, 0, r.err);
  assert.deepEqual(planOf(w).parts[0].files, ['src/**', 'lib/a.py', 'lib/b.py']);
});

test('a patch that names no file is stopped', () => {
  assert.match(go(confirmed(made), 'write', patch()).err, /names no file/);
});

test('the work owner\'s yes confirms the plan; an agent\'s brief that says yes does not', () => {
  const w = makeWorld(made);
  seed(w, 'plans', 's1.json', plan());
  const said = { hook_event_name: 'UserPromptSubmit', prompt: 'yes' };
  assert.equal(go(w, 'prompt', { ...said, agent_id: 'a1', agent_type: 'worker' }).out, '');
  assert.equal(planOf(w).state, 'planned');
  assert.match(go(w, 'prompt', said).out, /recorded as confirmed/);
  assert.equal(planOf(w).state, 'confirmed');
});

test('an agent gets its role from its brief, and its end counts as that role\'s', () => {
  const w = confirmed(made);
  const start = { tool_name: 'spawn_agent', tool_use_id: 'c7', tool_input: { message: `Role: reviewer\n${BRIEF}`, agent_type: 'default' } };
  go(w, 'agent-start', { hook_event_name: 'PreToolUse', ...start });
  assert.deepEqual(state(w).agentStarts, { reviewer: 1 });
  go(w, 'after-check', { hook_event_name: 'PostToolUse', ...start, tool_response: '{"agent_id":"a9","nickname":null}' });
  assert.equal(state(w).agents.a9.role, 'reviewer');
  assert.equal(state(w).reviewedAt ?? null, null, 'it has only started');
  go(w, 'agent-stop', { hook_event_name: 'SubagentStop', agent_id: 'a9', agent_type: 'default' });
  assert.ok(state(w).reviewedAt);
});

test('a plan\'s levels are not held against Codex\'s own models', () => {
  const w = confirmed(made, { profile: { models: { entry: { model: 'claude-haiku-4-5', start: 'haiku' } }, guardModes: { agent_level: { mode: 'deny' } } }, team: [{ role: 'tester', level: 'entry' }] });
  const r = go(w, 'agent-start', { hook_event_name: 'PreToolUse', tool_name: 'spawn_agent', tool_input: { message: 'Role: tester', model: 'gpt-x' } });
  assert.doesNotMatch(r.err, /agent_level/);
});

test('the start says where the plugin is, and nothing about Claude Code', () => {
  const r = go(confirmed(made), 'session-start', { hook_event_name: 'SessionStart', source: 'startup' });
  assert.equal(r.status, 0);
  assert.match(r.out, /the plugin's folder is \/.*spawn_agent/s);
  assert.doesNotMatch(r.out, /Claude Code|claude --version|is not wired/);
});

test('its own tools hand nothing over; a write by the GitHub connector is the user\'s', () => {
  const w = confirmed(made);
  seed(w, 'open-points', 's1.md', '- [ ] Task: x\n');
  for (const tool of ['update_plan', 'view_image', 'apply_patch', 'spawn_agent', 'wait', 'write_stdin']) assert.equal(go(w, 'delivery', { hook_event_name: 'PreToolUse', tool_name: tool, tool_input: {} }).status, 0, tool);
  assert.match(go(w, 'delivery', { hook_event_name: 'PreToolUse', tool_name: 'mcp__github__merge_pull_request', tool_input: {} }).err, /connector_writes/);
});

const ran = (command, tool_response) => ({ hook_event_name: 'PostToolUse', tool_name: 'Bash', tool_use_id: 'c1', tool_input: { command }, tool_response });

test('a check is not taken as passed, since Codex does not say how a command ended', () => {
  const w = checkWorld(made);
  go(w, 'after-check', ran('npm test', 'not ok 1\n# fail 1'));
  assert.equal(passed(w), false);
  assert.equal(go(w, 'shell', shell('npm test')).status, 0);
});

test('its agents\' tools are known with their group\'s name in front, a server\'s tool of the same name is not', () => {
  const w = confirmed(made);
  seed(w, 'open-points', 's1.md', '- [ ] Task: one thing\n');
  for (const tool of ['multi_agent_v1send_input', 'multi_agent_v1wait_agent', 'collaborationsend_message', 'interrupt_agent', 'stop_agent', 'clockcurr_time', 'mcp_utilsread_mcp_resource', 'update_plan']) {
    assert.equal(go(w, 'delivery', { hook_event_name: 'PreToolUse', tool_name: tool, tool_use_id: 'c1', tool_input: { message: 'x' } }).status, 0, tool);
  }
  assert.match(go(w, 'delivery', { hook_event_name: 'PreToolUse', tool_name: 'mcp__chat__send_message', tool_use_id: 'c1', tool_input: { message: 'x' } }).err, /done_gate/);
});

// Its newer agent tools answer a start with the task's name and no id.
const start = (role, id) => ({ tool_name: 'spawn_agent', tool_use_id: id, tool_input: { task_name: 'r', message: `Role: ${role}\n${BRIEF}` } });
const started = (w, role, id) => {
  assert.equal(go(w, 'agent-start', { hook_event_name: 'PreToolUse', ...start(role, id) }).status, 0);
  go(w, 'after-check', { hook_event_name: 'PostToolUse', ...start(role, id), tool_response: JSON.stringify({ task_name: '/root/r', nickname: 'Ada' }) });
};

test('an agent whose start gives no id is held to its brief\'s role while it is the only one unknown', () => {
  const w = confirmed(made);
  started(w, 'reviewer', 'c7');
  const agent = { agent_id: 'a1', agent_type: 'explorer' };   // Codex's own agent, not Dovestar's role of that name
  assert.match(go(w, 'shell', { ...shell('rm src/a.py'), ...agent }).err, /read_only_roles/);
  go(w, 'agent-stop', { hook_event_name: 'SubagentStop', ...agent });
  assert.ok(state(w).reviewedAt);
  const two = confirmed(made);
  started(two, 'reviewer', 'c7');
  started(two, 'tester', 'c8');
  assert.equal(go(two, 'agent-stop', { hook_event_name: 'SubagentStop', ...agent }).out, '', 'plain text would be an error there');
  assert.match(JSON.stringify(state(two).notices), /was not recorded/);
  assert.equal(state(two).reviewedAt ?? null, null);
  go(two, 'agent-stop', { hook_event_name: 'SubagentStop', agent_id: 'a2', agent_type: 'default' });
  assert.deepEqual(state(two).pendingAgents, {}, 'both are over');
  go(two, 'agent-start', { hook_event_name: 'PreToolUse', ...start('tester', 'c9') });   // it failed: no answer came
  go(two, 'prompt', { hook_event_name: 'UserPromptSubmit', prompt: 'go on' });
  started(two, 'reviewer', 'c10');
  go(two, 'agent-stop', { hook_event_name: 'SubagentStop', agent_id: 'a4', agent_type: 'default' });
  assert.ok(state(two).reviewedAt, 'the next one is the only one again');
});

test('an agent whose brief names no owner may write a planned file, and that is said', () => {
  const w = confirmed(made);
  const work = { tool_name: 'spawn_agent', tool_use_id: 'c7', tool_input: { message: BRIEF, agent_type: 'worker' } };
  go(w, 'agent-start', { hook_event_name: 'PreToolUse', ...work });
  go(w, 'after-check', { hook_event_name: 'PostToolUse', ...work, tool_response: '{"agent_id":"a1"}' });
  const r = go(w, 'write', { ...patch('*** Add File: src/a.py', '+x'), agent_id: 'a1', agent_type: 'worker' });
  assert.equal(r.status, 0, r.err);
  assert.match(r.out, /owner is unknown/);
});

test('two files of one patch that each need a yes are asked for once each', () => {
  const w = confirmed(made);
  const p = { pending: { check: 'x', key: 'x|write|b', what: 'w' }, earlier: [{ check: 'x', key: 'x|write|a', what: 'w' }] };
  const r = spawnSync('python3', ['-c', `import json,sys;sys.path.insert(0,sys.argv[1]);from checks.prompt import same_call;d=json.loads(sys.argv[2]);print(json.dumps([p["key"] for p in same_call(d["pending"],d["earlier"],[])]))`, SCRIPTS, JSON.stringify(p)], { env: w.vars, encoding: 'utf8' });
  assert.equal(r.stdout.trim(), '["x|write|a"]', r.stderr);
});

test('a message that is no plain yes is not kept, since no agent can judge it here', () => {
  const w = makeWorld(made);
  seed(w, 'plans', 's1.json', plan());
  go(w, 'prompt', { hook_event_name: 'UserPromptSubmit', prompt: 'sounds great to me, off you go' });
  assert.deepEqual([planOf(w).state, state(w).lastWords], ['planned', {}]);
});

test('an agent that ends twice is one agent, and is never taken for a later one', () => {
  const w = confirmed(made);
  const stop = (id) => go(w, 'agent-stop', { hook_event_name: 'SubagentStop', agent_id: id, agent_type: 'default' });
  started(w, 'tester', 'c1');
  started(w, 'explorer', 'c2');
  stop('a1');
  stop('a1');
  assert.equal(Object.keys(state(w).pendingAgents).length, 2, 'the other still works');
  started(w, 'reviewer', 'c3');
  stop('a2');
  assert.equal(state(w).reviewedAt ?? null, null);
  stop('a3');
  assert.deepEqual([state(w).pendingAgents, state(w).endedUnknown], [{}, {}]);
  started(w, 'reviewer', 'c4');
  stop('a2');
  assert.equal(state(w).reviewedAt ?? null, null, 'an old agent, given more work');
  stop('a4');
  assert.ok(state(w).reviewedAt);
});

test('a start that failed beside one that has ended leaves nothing waiting', () => {
  const w = confirmed(made);
  started(w, 'tester', 'c1');
  go(w, 'agent-start', { hook_event_name: 'PreToolUse', ...start('tester', 'c2') });
  go(w, 'agent-stop', { hook_event_name: 'SubagentStop', agent_id: 'a1', agent_type: 'default' });
  go(w, 'prompt', { hook_event_name: 'UserPromptSubmit', prompt: 'go on' });
  assert.deepEqual(state(w).pendingAgents, {});
});

test('git\'s pushes are turned off for what a command starts only once the user asks: Codex takes a changed command only as allowed', () => {
  const w = confirmed(made);
  const changed = () => { const out = hostRun(w, 'codex', 'shell', { hook_event_name: 'PreToolUse', tool_name: 'Bash', tool_use_id: 'c1', tool_input: { command: 'make' } }).out; return out.trim() ? JSON.parse(out).hookSpecificOutput : undefined; };
  assert.equal(changed()?.updatedInput, undefined);
  const path = join(w.project, '.dovestar', 'profile.md');
  writeFileSync(path, `${readFileSync(path, 'utf8')}\n## Caps\n\n- Pushes off in programs: on\n`);
  assert.equal(changed().permissionDecision, 'allow');
  assert.match(changed().updatedInput.command, /the-user-pushes.*; make$/);
});
