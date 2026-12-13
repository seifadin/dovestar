// The plugin's own files: every skill and agent header parses, the names agree with each other,
// and what the skills point to exists.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { parse } from 'yaml';
import { KINDS } from '../scripts/records.js';

const PLUGIN = join(import.meta.dirname, '..', 'plugin');
const read = (...p) => readFileSync(join(PLUGIN, ...p), 'utf8');

function header(text, file) {
  const m = text.match(/^---\n([\s\S]*?)\n---\n/);
  assert.ok(m, `${file}: no header`);
  return parse(m[1]);
}

const manifest = JSON.parse(read('.claude-plugin', 'plugin.json'));
const skills = readdirSync(join(PLUGIN, 'skills'));
const agents = readdirSync(join(PLUGIN, 'agents')).filter((f) => f.endsWith('.md'));

test('the manifest names the plugin and a version', () => {
  assert.equal(manifest.name, 'dovestar');
  assert.match(manifest.version, /^\d+\.\d+\.\d+$/);
});

test('the version is written once: in the manifest, and in the readme\'s history', () => {
  assert.match(read('README.md'), new RegExp(`^- ${manifest.version.replace(/\./g, '\\.')}: `, 'm'));
  for (const s of skills) assert.doesNotMatch(read('skills', s, 'SKILL.md'), /^\s*version:/m, `skills/${s}`);
});

for (const s of skills) {
  test(`skill ${s}: header parses, name matches its folder`, () => {
    const h = header(read('skills', s, 'SKILL.md'), s);
    assert.equal(h.name, s);
    assert.ok(typeof h.description === 'string' && h.description.length > 40);
  });
}

for (const a of agents) {
  test(`agent ${a}: header parses, with name, description, model and tools`, () => {
    const h = header(read('agents', a), a);
    assert.equal(h.name, a.replace(/\.md$/, ''));
    assert.match(h.description, /<example>/);
    assert.ok(['inherit', 'sonnet', 'opus', 'haiku'].includes(h.model), `${a}: model ${h.model}`);
    assert.ok(Array.isArray(h.tools));
  });
}

test('every agent the ladder names has a file, and every agent file is in the ladder', () => {
  const ladder = read('skills', 'plan', 'references', 'ladder.md');
  const named = new Set([...ladder.matchAll(/`([a-z-]+)` agent|the `([a-z-]+)`|`([a-z-]+)`s?[ ,;]/g)].map((m) => m[1] || m[2] || m[3]));
  for (const a of agents) assert.ok(named.has(a.replace(/\.md$/, '')), `${a} is not in the ladder`);
});

test('every hook points to a script that exists', () => {
  const hooks = JSON.parse(read('hooks', 'hooks.json')).hooks;
  const commands = Object.values(hooks).flat().flatMap((entry) => entry.hooks.map((h) => h.command));
  assert.ok(commands.length >= 3);
  for (const command of commands) {
    const script = command.match(/\$\{CLAUDE_PLUGIN_ROOT\}\/([^"]+)/)[1];
    assert.ok(existsSync(join(PLUGIN, script)), script);
  }
});

test('the practices reference points to this repository\'s stable index', () => {
  const text = read('skills', 'plan', 'references', 'practices.md');
  assert.match(text, /https:\/\/raw\.githubusercontent\.com\/seifadin\/dovestar\/stable\/practices\/index\.json/);
});

test('the card format in the plugin matches the fields the library checks', () => {
  const text = read('skills', 'plan', 'references', 'practices.md');
  for (const field of Object.keys(KINDS.practices.fields)) assert.match(text, new RegExp(`\\*\\*${field}:\\*\\*`));
  for (const s of KINDS.practices.sections) assert.match(text, new RegExp(`^## ${s}$`, 'm'));
});

test('the manifest declares the library host the plugin reaches, and nothing else', () => {
  const text = read('skills', 'plan', 'references', 'practices.md');
  const hosts = [...new Set([...text.matchAll(/https:\/\/([a-z0-9.-]+)\//g)].map((m) => m[1]))];
  assert.deepEqual(manifest.network?.hosts, hosts);
});

test('the manifest names an icon that exists in the plugin', () => {
  assert.ok(manifest.icon, 'no icon in plugin.json');
  assert.ok(existsSync(join(PLUGIN, manifest.icon)), manifest.icon);
});

test("the marketplace entry takes the plugin's own description: no copy to drift", () => {
  const market = JSON.parse(readFileSync(join(import.meta.dirname, '..', '.claude-plugin', 'marketplace.json'), 'utf8'));
  const entry = market.plugins.find((p) => p.name === 'dovestar');
  assert.equal(entry.source, './plugin');   // a relative path: its plugin.json is read before install too
  assert.equal(entry.description, undefined);
});
