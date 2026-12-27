// The Antigravity adapter (decision 0060), with inputs in the portable format its documentation gives (Agent Plugins
// 1.1.0). Not seen in Antigravity itself.
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { SCRIPTS, cleanup, makeWorld, plan, seed } from './guard-helpers.js';
import { BRIEF, PUSH, SECRET, checkWorld, confirmed, hostRun, passed, planOf, state } from './host-helpers.js';

const made = [];
after(() => cleanup(made));
// Its hooks as hooks.json wires them: the calls go through guard-call.sh, the other two events straight to their stage.
const answer = (r) => {
  assert.equal(r.status, 0, r.err);
  if (r.out) assert.ok(['additional_context', 'decision'].includes(Object.keys(r.json)[0]), 'an empty object is no valid answer');
  return { ...r, json: r.json, denied: r.json.decision === 'deny' ? r.json.reason : '' };
};
const CALL = join('hosts', 'antigravity', 'guard-call.sh');
const before = (w, tool_name, tool_input, env) => answer(hostRun(w, 'antigravity', 'before', { hook_event_name: 'PreToolUse', tool_use_id: 't1', tool_name, tool_input }, env, CALL));
const afterwards = (w, tool_name, tool_input, tool_result) => answer(hostRun(w, 'antigravity', 'after', { hook_event_name: 'PostToolUse', tool_use_id: 't1', tool_name, tool_input, tool_result }, {}, CALL));
const say = (w, prompt) => answer(hostRun(w, 'antigravity', 'prompt', { hook_event_name: 'UserPromptSubmit', prompt }));

test('a push is stopped by JSON with exit 0, a read says nothing at all', () => {
  const w = confirmed(made);
  assert.match(before(w, 'run_command', { CommandLine: PUSH, WaitMsBeforeAsync: 500 }).denied, /release_guard/);
  assert.equal(before(w, 'run_command', { CommandLine: 'git status' }).out, '');
  assert.equal(before(w, 'read_file', { Path: 'a' }).out, '');
});

test('its file tools, today\'s names and the older ones, wait for the yes and are read for secrets', () => {
  for (const [tool, input, text] of [['write_file', { Path: 'src/a.py' }, 'Content'], ['edit_file', { Path: 'src/a.py', Target: 'x' }, 'Replacement'], ['write_to_file', { TargetFile: 'src/a.py' }, 'CodeContent'], ['replace_file_content', { TargetFile: 'src/a.py' }, 'ReplacementContent']]) {
    assert.match(before(makeWorld(made), tool, { ...input, [text]: 'x' }).denied, /writing src\/a\.py before/, tool);
    assert.equal(before(confirmed(made), tool, { ...input, [text]: 'x' }).denied, '', tool);
    assert.match(before(confirmed(made), tool, { ...input, [text]: SECRET }).denied, /secrets_in_write/, tool);
  }
  assert.match(before(confirmed(made), 'multi_replace_file_content', { TargetFile: 'src/a.py', ReplacementChunks: [{ ReplacementContent: SECRET }] }).denied, /secrets_in_write/);
});

test('the reminder and the yes come with the work owner\'s message', () => {
  const w = makeWorld(made);
  seed(w, 'plans', 's1.json', plan());
  assert.match(say(w, 'what is this?').json.additional_context, /Dovestar reminder:/);
  assert.deepEqual([planOf(w).state, state(w).lastWords], ['planned', {}]);
  say(w, 'yes');
  assert.equal(planOf(w).state, 'confirmed');
});

test('every agent that one call starts is judged and counted, by the role in its brief', () => {
  const w = confirmed(made);
  const both = { Subagents: [{ Prompt: `Role: reviewer\n${BRIEF}`, Role: 'r', TypeName: 'x' }, { Prompt: `Role: tester\n${BRIEF}` }] };
  assert.equal(before(w, 'invoke_subagent', both).denied, '');
  afterwards(w, 'invoke_subagent', both, 'started');
  assert.deepEqual([state(w).agentRuns, state(w).agentStarts], [2, { reviewer: 1, tester: 1 }]);
  assert.deepEqual(state(w).finishedRoles, { reviewer: 1, tester: 1 });
  const second = { Subagents: [both.Subagents[0], { Prompt: `Role: developer\n${BRIEF}` }] };
  assert.match(before(makeWorld(made), 'invoke_subagent', second).denied, /ready_gate_agents/, 'the second is judged too: a developer waits for the plan');
});

test('a check never counts as passed, since how it ended is not told', () => {
  const w = checkWorld(made);
  afterwards(w, 'run_command', { CommandLine: 'npm test' }, 'ok');
  assert.equal(passed(w), false);
});

test('a write by a GitHub server is the user\'s, by both ways its servers\' tools are called', () => {
  const w = confirmed(made);
  assert.match(before(w, 'call_mcp_tool', { ServerName: 'github', ToolName: 'merge_pull_request', Arguments: {} }).denied, /connector_writes/);
  for (const tool of ['mcp_github__merge_pull_request', 'mcp_github_merge_pull_request', 'mcp_my_github_push_files', 'mcp_gitlab_accept_merge_request', 'mcp_atlassian_mergeBitbucketRepoPullRequest']) assert.match(before(w, tool, {}).denied, /connector_writes/, tool);
  for (const tool of ['mcp_github_list_issues', 'mcp_github_get_me', 'mcp_notes_get_page']) assert.equal(before(w, tool, {}).denied, '', tool);
  assert.equal(before(w, 'call_mcp_tool', { ServerName: 'github', ToolName: 'list_issues', Arguments: {} }).denied, '');
});

test('a guard that can\'t run stops a command in the words Antigravity reads', () => {
  const w = confirmed(made), engine = join(w.data, 'python3');
  writeFileSync(engine, '#!/bin/sh\nexit 7\n', { mode: 0o755 });
  assert.match(before(w, 'run_command', { CommandLine: 'ls' }, { PATH: `${w.data}:${process.env.PATH}`, DOVESTAR_GUARDS: 'always' }).denied, /failed to run/);
});

test('guard-call.sh sends each tool the adapter names to its stage, and one it can\'t name to all', () => {
  const adapter = readFileSync(join(SCRIPTS, 'hosts', 'antigravity', '__init__.py'), 'utf8').match(/^TOOLS = \{([\s\S]*?)\}/m)[1];
  const script = readFileSync(join(SCRIPTS, CALL), 'utf8');
  const stage = { Bash: 'shell', Write: 'write', Edit: 'write', Agent: 'agent-start' };
  for (const [, tool, as] of adapter.matchAll(/"(\w+)": "(\w+)"/g)) {
    const line = script.split('\n').find((l) => new RegExp(`before:${tool}\\b.*stages=`).test(l));
    assert.match(line ?? '', new RegExp(`stages=\\(${stage[as]} delivery\\)`), tool);
  }
  const twice = { hook_event_name: 'PreToolUse', tool_input: { CommandLine: PUSH, note: { tool_name: 'read_file' } }, tool_name: 'run_command' };
  assert.match(answer(hostRun(confirmed(made), 'antigravity', 'before', twice, {}, CALL)).denied, /release_guard/);
});

test('several edits of one file are read for secrets', () => {
  assert.match(before(confirmed(made), 'edit_file', { Path: 'src/a.py', Edits: [{ Target: 'x', Replacement: SECRET }] }).denied, /secrets_in_write/);
});

test('a large call is judged in time, whether its tool\'s name stands before its input or after it', () => {
  const w = confirmed(made), tool_input = { Path: 'src/a.py', Content: `${SECRET}\n${'x = "1"\n'.repeat(100000)}` }, tool_name = 'write_file';
  for (const order of [{ tool_input, tool_name }, { tool_name, tool_input }]) {
    assert.match(answer(hostRun(w, 'antigravity', 'before', { hook_event_name: 'PreToolUse', tool_use_id: 't1', ...order }, { LC_ALL: 'C.UTF-8' }, CALL)).denied, /secrets_in_write/);
  }
});

test('git\'s own pushes stay on: no hook there can change a command, whatever the project asks', () => {
  const w = confirmed(made);
  const path = join(w.project, '.dovestar', 'profile.md');
  writeFileSync(path, `${readFileSync(path, 'utf8')}\n## Caps\n\n- Pushes off in programs: on\n`);
  assert.equal(before(w, 'run_command', { CommandLine: 'make' }).out.trim(), '');
});
