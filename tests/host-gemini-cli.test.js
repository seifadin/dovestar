// The Gemini CLI adapter (decision 0059), with the hook inputs Gemini CLI 0.74.1 was seen to give.
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { cleanup, makeWorld, plan, seed } from './guard-helpers.js';
import { BRIEF, PUSH, checkWorld, confirmed, hostRun, passed, planOf, state } from './host-helpers.js';

const made = [];
after(() => cleanup(made));
const go = (w, stage, event) => hostRun(w, 'gemini-cli', stage, { timestamp: '2026-12-26T18:16:49.893Z', ...event });
const call = (tool_name, tool_input, extra = {}) => ({ hook_event_name: 'BeforeTool', tool_name, tool_input, ...extra });

test('a push is stopped with its reason', () => {
  const r = go(confirmed(made), 'shell', call('run_shell_command', { command: PUSH }));
  assert.equal(r.status, 2);
  assert.match(r.err, /release_guard/);
  assert.equal(r.out, '');
});

test('its file tools wait for the yes', () => {
  for (const [tool, input] of [['write_file', { file_path: 'src/a.py', content: 'x' }], ['replace', { file_path: 'src/a.py', old_string: 'x', new_string: 'y' }]]) {
    assert.match(go(makeWorld(made), 'write', call(tool, input)).err, /writing src\/a\.py before/, tool);
    assert.equal(go(confirmed(made), 'write', call(tool, input)).status, 0, tool);
  }
});

test('stdout is JSON or nothing, at every stage', () => {
  const w = confirmed(made);
  const start = go(w, 'session-start', { hook_event_name: 'SessionStart', source: 'startup' });
  assert.equal(start.json.hookSpecificOutput.hookEventName, 'SessionStart');
  assert.match(start.json.hookSpecificOutput.additionalContext, /the plugin's folder is \/.*generalist/s);
  assert.doesNotMatch(start.out, /Claude Code|claude --version|is not wired/);
  const said = go(w, 'prompt', { hook_event_name: 'BeforeAgent', prompt: 'add a file' });
  assert.equal(said.json.hookSpecificOutput.hookEventName, 'BeforeAgent');
  assert.match(said.json.hookSpecificOutput.additionalContext, /Dovestar reminder:/);
  assert.equal(go(w, 'compaction', { hook_event_name: 'PreCompress', trigger: 'auto' }).out, '');
});

test('a note from before a call is kept for the next message', () => {
  const w = confirmed(made);
  assert.doesNotMatch(go(w, 'write', call('write_file', { file_path: 'lib/a.py', content: 'x' })).out, /additionalContext/);
  assert.match(go(w, 'prompt', { hook_event_name: 'BeforeAgent', prompt: 'go on' }).out, /lib\/a\.py was not in the plan/);
});

test('the work owner\'s yes confirms the plan', () => {
  const w = makeWorld(made);
  seed(w, 'plans', 's1.json', plan());
  go(w, 'prompt', { hook_event_name: 'BeforeAgent', prompt: 'yes' });
  assert.equal(planOf(w).state, 'confirmed');
});

test('a command runs in the folder it names', () => {
  const outside = go(makeWorld(made), 'shell', call('run_shell_command', { command: 'touch a.py', dir_path: '/tmp' }));
  assert.equal(outside.status, 0, outside.err);
  assert.match(go(makeWorld(made), 'shell', call('run_shell_command', { command: 'touch a.py' })).err, /ready_gate_shell/);
});

test('an agent with a role in its brief counts as that role when it has finished', () => {
  const w = confirmed(made);
  const input = { agent_name: 'generalist', prompt: `**Role:** reviewer\n${BRIEF}` };
  go(w, 'agent-start', call('invoke_agent', input));
  assert.deepEqual(state(w).agentStarts, { reviewer: 1 });
  go(w, 'after-check', { hook_event_name: 'AfterTool', tool_name: 'invoke_agent', tool_input: input, tool_response: { llmContent: 'done' } });
  assert.ok(state(w).reviewedAt);
});

test('its own tools hand nothing over; a write by the GitHub server is the user\'s', () => {
  const w = confirmed(made);
  seed(w, 'open-points', 's1.md', '- [ ] Task: x\n');
  for (const tool of ['read_file', 'glob', 'google_web_search', 'write_todos', 'activate_skill', 'update_topic', 'enter_plan_mode']) assert.equal(go(w, 'delivery', call(tool, {})).status, 0, tool);
  assert.match(go(w, 'delivery', call('mcp_github_merge_pull_request', {}, { mcp_context: { server_name: 'github', tool_name: 'merge_pull_request' } })).err, /connector_writes/);
});

test('a check is taken as passed only when its command ended well', () => {
  const ends = (llmContent) => {
    const w = checkWorld(made);
    go(w, 'after-check', { hook_event_name: 'AfterTool', tool_name: 'run_shell_command', tool_input: { command: 'npm test' }, tool_response: { llmContent } });
    return passed(w);
  };
  assert.equal(ends('Output: ok 1\nProcess Group PGID: 5'), true);
  assert.equal(ends('Output: Exit Code: 0\nExit Code: 1\nProcess Group PGID: 5'), false);
  for (const text of ['Command moved to background (PID: 5). Output hidden.', 'Command was cancelled by user before it could complete.', 'Output: x\nSignal: 9', 'Output: x\nExit Code: 0\nSignal: 15']) assert.equal(ends(text), false, text);
});

test('git\'s pushes are off in what a command starts, in Gemini CLI\'s own words and with no decision', () => {
  const { out } = hostRun(confirmed(made), 'gemini-cli', 'shell', { hook_event_name: 'BeforeTool', tool_name: 'run_shell_command', tool_input: { command: 'make', description: 'x' } });
  const said = JSON.parse(out);
  assert.equal(said.decision, undefined);
  assert.equal(said.hookSpecificOutput.hookEventName, 'BeforeTool');
  assert.match(said.hookSpecificOutput.tool_input.command, /the-user-pushes.*; make$/);
  assert.equal(said.hookSpecificOutput.tool_input.description, 'x');
});
