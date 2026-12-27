// The GitHub Copilot adapter (decision 0059), with the hook inputs Copilot CLI 1.0.129 was seen to give; those of VS
// Code's Local sessions are from its documentation and source.
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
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

test('text sent to a shell that already runs is judged as the command it is', () => {
  const w = confirmed(made);
  const send = (input, tool = 'write_bash') => go(w, 'shell', call(tool, { shellId: 'a', input, delay: 1 })).denied;
  assert.match(send(`${PUSH}{enter}`), /release_guard/);
  assert.match(send(`cd x{enter}${PUSH}{enter}`), /release_guard/);
  assert.match(send(PUSH, 'write_powershell'), /release_guard/);
  for (const input of ['y{enter}', '{up}{enter}', 'npm test{enter}', '', 5]) assert.equal(send(input), '', String(input));
  const matcher = JSON.parse(readFileSync(join(SCRIPTS, '..', 'hooks', 'copilot.json'), 'utf8')).hooks.PreToolUse.find((e) => e.hooks[0].command.includes(' shell ')).matcher;
  assert.match(matcher, /write_bash/);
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
  for (const tool of ['github-mcp-server-merge_pull_request', 'mcp_github_merge_pull_request', 'mcp_gitlab_accept_merge_request', 'atlassian-mergeBitbucketRepoPullRequest']) assert.match(go(w, 'delivery', call(tool, {})).denied, /connector_writes/, tool);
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

test('git\'s pushes are off in what a command starts: the command is changed, whole and with no allowance', () => {
  const w = confirmed(made);
  const asked = (command, more = {}) => go(w, 'shell', call('Bash', { command, description: 'x', ...more })).json;
  const said = asked('python3 x.py', { mode: 'sync' });
  assert.deepEqual(Object.keys(said.hookSpecificOutput.updatedInput).sort(), ['command', 'description', 'mode']);
  assert.match(said.hookSpecificOutput.updatedInput.command, /^export GIT_CONFIG_PARAMETERS="'url\.the-user-pushes:\/\/.*"; python3 x\.py$/);
  assert.doesNotMatch(JSON.stringify(said), /allow/, 'an allowance would skip the user\'s approval');
  for (const command of ['ls -la', 'cd x && git status', 'cat a | sort', `${said.hookSpecificOutput.updatedInput.command}`, "apply_patch <<'E'\nx\nE"]) assert.equal(asked(command).hookSpecificOutput?.updatedInput, undefined, command);
  for (const command of ['make', './ls', 'npm run x', 'gh pr create', 'ls; bash y.sh', '# why\nnode z.js', 'git commit -m x', 'git merge a']) assert.ok(asked(command).hookSpecificOutput.updatedInput.command.endsWith(command), command);
  const beside = hostRun(w, 'copilot', 'shell', call('Bash', { command: 'make' }), { GIT_CONFIG_PARAMETERS: "'a.b=c'" }).json.hookSpecificOutput.updatedInput.command;
  assert.match(beside, /^export GIT_CONFIG_PARAMETERS="\$\{GIT_CONFIG_PARAMETERS:\+\$GIT_CONFIG_PARAMETERS \}'url/, 'the user\'s own settings stay');
  assert.equal(go(w, 'shell', call('write_bash', { shellId: 'a', input: 'make' })).json.hookSpecificOutput, undefined, 'text to a running shell stays as it is');
  assert.equal(hostRun(w, 'copilot', 'shell', call('Bash', { command: 'make' }), { DOVESTAR_ALLOW_PUSH: '1' }).json.hookSpecificOutput, undefined);
  assert.ok(go(w, 'shell', call('Bash', { command: PUSH })).denied && !go(w, 'shell', call('Bash', { command: PUSH })).json.hookSpecificOutput.updatedInput);
  const quiet = makeWorld(made, { quiet: true });
  assert.equal(hostRun(quiet, 'copilot', 'shell', call('Bash', { command: 'make' }), { DOVESTAR_GUARDS: '' }).json.hookSpecificOutput, undefined, 'only where the guards run');
});

test('the setting that is put in front stops a push from inside a script, in real git, and nothing else', () => {
  const w = confirmed(made);
  const at = (...a) => spawnSync('git', ['-C', w.project, ...a], { encoding: 'utf8' });
  at('init', '-q');
  writeFileSync(join(w.project, 'lines.txt'), `for a in https://h/x.git http://h/x.git ssh://h/x.git git@h:x.git git://h/x.git github.com:o/r; do git remote remove r 2>/dev/null; git remote add r $a; git remote get-url --push r; git remote get-url r; done; ${PUSH.replace('origin main', 'r HEAD')}`);
  writeFileSync(join(w.project, 'x.mjs'), 'import { spawnSync } from "node:child_process";\nspawnSync("bash", [process.env.LINES_FILE], { stdio: "inherit" });');   // what it runs can't be read
  const changed = go(w, 'shell', call('Bash', { command: 'node x.mjs' })).json.hookSpecificOutput.updatedInput.command;
  const ran = spawnSync('bash', ['-c', changed], { cwd: w.project, encoding: 'utf8', env: { PATH: process.env.PATH, HOME: w.project, LINES_FILE: 'lines.txt' } });
  const lines = ran.stdout.trim().split('\n');
  assert.equal(lines.length, 12);
  lines.forEach((line, i) => assert.equal(line.startsWith('the-user-pushes://'), i % 2 === 0, line));
  assert.match(ran.stderr, /the-user-pushes/);
});

test('a check that ran with the setting in front counts as the check that was written', () => {
  const w = checkWorld(made);
  const command = go(w, 'shell', call('Bash', { command: 'npm test' })).json.hookSpecificOutput.updatedInput.command;
  go(w, 'after-check', { ...call('Bash', { command }), hook_event_name: 'PostToolUse', tool_result: { result_type: 'success', text_result_for_llm: 'ok\n<exited with exit code 0>' } });
  assert.ok(passed(w));
});

test('the project\'s Caps line turns it off here', () => {
  const w = confirmed(made);
  const path = join(w.project, '.dovestar', 'profile.md');
  writeFileSync(path, `${readFileSync(path, 'utf8')}\n## Caps\n\n- Pushes off in programs: off\n`);
  assert.equal(go(w, 'shell', call('Bash', { command: 'make' })).json.hookSpecificOutput?.updatedInput, undefined);
});
