// The GitHub Copilot adapter (decision 0059), with the hook inputs Copilot CLI 1.0.129 was seen to give; those of VS
// Code's Local sessions are from its documentation and source.
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import { SCRIPTS, cleanup, makeWorld, plan, seed } from './guard-helpers.js';
import { BRIEF, PUSH, SECRET, checkWorld, confirmed, hostRun, passed, planOf, state } from './host-helpers.js';

const made = [];
after(() => cleanup(made));
// denied: the reason the call was stopped for, "" when it goes on.
const go = (w, stage, event) => {
  const r = hostRun(w, 'copilot', stage, { timestamp: '2026-12-26T18:20:10.748Z', ...event });
  assert.equal(r.status, 0, r.err);
  return { ...r, json: r.json, denied: r.json.permissionDecision === 'deny' ? r.json.permissionDecisionReason : '' };
};
const call = (tool_name, tool_input) => ({ hook_event_name: 'PreToolUse', tool_use_id: 'c1', tool_name, tool_input });

test('a denial is JSON with its reason, and exit 0, since beside exit 2 the reason is dropped', () => {
  const r = go(confirmed(made), 'shell', call('Bash', { command: PUSH, description: 'x' }));
  assert.equal(r.status, 0);
  assert.equal(r.json.permissionDecision, 'deny');
  assert.match(r.json.permissionDecisionReason, /release_guard/);
  assert.equal(r.json.hookSpecificOutput.permissionDecisionReason, r.json.permissionDecisionReason);
});

test('its file tools wait for the yes, under its own field names', () => {
  for (const [tool, input] of [['Write', { path: 'src/a.py', file_text: 'x' }], ['Edit', { path: 'src/a.py', old_str: 'x', new_str: 'y' }],
    ['create_file', { filePath: 'src/a.py', content: 'x' }], ['replace_string_in_file', { filePath: 'src/a.py', oldString: 'x', newString: 'y' }]]) {
    assert.match(go(makeWorld(made), 'write', call(tool, input)).denied, /writing src\/a\.py before/, tool);
    assert.equal(go(confirmed(made), 'write', call(tool, input)).denied, '', tool);
  }
});

test('what is written is read for secrets, in every file of the call', () => {
  for (const [tool, input] of [['Write', { path: 'src/a.py', file_text: SECRET }], ['Edit', { path: 'src/a.py', old_str: 'x', new_str: SECRET }],
    ['multi_replace_string_in_file', { replacements: [{ filePath: 'src/a.py', newString: 'x' }, { filePath: 'src/b.py', newString: SECRET }] }],
    ['Edit', { input: `*** Begin Patch\n*** Add File: src/a.py\n+x\n*** Add File: src/b.py\n+${SECRET}\n*** End Patch` }]]) {
    assert.match(go(confirmed(made), 'write', call(tool, input)).denied, /secrets_in_write/, tool);
  }
});

test('a stage says nothing of a call it was not meant for, as where matchers are ignored', () => {
  const w = makeWorld(made);
  for (const stage of ['write', 'agent-start', 'shell']) {
    for (const tool of ['read_file', 'Read']) {
      const r = go(w, stage, call(tool, { path: 'a' }));
      assert.deepEqual([r.status, r.out], [0, ''], `${stage} ${tool}`);
    }
  }
});

test('the reminder reaches the model through the hook that follows the message, once', () => {
  const w = makeWorld(made);
  go(w, 'prompt', { hook_event_name: 'UserPromptSubmit', prompt: 'add a file' });
  const next = { session_id: undefined, sessionId: 's1', cwd: w.project, prompt: 'add a file', transformedPrompt: 'NOW\n\nadd a file' };
  const r = go(w, 'carried', next);
  assert.equal(r.status, 0);
  assert.match(r.json.modifiedTransformedPrompt, /^NOW\n\nadd a file\n\n[\s\S]*Dovestar reminder:/);
  assert.equal(go(w, 'carried', next).out, '');
});

test('an agent\'s brief is no message of the work owner\'s, and gets no reminder', () => {
  const w = makeWorld(made);
  seed(w, 'plans', 's1.json', plan());
  const agent = { session_id: 'agent-1', agent_id: 'agent-1', agent_type: 'dovestar:tester', parent_agent_id: 's1' };
  assert.equal(go(w, 'prompt', { hook_event_name: 'UserPromptSubmit', prompt: 'yes', ...agent }).out, '');
  assert.equal(planOf(w).state, 'planned');
  go(w, 'prompt', { hook_event_name: 'UserPromptSubmit', prompt: 'yes' });
  assert.equal(planOf(w).state, 'confirmed');
  assert.equal(go(w, 'carried', { sessionId: 'agent-1', session_id: undefined, agentId: 'agent-1', parentAgentId: 's1', prompt: 'x', transformedPrompt: 'x' }).out, '');
});

test('an agent\'s call is judged by its chat\'s plan', () => {
  const agent = { session_id: 'agent-1', agent_id: 'agent-1', agent_type: 'dovestar:reviewer', parent_agent_id: 's1' };
  assert.equal(go(confirmed(made), 'shell', { ...call('Bash', { command: 'git status' }), ...agent }).denied, '');
  assert.match(go(confirmed(made), 'shell', { ...call('Bash', { command: 'rm src/a.py' }), ...agent }).denied, /read_only_roles/);
  assert.match(go(confirmed(made), 'shell', { ...call('Bash', { command: PUSH }), ...agent }).denied, /release_guard/);
});

test('a finished reviewer counts as the review; one in the background when it stops', () => {
  const start = { tool_name: 'Agent', tool_use_id: 'c7', tool_input: { agent_type: 'dovestar:reviewer', prompt: BRIEF, mode: 'sync' } };
  const w = confirmed(made);
  go(w, 'agent-start', { hook_event_name: 'PreToolUse', ...start });
  const r = go(w, 'after-check', { hook_event_name: 'PostToolUse', ...start, tool_result: { result_type: 'success', text_result_for_llm: 'done' } });
  assert.ok(state(w).reviewedAt);
  assert.doesNotMatch(r.out, /agentId/);
  const v = confirmed(made);
  const behind = { ...start, tool_input: { ...start.tool_input, mode: 'background' } };
  go(v, 'agent-start', { hook_event_name: 'PreToolUse', ...behind });
  go(v, 'after-check', { hook_event_name: 'PostToolUse', ...behind, tool_result: { result_type: 'success', text_result_for_llm: 'started' } });
  assert.equal(state(v).reviewedAt ?? null, null);
  go(v, 'agent-stop', { hook_event_name: 'SubagentStop', session_id: 'a1', agent_id: 'a1', agent_type: 'dovestar:reviewer', parent_agent_id: 's1' });
  assert.ok(state(v).reviewedAt);
});

test('notes stand where Copilot reads them, and the start names no Claude Code', () => {
  const r = go(confirmed(made), 'session-start', { hook_event_name: 'SessionStart', source: 'new' });
  assert.match(r.json.additionalContext, /the plugin's folder is \//);
  assert.equal(r.json.hookSpecificOutput.additionalContext, r.json.additionalContext);
  assert.doesNotMatch(r.json.additionalContext, /Claude Code|claude --version|is not wired/);
});

test('Claude Code\'s wiring, which names no host, is read as Copilot\'s where its hooks\' variable stands', () => {
  const w = confirmed(made);
  const r = hostRun(w, '', 'shell', call('Bash', { command: PUSH }), { COPILOT_PLUGIN_ROOT: '/p' });
  assert.deepEqual([r.status, r.json.permissionDecision], [0, 'deny']);
  assert.equal(hostRun(w, '', 'shell', call('Bash', { command: PUSH })).status, 2);
});

test('its sandbox is not read, and the script that shows one says so', () => {
  const w = makeWorld(made);
  const r = spawnSync('python3', [join(SCRIPTS, 'sandbox.py'), 'show', '--project', w.project], { env: { ...w.vars, DOVESTAR_HOST: 'copilot' }, encoding: 'utf8' });
  assert.deepEqual([r.status, r.stderr], [0, '']);
  assert.match(r.stdout, /can't read this tool's sandbox/);
});

test('its GitHub server\'s writes are the user\'s, its reads and VS Code\'s search are not', () => {
  const w = confirmed(made);
  for (const tool of ['github-mcp-server-merge_pull_request', 'mcp_github_merge_pull_request']) assert.match(go(w, 'delivery', call(tool, {})).denied, /connector_writes/, tool);
  for (const tool of ['github-mcp-server-list_issues', 'mcp_github_get_me', 'github_repo', 'sql', 'Read', 'skill', 'task_complete', 'run_notebook_cell']) assert.equal(go(w, 'delivery', call(tool, {})).denied, '', tool);
});

test('a check is taken as passed only when its text ends with exit code 0', () => {
  const ends = (text, mode) => {
    const w = checkWorld(made);
    go(w, 'after-check', { hook_event_name: 'PostToolUse', tool_use_id: 'c1', tool_name: 'Bash', tool_input: { command: 'npm test', mode }, tool_result: { result_type: 'success', text_result_for_llm: text } });
    return passed(w);
  };
  assert.equal(ends('ok 1\n<shellId: 0 completed with exit code 0>', 'sync'), true);
  assert.equal(ends('ok 1\n<shellId: 0 completed with exit code 1>', 'sync'), false);
  assert.equal(ends('<command with shellId: 0 is still running after 30 seconds.>', 'sync'), false);
  assert.equal(ends('<command started in background with shellId: 0>', 'async'), false);
});

test('its editor tool\'s view is a read, and a task of VS Code\'s runs its command', () => {
  assert.equal(go(makeWorld(made), 'write', call('Edit', { command: 'view', path: 'src/a.py' })).out, '');
  const [first, ...rest] = PUSH.split(' ');
  assert.match(go(confirmed(made), 'shell', call('create_and_run_task', { task: { label: 'x', type: 'shell', command: first, args: rest } })).denied, /release_guard/);
});

test('a developer in the background that ended leaves the next one known by its owner', () => {
  const w = confirmed(made);
  const behind = (id, owner) => {
    const it = { tool_name: 'Agent', tool_use_id: id, tool_input: { agent_type: 'dovestar:developer', prompt: `Owner: ${owner}\n${BRIEF}`, mode: 'background' } };
    go(w, 'agent-start', { hook_event_name: 'PreToolUse', ...it });
    go(w, 'after-check', { hook_event_name: 'PostToolUse', ...it, tool_result: { result_type: 'success', text_result_for_llm: 'started' } });
  };
  const agent = (id) => ({ session_id: id, agent_id: id, agent_type: 'dovestar:developer', parent_agent_id: 's1' });
  behind('c1', 'D1');
  go(w, 'agent-stop', { hook_event_name: 'SubagentStop', ...agent('a1') });
  assert.deepEqual(state(w).pendingAgents, {});
  behind('c2', 'D2');
  assert.match(go(w, 'write', { ...call('Write', { path: 'src/a.py', file_text: 'x' }), ...agent('a2') }).denied, /belongs to main, and D2/);
});
