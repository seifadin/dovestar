// The host port (decision 0030): the guards read a host only through its adapter, and the adapter answers
// everything the port names.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync, readlinkSync, rmSync, symlinkSync } from 'node:fs';
import { tmpdir } from 'node:os';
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
  assert.deepEqual(lacks, { 'claude-code': [], copilot: [], codex: [], 'gemini-cli': [], grok: [], 'grok-desktop': [], antigravity: [] });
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

test('without python3 the reminder comes in the form each host reads, or not where its hook isn\'t heard', () => {
  const bin = mkdtempSync(join(tmpdir(), 'dovestar-no-python-'));
  try {
    for (const tool of ['bash', 'cat', 'dirname', 'grep']) symlinkSync(spawnSync('which', [tool], { encoding: 'utf8' }).stdout.trim(), join(bin, tool));
    const said = (host) => spawnSync(join(bin, 'bash'), [join(SCRIPTS, 'guard.sh'), 'prompt', host], { input: '{}', encoding: 'utf8', env: { PATH: bin, HOME: bin, DOVESTAR_GUARDS: 'always' } }).stdout;
    assert.match(JSON.parse(said('antigravity')).additional_context, /^Dovestar reminder/);
    assert.match(JSON.parse(said('gemini-cli')).hookSpecificOutput.additionalContext, /^Dovestar reminder/);
    assert.match(said('codex'), /^Dovestar reminder/);
    assert.deepEqual(['copilot', 'grok', 'grok-desktop'].map(said), ['', '', '']);
  } finally { rmSync(bin, { recursive: true, force: true }); }
});

const PLUGIN = join(SCRIPTS, '..');
const json = (...path) => JSON.parse(readFileSync(join(PLUGIN, ...path), 'utf8'));
const OTHERS = ['copilot', 'codex', 'gemini-cli', 'grok', 'grok-desktop'];
const ask = (code, env) => {
  const clean = Object.fromEntries(Object.entries(process.env).filter(([k]) => !/^(?:DOVESTAR_HOST|COPILOT_|CODEX_|GEMINI_|GROK_)/.test(k)));
  const r = spawnSync('python3', ['-B', '-c', `import json,hosts\nh=hosts.current()\nprint(json.dumps(${code}))`], { encoding: 'utf8', env: { ...clean, PYTHONPATH: SCRIPTS, ...env } });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};

test('a hook runs with the adapter its wiring names, a script with its shell\'s', () => {
  const chosen = (env) => ask('h.NAME', env);
  assert.equal(chosen({}), 'Claude Code');
  assert.equal(chosen({ DOVESTAR_HOST: 'codex', COPILOT_CLI: '1' }), 'Codex', 'the wiring comes first');
  assert.equal(chosen({ DOVESTAR_HOST: 'nothing-known' }), 'Claude Code');
  assert.deepEqual([chosen({ COPILOT_CLI: '1' }), chosen({ CODEX_THREAD_ID: 'x' }), chosen({ GEMINI_CLI: '1' }), chosen({ GROK_AGENT: '1' })], ['GitHub Copilot', 'Codex', 'Gemini CLI', 'Grok Build']);
  assert.equal(chosen({ GROK_AGENT: 'my-agent' }), 'Claude Code', 'the user\'s own choice of a Grok agent');
});

test('each host has a hook for every stage but those its adapter says it lacks, under its own name', () => {
  const stages = json('scripts', 'stages.json').stages.map((s) => s.name);
  for (const host of OTHERS) {
    const [wiring, absent, carries] = ask('[h.WIRING, h.ABSENT, h.CARRIES]', { DOVESTAR_HOST: host });
    const hooks = Object.values(json(...wiring).hooks).flat().flatMap((e) => e.hooks ?? [e]);
    const wired = hooks.map((h) => h.command.match(/guard\.sh" ([a-z-]+) ([a-z-]+)$/));
    assert.ok(wired.every((m) => m?.[2] === host), host);
    const helpers = [...(carries ? ['carried'] : []), ...(host === 'grok' ? ['agent-began'] : [])];
    const again = host === 'grok-desktop' ? ['delivery'] : [];   // a server's tool has a hook of its own there
    assert.deepEqual(wired.map((m) => m[1]).sort(), [...stages.filter((s) => !absent.includes(s)), ...helpers, ...again].sort(), host);
    assert.ok(hooks.every((h) => h.timeout === (host === 'gemini-cli' ? 10000 : 10)), `${host}: ten seconds, in its own unit`);
  }
});

test('each manifest names its own host\'s hooks', () => {
  for (const [host, folder] of [['copilot', '.plugin'], ['codex', '.codex-plugin'], ['grok', '.grok-plugin'], ['grok-desktop', '.cursor-plugin']]) {
    assert.equal(json(folder, 'plugin.json').hooks.replace(/^\.\//, ''), ask('h.WIRING', { DOVESTAR_HOST: host }).join('/'), host);
  }
});

test('both of Grok Build\'s hooks files send every tool their adapter knows to its stage', () => {
  const stageOf = { Bash: 'shell', Monitor: 'shell', Write: 'write', Edit: 'write', Agent: 'agent-start' };
  for (const [host, tools] of [['grok', 'h.TOOLS'], ['grok-desktop', 'h.plain.CURSOR_TOOLS']]) {
    const [wiring, known] = ask(`[h.WIRING, ${tools}]`, { DOVESTAR_HOST: host }), { hooks } = json(...wiring);
    const before = hooks.PreToolUse ?? hooks.preToolUse, after = hooks.PostToolUse ?? hooks.postToolUse;
    const takes = (list, stage, tool) => list.some((e) => (e.hooks ?? [e])[0].command.includes(`guard.sh" ${stage} `) && new RegExp(`^(?:${e.matcher})$`).test(tool));
    for (const [tool, as] of Object.entries(known).filter(([, name]) => stageOf[name])) {
      assert.ok(takes(before, stageOf[as], tool), `${host}: ${tool}`);
      if (stageOf[as] !== 'write') assert.ok(takes(after, 'after-check', tool), `${host}: ${tool}, after`);
    }
  }
});

test('Antigravity\'s hooks are in the portable format: its events, no matcher, every argument apart', () => {
  const wiring = json('..', 'hooks.json');
  assert.deepEqual(Object.keys(wiring), ['$schema', 'hooks']);
  const root = '${PLUGIN_ROOT}/plugin/scripts';
  assert.deepEqual(Object.fromEntries(Object.entries(wiring.hooks).map(([event, [hook, ...more]]) => [event, [more.length, Object.keys(hook), hook.command, ...hook.args]])), {
    SessionStart: [0, ['command', 'args'], 'bash', `${root}/guard.sh`, 'session-start', 'antigravity'], UserPromptSubmit: [0, ['command', 'args'], 'bash', `${root}/guard.sh`, 'prompt', 'antigravity'],
    PreToolUse: [0, ['command', 'args'], 'bash', `${root}/hosts/antigravity/guard-call.sh`, 'before', 'antigravity'], PostToolUse: [0, ['command', 'args'], 'bash', `${root}/hosts/antigravity/guard-call.sh`, 'after', 'antigravity'],
  });
  assert.equal(json('..', 'plugin.json').$schema.split('/').at(-2), wiring.$schema.split('/').at(-2), 'both files name one version of the format');
});

test('every manifest gives the same name, version and description', () => {
  const main = json('.claude-plugin', 'plugin.json');
  for (const path of [['.plugin', 'plugin.json'], ['.codex-plugin', 'plugin.json'], ['.grok-plugin', 'plugin.json'], ['..', 'gemini-extension.json'], ['.cursor-plugin', 'plugin.json'], ['..', 'plugin.json']]) {
    const other = json(...path);
    assert.deepEqual([other.name, other.version, other.description], [main.name, main.version, main.description], path.join('/'));
    if (other.hooks) assert.ok(json(...other.hooks.replace('./', '').split('/')).hooks, path.join('/'));
  }
  assert.equal(readlinkSync(join(PLUGIN, '..', 'skills')), 'plugin/skills', 'Gemini CLI finds the skills at the top');
});

test('the reminder says what the guards of a host can\'t see, and in Claude Code nothing of the kind', () => {
  for (const [host, says] of [['codex', /write_stdin/], ['antigravity', /how a command ended/], ['grok-desktop', /WriteShellStdin/], ['claude-code', null]]) {
    const r = spawnSync('python3', ['-c', 'import hosts\nfrom prompt_reminder import reminder\nprint(reminder("p", [], ("a", "b"), 0, unseen=hosts.current().UNSEEN))'], { encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS, PYTHONDONTWRITEBYTECODE: '1', DOVESTAR_HOST: host } });
    assert.equal(r.status, 0, r.stderr);
    if (says) assert.match(r.stdout, says, host); else assert.doesNotMatch(r.stdout, /can't see/);
  }
});
