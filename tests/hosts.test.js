// The host port (decision 0030): the guards read a host only through its adapter, and the adapter answers
// everything the port names.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync, readdirSync } from 'node:fs';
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

test('no script outside the adapter reads a host field or names a host tool', () => {
  const all = files();
  assert.ok(all.includes('hosts/claude_code.py') && all.length > 25);
  const found = all.filter((f) => f !== 'hosts/claude_code.py' && HOST_NAMES.test(readFileSync(join(SCRIPTS, f), 'utf8').replaceAll('first_use("agent_type"', '')));
  assert.deepEqual(found, []);
  assert.match('event.get("tool_name")', HOST_NAMES, 'a planted read is caught');
});

test('the adapter answers everything the port names', () => {
  const doc = readFileSync(join(SCRIPTS, 'hosts', 'port.py'), 'utf8').split('"""')[1];
  const named = [...doc.matchAll(/^ {2}([A-Za-z_]+)(?:\(|\s{2,})/gm)].map((m) => m[1]);
  assert.ok(named.length >= 8, named.join(' '));
  assert.deepEqual(py(`print(json.dumps([n for n in ${JSON.stringify(named)} if not hasattr(h, n)]))`), []);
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
