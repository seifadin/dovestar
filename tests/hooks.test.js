// The working hooks: the reminder on every message, and the delivery gate on open points
// (plugin/scripts/prompt_reminder.py, delivery_gate.py). Each rule has a planted case it must
// catch and one it must let through (practice 0003).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, mkdirSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const SCRIPTS = join(import.meta.dirname, '..', 'plugin', 'scripts');

function env() {
  const data = mkdtempSync(join(tmpdir(), 'dovestar-data-'));
  const project = mkdtempSync(join(tmpdir(), 'dovestar-project-'));
  return { data, project, vars: { ...process.env, CLAUDE_PLUGIN_DATA: data, CLAUDE_PROJECT_DIR: project } };
}
const points = (e, session, text) => {
  mkdirSync(join(e.data, 'open-points'), { recursive: true });
  writeFileSync(join(e.data, 'open-points', `${session}.md`), text);
};
function gate(e, input, { shim = false } = {}) {
  const raw = typeof input === 'string' ? input : JSON.stringify(input);
  const [cmd, args] = shim ? ['bash', [join(SCRIPTS, 'delivery-gate.sh')]] : ['python3', [join(SCRIPTS, 'delivery_gate.py')]];
  return spawnSync(cmd, args, { input: raw, env: e.vars, encoding: 'utf8' });
}
const call = (tool, extra = {}) => ({ session_id: 's1', tool_name: tool, tool_input: {}, cwd: '/nowhere', ...extra });

test('gate: an open point blocks handing work over, and names the point', () => {
  const e = env();
  points(e, 's1', '- [x] export the icon\n- [ ] decide the star style\n');
  const r = gate(e, call('SendUserFile'));
  assert.equal(r.status, 2);
  assert.match(r.stderr, /decide the star style/);
  assert.doesNotMatch(r.stderr, /export the icon/);
});

test('gate: every delivery tool is gated, every other tool passes', () => {
  const e = env();
  points(e, 's1', '- [ ] one open point\n');
  for (const tool of ['SendUserFile', 'mcp__claude-artifacts__publish_files', 'mcp__claude-artifacts__edit_version',
    'mcp__github__push_files', 'mcp__github__create_pull_request', 'mcp__Claude_Docs__batch']) {
    assert.equal(gate(e, call(tool)).status, 2, tool);
  }
  for (const tool of ['Bash', 'Read', 'Write', 'Edit', 'WebSearch', 'mcp__claude-artifacts__read_file', 'mcp__github__get_file_contents']) {
    assert.equal(gate(e, call(tool)).status, 0, tool);
  }
});

test('gate: project documents are gated on writes only', () => {
  const e = env();
  points(e, 's1', '- [ ] one open point\n');
  assert.equal(gate(e, call('Projects', { tool_input: { method: 'project_write', path: 'x.md' } })).status, 2);
  assert.equal(gate(e, call('Projects', { tool_input: { method: 'project_delete', path: 'x.md' } })).status, 2);
  assert.equal(gate(e, call('Projects', { tool_input: { method: 'project_read', path: 'x.md' } })).status, 0);
});

test('gate: nothing open, or no list yet, lets delivery through', () => {
  const e = env();
  assert.equal(gate(e, call('SendUserFile')).status, 0);
  points(e, 's1', '- [x] done\n- [x] set aside by the user\n\nnotes are not points\n');
  assert.equal(gate(e, call('SendUserFile')).status, 0);
});

test('gate: each chat has its own list', () => {
  const e = env();
  points(e, 's1', '- [ ] open here\n');
  assert.equal(gate(e, call('SendUserFile', { session_id: 's2' })).status, 0);
});

test("gate: a project's profile adds its own delivery tools", () => {
  const e = env();
  points(e, 's1', '- [ ] open\n');
  mkdirSync(join(e.project, '.dovestar'));
  writeFileSync(join(e.project, '.dovestar', 'profile.md'), '# Profile\n\n## Delivery tools\n- `mcp__drive__upload_file`\n\n## Caps\n- nothing\n');
  assert.equal(gate(e, call('mcp__drive__upload_file')).status, 2);
  assert.equal(gate(e, call('mcp__drive__read_file')).status, 0);
});

test('gate: unreadable input passes with a note, and the shim runs the gate', () => {
  const e = env();
  const r = gate(e, 'not json');
  assert.equal(r.status, 0);
  assert.match(r.stderr, /could not read/);
  points(e, 's1', '- [ ] open\n');
  assert.equal(gate(e, call('SendUserFile'), { shim: true }).status, 2);
});

test("reminder: names this chat's open-points file, lists what's open, never blocks", () => {
  const e = env();
  points(e, 's9', '- [ ] pick the icon\n- [x] done\n');
  const r = spawnSync('bash', [join(SCRIPTS, 'prompt-reminder.sh')], { input: JSON.stringify({ session_id: 's9', prompt: 'hi' }), env: e.vars, encoding: 'utf8' });
  assert.equal(r.status, 0);
  assert.match(r.stdout, /Scope: … · Not: … · Stop: …/);
  assert.ok(r.stdout.includes(join(e.data, 'open-points', 's9.md')));
  assert.match(r.stdout, /Open now \(1\): pick the icon/);
  const fresh = env();
  const bad = spawnSync('bash', [join(SCRIPTS, 'prompt-reminder.sh')], { input: 'not json', env: fresh.vars, encoding: 'utf8' });
  assert.equal(bad.status, 0);
  assert.match(bad.stdout, /Scope:/);
});

test('reminder: creates the open-points folder for a new chat', () => {
  const e = env();
  spawnSync('bash', [join(SCRIPTS, 'prompt-reminder.sh')], { input: JSON.stringify({ session_id: 'new' }), env: e.vars, encoding: 'utf8' });
  assert.ok(existsSync(join(e.data, 'open-points')));
});

test('gate: a hostile or odd chat id never leaves the open-points folder, and never crashes', () => {
  const e = env();
  for (const session_id of ['../../etc/x', '..', '', 5, ['a'], null]) {
    const r = gate(e, call('SendUserFile', { session_id }));
    assert.equal(r.status, 0, JSON.stringify(session_id));
    assert.doesNotMatch(r.stderr, /Traceback/);
  }
  points(e, '.._.._etc_x', '- [ ] open\n');
  const r = gate(e, call('SendUserFile', { session_id: '../../etc/x' }));
  assert.equal(r.status, 2);
  assert.ok(r.stderr.includes(join(e.data, 'open-points')));
});

test('gate: GitHub writes of any name are gated, its reads are not', () => {
  const e = env();
  points(e, 's1', '- [ ] open\n');
  for (const tool of ['mcp__github__sub_issue_write', 'mcp__github__create_gist', 'mcp__github__fork_repository', 'mcp__x_github__push_files']) {
    assert.equal(gate(e, call(tool)).status, 2, tool);
  }
  for (const tool of ['mcp__github__get_me', 'mcp__github__list_issues', 'mcp__github__search_code', 'mcp__github__issue_read', 'mcp__github__pull_request_read']) {
    assert.equal(gate(e, call(tool)).status, 0, tool);
  }
});

test('gate: every form of an open point counts, however it is spaced or left empty', () => {
  const e = env();
  for (const text of ['-  [ ] two spaces\n', '- [ ]\n', '- [ ] \n', '* [ ] star\n', '\t- [ ] tab\r\n']) {
    points(e, 's1', text);
    assert.equal(gate(e, call('SendUserFile')).status, 2, JSON.stringify(text));
  }
});

test('gate: a list that exists but cannot be read blocks a hand-over', () => {
  const e = env();
  mkdirSync(join(e.data, 'open-points', 's1.md'), { recursive: true });
  const r = gate(e, call('SendUserFile'));
  assert.equal(r.status, 2);
  assert.match(r.stderr, /can't be read/);
  assert.equal(gate(e, call('Read')).status, 0);
});

test('gate: a binary list still counts its open points, without crashing', () => {
  const e = env();
  points(e, 's1', Buffer.concat([Buffer.from([0xff, 0xfe, 0x00, 0x81]), Buffer.from('\n- [ ] still open\n')]));
  const r = gate(e, call('SendUserFile'));
  assert.equal(r.status, 2);
  assert.doesNotMatch(r.stderr, /Traceback/);
});

test('gate: odd input never crashes; malformed project writes are still gated', () => {
  const e = env();
  points(e, 's1', '- [ ] open\n');
  const odd = gate(e, call(7));
  assert.equal(odd.status, 0);
  assert.doesNotMatch(odd.stderr, /Traceback/);
  assert.equal(gate(e, call('Projects', { tool_input: 'project_write x.md' })).status, 2);
  assert.equal(gate(e, call('Projects', { tool_input: ['project_delete'] })).status, 2);
  assert.equal(gate(e, call('Projects', { tool_input: 'project_read x.md' })).status, 0);
});

test("gate: a bad pattern in the profile is reported, not silently dropped", () => {
  const e = env();
  mkdirSync(join(e.project, '.dovestar'));
  writeFileSync(join(e.project, '.dovestar', 'profile.md'), Buffer.concat([Buffer.from('## Delivery tools\n- Foo(\n'), Buffer.from([0xff, 0x0a])]));
  const r = gate(e, call('Read'));
  assert.equal(r.status, 0);
  assert.match(r.stderr, /isn't a valid pattern/);
});

test('gate: a very long line is judged quickly', () => {
  const e = env();
  points(e, 's1', `- [ ]${' '.repeat(200000)}\n`);
  const started = Date.now();
  assert.equal(gate(e, call('SendUserFile')).status, 2);
  assert.ok(Date.now() - started < 3000, `${Date.now() - started} ms`);
});

test('gate: a byte-order mark and every list style still show their open points', () => {
  const e = env();
  for (const text of ['\ufeff- [ ] first line after a BOM\n', '+ [ ] plus\n', '1. [ ] numbered\n', '2) [ ] numbered\n', '> - [ ] quoted\n', '-[ ] tight\n']) {
    points(e, 's1', text);
    assert.equal(gate(e, call('SendUserFile')).status, 2, JSON.stringify(text));
  }
  points(e, 's1', '1. [x] done\n> - [x] done\n');
  assert.equal(gate(e, call('SendUserFile')).status, 0);
});

test('gate: project writes are gated whatever form the method takes', () => {
  const e = env();
  points(e, 's1', '- [ ] open\n');
  for (const method of [' Project_Write ', ['project_write'], { m: 'project_delete' }]) {
    assert.equal(gate(e, call('Projects', { tool_input: { method } })).status, 2, JSON.stringify(method));
  }
  assert.equal(gate(e, call('Projects', { tool_input: { method: ['project_read'] } })).status, 0);
});

test('gate: a very long chat id has its own list and blocks nothing by itself', () => {
  const e = env();
  const long = 'x'.repeat(300);
  assert.equal(gate(e, call('SendUserFile', { session_id: long })).status, 0);
  assert.equal(gate(e, call('SendUserFile', { session_id: `${long}y` })).status, 0);
});
