// The host port (decision 0030): the guards read a host only through its adapter, and the adapter answers
// everything the port names.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync, readdirSync, readlinkSync } from 'node:fs';
import { join } from 'node:path';
import { SCRIPTS } from './guard-helpers.js';

const py = (code, input = '') => {
  const r = spawnSync('python3', ['-B', '-c', `import json,sys\nimport hosts\nfrom hosts import port\nh=hosts.current()\n${code}`], { input, encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS } });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};

const files = (dir = SCRIPTS, at = '') => readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory()
  ? files(join(dir, e.name), `${at}${e.name}/`) : e.name.endsWith('.py') ? [`${at}${e.name}`] : []));
// Claude Code's own field and tool names, as code would use them (in quotes); prose may name them, and the state keeps a
// missing agent_type under that name (first_use).
const HOST_NAMES = /["'](?:tool_name|tool_input|tool_response|tool_use_id|hookSpecificOutput|additionalContext|transcript_path|subagent_type|agent_type|scratchpad_dir|isSidechain|run_in_background|PreToolUse|PostToolUse|Bash|Monitor|PowerShell|NotebookEdit)["']/;

test('no script outside the adapters reads a host field or names a host tool', () => {
  const all = files();
  assert.ok(all.includes('hosts/claude_code.py') && all.length > 25);
  const found = all.filter((f) => !f.startsWith('hosts/') && HOST_NAMES.test(readFileSync(join(SCRIPTS, f), 'utf8').replaceAll('first_use("agent_type"', '')));
  assert.deepEqual(found, []);
  assert.match('event.get("tool_name")', HOST_NAMES, 'a planted read is caught');
});

test('every adapter answers everything the port names', () => {
  const doc = readFileSync(join(SCRIPTS, 'hosts', 'port.py'), 'utf8').split('"""')[1];
  const named = [...doc.matchAll(/^ {2}([A-Za-z_]+)(?:\(|\s{2,})/gm)].map((m) => m[1]);
  assert.ok(named.length >= 8, named.join(' '));
  const lacks = py(`import importlib\nprint(json.dumps({n: [a for a in ${JSON.stringify(named)} if not hasattr(importlib.import_module("hosts." + m), a)] for n, m in hosts.ADAPTERS.items()}))`);
  assert.deepEqual(lacks, { 'claude-code': [], copilot: [], codex: [], 'gemini-cli': [] });
});

test('each kind of tool call is told apart, and a call is read lazily', () => {
  const kinds = py('print(json.dumps([h.read({"tool_name": t}).kind for t in ("Bash","Monitor","PowerShell","Edit","Write","NotebookEdit","Agent","Task","Read",None)]))');
  assert.deepEqual(kinds, ['shell', 'shell', 'powershell', 'write', 'write', 'write', 'agent', 'agent', 'other', 'shell']);
  const odd = py('e=h.read({"tool_name":"Edit","tool_input":{"edits":5,"file_path":"a"}})\nprint(json.dumps([e.written_path, e.command, e.output]))');
  assert.deepEqual(odd, ['a', '', ''], 'a malformed field fails only what reads it');
});

test('the shell stage is wired to every tool the adapter says runs commands', () => {
  const stages = JSON.parse(readFileSync(join(SCRIPTS, 'stages.json'), 'utf8')).stages;
  assert.deepEqual(stages.find((s) => s.name === 'shell').matcher.split('|'), py('print(json.dumps(h.SHELL_TOOLS))'));
});

test('a denial and a note are told the way the host reads them', () => {
  const [deny, note, plain] = py('t={"event":"PreToolUse"}\nprint(json.dumps([h.reply(t,"no","w"), h.reply(t,None,"n"), h.reply({"event":"UserPromptSubmit"},None,"n")]))');
  assert.deepEqual(deny, ['', 'no\nw\n', 2]);
  assert.deepEqual(JSON.parse(note[0]), { hookSpecificOutput: { hookEventName: 'PreToolUse', additionalContext: 'n' } });
  assert.deepEqual(plain, ['n\n', '', 0]);
});

const PLUGIN = join(SCRIPTS, '..');
const json = (...path) => JSON.parse(readFileSync(join(PLUGIN, ...path), 'utf8'));
const OTHERS = ['copilot', 'codex', 'gemini-cli'];
const ask = (code, env) => {
  const clean = Object.fromEntries(Object.entries(process.env).filter(([k]) => !/^(?:DOVESTAR_HOST|COPILOT_|CODEX_|GEMINI_)/.test(k)));
  const r = spawnSync('python3', ['-B', '-c', `import json,hosts\nh=hosts.current()\nprint(json.dumps(${code}))`], { encoding: 'utf8', env: { ...clean, PYTHONPATH: SCRIPTS, ...env } });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};

test('a hook runs with the adapter its wiring names, a script with its shell\'s', () => {
  const chosen = (env) => ask('h.NAME', env);
  assert.equal(chosen({}), 'Claude Code');
  assert.equal(chosen({ DOVESTAR_HOST: 'codex', COPILOT_CLI: '1' }), 'Codex', 'the wiring comes first');
  assert.equal(chosen({ DOVESTAR_HOST: 'nothing-known' }), 'Claude Code');
  assert.deepEqual([chosen({ COPILOT_CLI: '1' }), chosen({ CODEX_THREAD_ID: 'x' }), chosen({ GEMINI_CLI: '1' })], ['GitHub Copilot', 'Codex', 'Gemini CLI']);
});

test('each host has a hook for every stage but those its adapter says it lacks, under its own name', () => {
  const stages = json('scripts', 'stages.json').stages.map((s) => s.name);
  for (const host of OTHERS) {
    const [wiring, absent, carries] = ask('[h.WIRING, h.ABSENT, h.CARRIES]', { DOVESTAR_HOST: host });
    const hooks = Object.values(json(...wiring).hooks).flat().flatMap((e) => e.hooks);
    const wired = hooks.map((h) => h.command.match(/guard\.sh" ([a-z-]+) ([a-z-]+)$/));
    assert.ok(wired.every((m) => m?.[2] === host), host);
    assert.deepEqual(wired.map((m) => m[1]).sort(), [...stages.filter((s) => !absent.includes(s)), ...(carries ? ['carried'] : [])].sort(), host);
    assert.ok(hooks.every((h) => h.timeout === (host === 'gemini-cli' ? 10000 : 10)), `${host}: ten seconds, in its own unit`);
  }
});

test('every manifest gives the same name, version and description', () => {
  const main = json('.claude-plugin', 'plugin.json');
  for (const path of [['.plugin', 'plugin.json'], ['.codex-plugin', 'plugin.json'], ['..', 'gemini-extension.json']]) {
    const other = json(...path);
    assert.deepEqual([other.name, other.version, other.description], [main.name, main.version, main.description], path.join('/'));
    if (other.hooks) assert.ok(json(...other.hooks.replace('./', '').split('/')).hooks, path.join('/'));
  }
  assert.equal(readlinkSync(join(PLUGIN, '..', 'skills')), 'plugin/skills', 'Gemini CLI finds the skills at the top');
});
