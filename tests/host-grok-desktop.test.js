// The adapter of Grok Build's desktop app, once Cursor (decision 0060), and what installs it, with inputs as its
// reference gives them and as others recorded them. Not seen in the app itself.
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { cleanup, makeWorld, plan, seed } from './guard-helpers.js';
import { BRIEF, PUSH, SECRET, checkWorld, confirmed, hostRun, passed, planOf, state } from './host-helpers.js';

const made = [];
after(() => cleanup(made));
const go = (w, stage, event) => {
  const r = hostRun(w, 'grok-desktop', stage, { session_id: undefined, cwd: undefined, conversation_id: 's1', generation_id: 'g1', workspace_roots: [w.project], ...event });
  assert.equal(r.status, 0, r.err);
  return { ...r, json: r.json, denied: r.json.permission === 'deny' ? r.json.agent_message : '' };
};
const call = (tool_name, tool_input, extra = {}) => ({ hook_event_name: 'preToolUse', tool_use_id: 'c1', tool_name, tool_input, ...extra });

test('a stop is JSON whose reason goes to the model and to the user', () => {
  const r = go(confirmed(made), 'shell', call('Shell', { command: PUSH, working_directory: '/p' }));
  assert.match(r.denied, /release_guard/);
  assert.match(r.json.user_message, /release_guard/);
  assert.equal(go(confirmed(made), 'shell', call('Shell', { command: 'git status' })).out, '');
});

test('a file is written, changed or deleted only after the yes, and read for secrets', () => {
  for (const [tool, input] of [['Write', { file_path: 'src/a.py', content: 'x' }], ['Write', { path: 'src/a.py', contents: 'x' }], ['StrReplace', { path: 'src/a.py', old_string: 'a', new_string: 'b' }], ['Delete', { file_path: 'src/a.py' }]]) {
    assert.match(go(makeWorld(made), 'write', call(tool, input)).denied, /writing src\/a\.py before/, tool);
    assert.equal(go(confirmed(made), 'write', call(tool, input)).denied, '', tool);
  }
  assert.match(go(confirmed(made), 'write', call('Write', { path: 'src/a.py', contents: SECRET })).denied, /secrets_in_write/);
});

test('a note from before a call and the reminder are told with the result of the next call', () => {
  const w = makeWorld(made);
  go(w, 'session-start', { hook_event_name: 'sessionStart', is_background_agent: false });
  assert.match(go(w, 'prompt', { hook_event_name: 'beforeSubmitPrompt', prompt: 'add a file', attachments: [] }).json.additional_context, /Dovestar reminder:/);
  const next = { hook_event_name: 'postToolUse', tool_name: 'Read', tool_input: {}, tool_output: '{}' };
  assert.match(go(w, 'carried', next).json.additional_context, /the plugin's folder is[\s\S]*Dovestar reminder:/);
  assert.equal(go(w, 'carried', next).out, '');
});

const say = (w, prompt, conversation_id = 's1') => go(w, 'prompt', { hook_event_name: 'beforeSubmitPrompt', prompt, conversation_id });
const start = (w, subagent_type, id, conversation_id = 's1') => go(w, 'agent-start', call('Task', { subagent_type, prompt: `Owner: D1\n${BRIEF}`, description: 'd' }, { tool_use_id: id, conversation_id }));
const remove = (w, conversation_id) => go(w, 'shell', call('Shell', { command: 'rm src/a.py' }, { conversation_id })).denied;

test('the work owner\'s yes confirms the plan', () => {
  const w = makeWorld(made);
  seed(w, 'plans', 's1.json', plan());
  say(w, 'yes');
  assert.equal(planOf(w).state, 'confirmed');
});

test('an agent\'s calls, under an id that nothing names, are judged by the plan and the role of the chat that waits for it', () => {
  const w = confirmed(made);
  start(w, 'dovestar:reviewer', 't1');
  assert.equal(remove(w, 's1'), '', 'the chat itself, whose message was not seen');
  assert.match(remove(w, 'a1'), /read_only_roles/);
  assert.match(remove(w, 'a1'), /read_only_roles/, 'also at its second call');
  start(w, 'dovestar:tester', 't2', 'a1');
  assert.doesNotMatch(remove(w, 'a2'), /before the plan/, 'an agent of an agent');
});

test('a chat taken for an agent is the work owner\'s again with his message', () => {
  const w = confirmed(made);
  seed(w, 'plans', 's2.json', plan());
  start(w, 'dovestar:reviewer', 't1');
  assert.match(remove(w, 's2'), /read_only_roles/);
  say(w, 'yes', 's2');
  assert.equal(planOf({ ...w, session: 's2' }).state, 'confirmed');
  assert.doesNotMatch(remove(w, 's2'), /read_only_roles/);
});

test('an agent that nobody waits for can\'t push for a guarded chat; beside a quiet one it is let be', () => {
  for (const guarded of [true, false]) {
    const w = makeWorld(made), env = { DOVESTAR_GUARDS: '' };
    rmSync(join(w.project, '.dovestar'), { recursive: true });
    const quiet = (stage, event) => hostRun(w, 'grok-desktop', stage, { session_id: undefined, cwd: undefined, conversation_id: 's1', workspace_roots: [w.project], ...event }, env);
    quiet('prompt', { hook_event_name: 'beforeSubmitPrompt', prompt: guarded ? 'guards on' : 'hello' });
    const pushed = [1, 2].map(() => quiet('shell', call('Shell', { command: PUSH }, { conversation_id: 'x1' })).json.agent_message ?? '');
    assert.equal(/release_guard/.test(pushed[1]), guarded, pushed.join('|'));
  }
});

test('a guarded chat not heard from for a day turns no guards on beside a quiet one', () => {
  const w = makeWorld(made), env = { DOVESTAR_GUARDS: '' };
  rmSync(join(w.project, '.dovestar'), { recursive: true });
  const quiet = (stage, event) => hostRun(w, 'grok-desktop', stage, { session_id: undefined, cwd: undefined, conversation_id: 'old', workspace_roots: [w.project], ...event }, env);
  quiet('prompt', { hook_event_name: 'beforeSubmitPrompt', prompt: '/dovestar:plan' });
  const edit = (id) => quiet('write', call('Write', { file_path: 'src/a.py', content: 'x' }, { conversation_id: id })).json.agent_message ?? '';
  assert.match(edit('x1'), /ready_gate/);
  const dir = join(w.data, 'agents'), path = join(dir, readdirSync(dir).find((n) => n.endsWith('.json')));
  writeFileSync(path, readFileSync(path, 'utf8').replace(/"old": [\d.]+/, `"old": ${Date.now() / 1000 - 86400}`));
  edit('x2');
  assert.equal(edit('x2'), '');
});

test('without a folder for its notes, and with damaged ones, harmless calls go on and a push is stopped', () => {
  const w = confirmed(made);
  start(w, 'dovestar:reviewer', 't1');
  const dir = join(w.data, 'agents');
  for (const name of readdirSync(dir).filter((n) => n.endsWith('.json'))) for (const text of ['[]', '{"waiting":[]}', '{"agents":{"s1":3}}', '{"waiting":{"t":[["s1"],null]}}', '{"chats":{"s1":[]}}', 'x']) {
    writeFileSync(join(dir, name), text);
    assert.equal(go(w, 'shell', call('Shell', { command: 'ls' })).denied, '', text);
  }
  rmSync(dir, { recursive: true });
  writeFileSync(dir, '');
  assert.equal(go(w, 'shell', call('Shell', { command: 'ls' })).denied, '');
  assert.match(go(w, 'shell', call('Shell', { command: PUSH })).denied, /release_guard/);
});

test('a command is judged in the folder its input names', () => {
  const w = confirmed(made);
  assert.match(go(w, 'shell', call('Shell', { command: 'sed -i s/a/b/ plans/s1.json', working_directory: w.data })).denied, /guard_data/);
});

test('notes from several calls before one result are all told', () => {
  const w = confirmed(made), run = (text) => spawnSync('python3', ['-B', '-c', `from hosts import plain\nplain.keep("s1","PreToolUse",${JSON.stringify(text)})`], { env: { ...process.env, PYTHONPATH: join(import.meta.dirname, '..', 'plugin', 'scripts'), CLAUDE_PLUGIN_DATA: w.data } });
  for (const text of ['one', 'two', 'one']) run(text);
  assert.equal(go(w, 'carried', { hook_event_name: 'postToolUse', tool_name: 'Read' }).json.additional_context, 'one\ntwo');
});

test('two agents of different roles are both of the chat, and held to neither role', () => {
  const w = confirmed(made);
  say(w, 'go on');
  start(w, 'dovestar:reviewer', 't1');
  start(w, 'dovestar:developer', 't2');
  for (const id of ['a1', 'a2']) assert.equal(remove(w, id), '', id);
});

test('a chat of the work owner\'s own is never taken for an agent, nor is one while two chats wait', () => {
  const w = confirmed(made);
  say(w, 'go on');
  start(w, 'dovestar:reviewer', 't1');
  say(w, 'plan this with Dovestar', 's2');
  assert.match(remove(w, 's2'), /src\/a\.py before/);
  start(w, 'dovestar:reviewer', 't2', 's2');
  assert.doesNotMatch(remove(w, 'x1'), /read_only_roles/);
});

test('a review counts at the agent\'s end', () => {
  const w = confirmed(made), input = { subagent_type: 'dovestar:reviewer', prompt: BRIEF, description: 'd' };
  assert.equal(go(w, 'agent-start', call('Task', input)).denied, '');
  go(w, 'after-check', { ...call('Task', input), hook_event_name: 'postToolUse', tool_output: '{"status":"success"}' });
  assert.equal(state(w).reviewedAt ?? null, null);
  assert.equal(go(w, 'agent-stop', { hook_event_name: 'subagentStop', subagent_type: 'dovestar:reviewer', status: 'completed' }).out, '');
  assert.ok(state(w).reviewedAt);
  const v = confirmed(made), waited = { ...call('Task', { ...input, run_in_background: false }) };
  go(v, 'agent-start', waited);
  go(v, 'after-check', { ...waited, hook_event_name: 'postToolUse', tool_output: '{"status":"success"}' });
  assert.ok(state(v).reviewedAt, 'one that was waited for');
});

test('a check counts as passed by its exit code', () => {
  const ends = (tool_output) => {
    const w = checkWorld(made);
    go(w, 'after-check', { ...call('Shell', { command: 'npm test' }), hook_event_name: 'postToolUse', tool_output });
    return passed(w);
  };
  assert.deepEqual([ends('{"exitCode":0,"stdout":"ok"}'), ends('{"exitCode":1,"stdout":"no"}'), ends('ok')], [true, false, false]);
});

test('a server\'s tool is judged once, at the hook that names its server', () => {
  const w = confirmed(made);
  const mcp = (mcp_server_name, tool_name) => go(w, 'delivery', { hook_event_name: 'beforeMCPExecution', mcp_server_name, tool_name, tool_input: '{}' }).denied;
  assert.match(mcp('github', 'merge_pull_request'), /connector_writes/);
  assert.equal(mcp('github', 'list_issues'), '');
  assert.equal(go(w, 'delivery', call('MCP:merge_pull_request', {})).out, '');
  assert.equal(go(w, 'delivery', call('Read', {})).out, '');
});

const SETUP = join(import.meta.dirname, '..', 'plugin', 'scripts', 'hosts', 'grok_desktop', 'setup.py');
const home = () => {
  const dir = mkdtempSync(join(tmpdir(), 'dovestar-desktop-'));
  made.push(dir);
  mkdirSync(join(dir, '.cursor'));
  const at = (...parts) => join(dir, '.cursor', ...parts);
  return { at, json: (...parts) => JSON.parse(readFileSync(at(...parts), 'utf8')), setup: (step, script = SETUP) => spawnSync('python3', ['-B', script, step], { encoding: 'utf8', env: { ...process.env, HOME: dir } }) };
};
const IN = ['plugins', 'local', 'dovestar'];

test('its install moves the hooks to the person\'s file, beside those there, once also when run again', () => {
  const h = home(), own = { version: 1, hooks: { preToolUse: [{ command: './mine.sh' }], stop: [{ command: './end.sh' }] } };
  writeFileSync(h.at('hooks.json'), JSON.stringify(own), { mode: 0o600 });
  for (const time of [1, 2]) {
    const r = h.setup('install');
    assert.equal(r.status, 0, r.stderr);
    const { hooks } = h.json('hooks.json');
    assert.equal(hooks.preToolUse[0].command, './mine.sh');
    assert.equal(hooks.preToolUse.filter((one) => one.command.includes(' shell grok-desktop')).length, 1, `time ${time}`);
    assert.doesNotMatch(JSON.stringify(hooks), /CURSOR_PLUGIN_ROOT/);
  }
  assert.deepEqual(h.json(...IN, 'hooks', 'grok-desktop.json').hooks, {}, 'the folder runs none of them a second time');
  assert.deepEqual(h.json('hooks.json.before-dovestar'), own);
  assert.equal(h.setup('install', h.at(...IN, 'scripts', 'hosts', 'grok_desktop', 'setup.py')).status, 1, 'not from the copy itself');
  assert.equal(h.setup('remove').status, 0);
  assert.deepEqual(h.json('hooks.json'), own);
  for (const name of ['hooks.json', 'hooks.json.before-dovestar']) assert.equal(statSync(h.at(name)).mode & 0o777, 0o600, name);
  writeFileSync(h.at('hooks.json'), '{"hooks":{}}');
  h.setup('install');
  assert.deepEqual(h.json('hooks.json.before-dovestar'), { hooks: {} }, 'the copy is of the file as it was this time');
  assert.equal(h.json('hooks.json').version, 1);
  h.setup('remove');
  assert.equal(existsSync(h.at(...IN)), false);
});

test('its hook, as the install wrote it, stops a push', () => {
  const h = home();
  h.setup('install');
  const { command } = h.json('hooks.json').hooks.preToolUse.find((one) => one.command.includes(' shell '));
  const input = JSON.stringify({ ...call('Shell', { command: PUSH }), conversation_id: 'c', workspace_roots: [h.at()] });
  const r = spawnSync('bash', ['-c', command], { input, cwd: h.at(), encoding: 'utf8', env: { ...process.env, HOME: join(h.at(), '..'), CLAUDE_PLUGIN_DATA: '', DOVESTAR_GUARDS: 'always' } });
  assert.equal(JSON.parse(r.stdout).permission, 'deny', r.stderr);
});

test('a hooks file it can\'t read, or a folder that is not Dovestar\'s, is left as it is', () => {
  const h = home();
  for (const text of ['{ not json', '[]', '{"hooks":{"stop":"x"}}']) {
    writeFileSync(h.at('hooks.json'), text);
    assert.equal(h.setup('install').status, 1, text);
    assert.match(h.setup('install').stderr, /hooks\.json/);
    assert.equal(readFileSync(h.at('hooks.json'), 'utf8'), text);
    assert.equal(existsSync(h.at(...IN)), false);
  }
  writeFileSync(h.at('hooks.json'), '{}');
  mkdirSync(h.at('plugins', 'local'), { recursive: true });
  symlinkSync(h.at(), h.at(...IN));
  assert.match(h.setup('install').stderr, /is a link/);
  assert.equal(readFileSync(h.at('hooks.json'), 'utf8'), '{}');
  assert.equal(h.setup('other').status, 2);
});

test('git\'s pushes are turned off for what a command starts only once the user asks, and never as an allowance', () => {
  const w = confirmed(made);
  const ask = () => { const { out } = hostRun(w, 'grok-desktop', 'shell', { hook_event_name: 'preToolUse', conversation_id: 's1', workspace_roots: [w.project], tool_name: 'Shell', tool_use_id: 'c1', tool_input: { command: 'make', working_directory: w.project } }); return out.trim() ? JSON.parse(out) : {}; };
  assert.equal(ask().updated_input, undefined);
  const path = join(w.project, '.dovestar', 'profile.md');
  writeFileSync(path, `${readFileSync(path, 'utf8')}\n## Caps\n\n- Pushes off in programs: on\n`);
  assert.match(ask().updated_input.command, /the-user-pushes.*; make$/);
  assert.equal(ask().updated_input.working_directory, w.project);
  assert.equal(ask().permission, undefined);
});
