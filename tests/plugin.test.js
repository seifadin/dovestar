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
  test(`agent ${a}: header parses, with name, description and tools, and names no model (ladder, Model levels)`, () => {
    const h = header(read('agents', a), a);
    assert.equal(h.name, a.replace(/\.md$/, ''));
    assert.match(h.description, /<example>/);
    assert.equal(h.model, undefined, `${a}: model ${h.model}`);
    assert.ok(Array.isArray(h.tools));
  });
}

test('every agent the ladder names has a file, and every agent file is in the ladder', () => {
  const ladder = read('skills', 'plan', 'references', 'ladder.md');
  const named = new Set([...ladder.matchAll(/`([a-z-]+)` agent|the `([a-z-]+)`|`([a-z-]+)`s?[ ,;]/g)].map((m) => m[1] || m[2] || m[3]));
  for (const a of agents) assert.ok(named.has(a.replace(/\.md$/, '')), `${a} is not in the ladder`);
});

test('every hook points to a script that exists, and there is one hook for each stage', () => {
  const hooks = JSON.parse(read('hooks', 'hooks.json')).hooks;
  const entries = Object.entries(hooks).flatMap(([event, list]) => list.flatMap((entry) => entry.hooks.map((h) => ({ event, matcher: entry.matcher ?? null, ...h }))));
  const stages = JSON.parse(read('scripts', 'stages.json')).stages;
  assert.equal(entries.length, stages.length);
  for (const stage of stages) {
    const hook = entries.find((h) => h.command.endsWith(`guard.sh" ${stage.name}`));
    assert.ok(hook, `no hook for stage ${stage.name}`);
    assert.equal(hook.event, stage.event, stage.name);
    assert.equal(hook.matcher, stage.matcher, stage.name);
    assert.equal(hook.timeout, 10, stage.name);
    assert.equal(hook.onFailure, stage.failClosed ? 'block' : undefined, stage.name);
  }
  for (const { command } of entries) {
    const script = command.match(/\$\{CLAUDE_PLUGIN_ROOT\}\/([^"]+)/)[1];
    assert.ok(existsSync(join(PLUGIN, script)), script);
  }
  for (const gone of ['release-guard.sh', 'delivery-gate.sh', 'prompt-reminder.sh']) assert.equal(existsSync(join(PLUGIN, 'scripts', gone)), false, gone);
});

test('the ladder\'s defaults come from the data file: every setting row is there', () => {
  const data = JSON.parse(read('scripts', 'defaults.json'));
  assert.ok(data.settings.length >= 10);
  for (const row of data.settings) assert.ok(row.key && row.label && row.default && row.profileSection, row.key);
  assert.deepEqual(data.allowance.map((r) => r.size), ['XS', 'S', 'M', 'L']);
});

test('the practices reference points to this repository\'s index on main', () => {
  const text = read('skills', 'plan', 'references', 'practices.md');
  assert.match(text, /https:\/\/raw\.githubusercontent\.com\/seifadin\/dovestar\/main\/practices\/index\.json/);
});

test('the card format in the plugin matches the fields the library checks', () => {
  const text = read('skills', 'plan', 'references', 'practices.md');
  for (const field of Object.keys(KINDS.practices.fields)) assert.match(text, new RegExp(`\\*\\*${field}:\\*\\*`));
  for (const s of KINDS.practices.sections) assert.match(text, new RegExp(`^## ${s}$`, 'm'));
});

test('the manifest declares the hosts the plugin reaches, and nothing else: the library, the vendors\' pages, its server, the sources it may read and the vulnerability lists', () => {
  const text = read('skills', 'plan', 'references', 'practices.md');
  const vendors = Object.values(JSON.parse(read('scripts', 'vendors.json'))).flatMap((v) => [...v.docs, v.deprecations, v.pricing]).join(' ');
  const servers = Object.values(JSON.parse(read('.mcp.json')).mcpServers).map((s) => s.url).join(' ');
  const sources = JSON.parse(read('scripts', 'sources', 'catalogue.json')).sources.filter((s) => s.readable).map((s) => s.link).join(' ');
  const lists = ['osv.py', 'npm.py'].map((f) => read('scripts', 'vulnerabilities', f).match(/^[A-Z]+ = "https:.+$/gm).join(' ')).join(' ') + ' https://api.github.com/';   // through the user's own gh (github.py)
  const hosts = [...new Set([...`${text} ${vendors} ${servers} ${sources} ${lists}`.matchAll(/https:\/\/([a-z0-9.-]+)\//g)].map((m) => m[1]))];
  assert.deepEqual(manifest.network?.hosts, hosts);
});

test('the plugin brings its server: one remote address, the Worker\'s own, with no key and nothing started here', () => {
  const { mcpServers } = JSON.parse(read('.mcp.json'));
  const worker = readFileSync(join(import.meta.dirname, '..', 'server', 'wrangler.jsonc'), 'utf8').match(/"name": "([^"]+)"/)[1];
  const path = readFileSync(join(import.meta.dirname, '..', 'server', 'protocol.py'), 'utf8').match(/^PATH = "([^"]+)"/m)[1];
  assert.deepEqual(mcpServers, { dovestar: { type: 'http', url: `https://${worker}.dovestar.workers.dev${path}` } });
  assert.ok(!read('skills', 'plan', 'references', 'ladder.md').includes('workers.dev'), 'the address is written once');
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

// Each rule is whole in one place (card 0009, decision 0015): a Core card's text and the ladder
// may be pointed to from the plugin's other files, never copied into them, and those files never
// repeat each other. Text is compared as lowercase words, with formatting, list markers and
// punctuation removed (after Unicode normalising and dropping invisible format characters), and any
// run of RUN words shared is a copy. What this can't see: look-alike letters from other scripts, a rule
// reworded so that no RUN words in a row survive, and rules shorter than RUN words; the review
// catches those (card 0009, How to check).
const RUN = 8;
const POINTER = '**Always:** first read the ladder\'s "Every agent" section (the ladder\'s path is in your brief) and follow it.';
// A short pointer in brackets, "(ladder, X)", "(the ladder's X)" or "(card NNNN)", is removed before
// comparing; anything longer in brackets is compared like the rest.
const POINTER_IN_BRACKETS = /\((?:card \d{4}|ladder, [^()]{1,40}|the ladder's [^()]{1,40})\)/g;
const words = (text) => text.replace(/^---\n[\s\S]*?\n---\n/, '').split(POINTER).join(' ')
  .replace(POINTER_IN_BRACKETS, ' ')
  .normalize('NFKC').replace(/\p{Cf}/gu, '').replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/^\s*(?:[-*]|\d+\.)\s+/gm, ' ').replace(/[*`_]/g, '')
  .toLowerCase().replace(/[^a-z0-9'\s]/g, ' ').split(/\s+/).filter(Boolean);
function runs(text) {
  const w = words(text);
  const out = new Set();
  for (let i = 0; i + RUN <= w.length; i++) out.add(w.slice(i, i + RUN).join(' '));
  return out;
}
const shared = (a, b) => { const rb = runs(b); return [...runs(a)].filter((r) => rb.has(r)); };
const section = (text, heading) => (text.split(new RegExp(`^## ${heading}\\s*$`, 'm'))[1] ?? '').split(/^## /m)[0];

const LADDER = join(PLUGIN, 'skills', 'plan', 'references', 'ladder.md');
// The ladder's generated tables (from plugin/scripts/defaults.json) are data, not rules: the copy tests skip them.
const GENERATED = /<!-- BEGIN generated: [^\n]*-->[\s\S]*?<!-- END generated: [a-z]+ -->\n?/g;
const textOf = (file) => readFileSync(file, 'utf8').replace(GENERATED, '');
const BUNDLED = join(PLUGIN, 'skills', 'plan', 'references', 'practices');
function pluginFiles(dir = PLUGIN) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = join(dir, e.name);
    if (e.isDirectory()) return p === BUNDLED ? [] : pluginFiles(p);
    return e.name.endsWith('.md') && p !== LADDER ? [p] : [];
  });
}
const name = (p) => p.split('/plugin/')[1];

test('no rule is copied: Core cards into the ladder or the plugin, the ladder into the plugin', () => {
  const lower = pluginFiles();
  assert.ok(lower.length >= 15);
  const practices = join(import.meta.dirname, '..', 'practices');
  const cards = readdirSync(practices).filter((f) => /^\d{4}-.+\.md$/.test(f))
    .map((f) => readFileSync(join(practices, f), 'utf8')).filter((t) => /^- \*\*Status:\*\* Accepted$/m.test(t));
  assert.ok(cards.length >= 10);
  // an agent's or skill's description (its header) is compared too
  const header = (f) => (readFileSync(f, 'utf8').match(/^---\n([\s\S]*?)\n---\n/)?.[1] ?? '');
  const found = [];
  for (const card of cards) {
    const text = ['Practice', 'Why', 'How to check'].map((s) => section(card, s)).join('\n');
    for (const file of [LADDER, ...lower]) {
      for (const r of shared(text, `${textOf(file)}\n${header(file)}`)) found.push(`${card.split('\n')[0]} → ${name(file)}: ${r}`);
    }
  }
  const ladder = textOf(LADDER);
  for (const file of lower) {
    for (const r of shared(ladder, `${textOf(file)}\n${header(file)}`)) found.push(`ladder → ${name(file)}: ${r}`);
  }
  assert.deepEqual(found, []);
});

// the header's own prose: its keys, its <example> blocks and a skill's opening words follow a fixed form
const head = (text) => (text.match(/^---\n([\s\S]*?)\n---\n/)?.[1] ?? '').replace(/<example>[\s\S]*?<\/example>/g, '')
  .replace(/^(?:name|description|model|color|tools):/gm, '').replace(/This skill should be used (?:when the user asks to|when|after)/g, '');
  // an agent's or skill's description (its header) counts as its text here too
const withHead = (text) => `${text}\n${head(text)}`;

test('no rule is repeated across the plugin\'s files, and every agent carries the one pointer line', () => {
  const files = pluginFiles().map((f) => [name(f), withHead(readFileSync(f, 'utf8'))]);
  const found = [];
  files.forEach(([a, ta], i) => files.slice(i + 1).forEach(([b, tb]) => {
    for (const r of shared(ta, tb)) found.push(`${a} and ${b}: ${r}`);
  }));
  assert.deepEqual(found, []);
  for (const [f, text] of files.filter(([f]) => f.startsWith('agents/'))) assert.equal(text.includes(POINTER), f !== 'agents/yes-reader.md', f);   // the reader is told nothing of the work or its rules (decision 0047)
});

test('the copy checks catch planted copies and let pointers through', () => {
  const card = 'Every check is judged on its whole output, never on its last line or its exit status alone. The warnings a project accepts are listed in its profile or docs, each with its reason.';
  // the ladder's bullet before decision 0015, a near-copy of card 0012
  const before = '- **Whole output.** Every check is judged on its whole output: never shortened, every warning reported. A check is clean only when nothing in it is unexplained; the warnings a project accepts are listed in its profile, each with its reason.';
  assert.ok(shared(card, before).length > 0);
  assert.ok(shared(card, 'Note: every check is judged *by* its whole output, never on its last line or its exit status alone.').length > 0);
  assert.ok(shared('- **Rule.** Flag every uncertainty and never guess; report back instead of improvising outside the task.',
    'Always flag every uncertainty, and never guess: report back instead of improvising outside the task.').length > 0);
  assert.deepEqual(shared(card, 'Judge and report each check as card 0012 says.'), []);
  assert.deepEqual(shared(`${POINTER}\n`, `Intro.\n\n${POINTER}\n`), []);
  // a pointer in brackets hides nothing around it
  assert.ok(shared(card, 'Every check is judged on its whole output (ladder, Whole output), never on its last line or its exit status alone.').length > 0);
  assert.deepEqual(shared('Keep it on the open-points list (ladder, Ready and Done) to the end.', 'Put them on the open-points list (ladder, Ready and Done) at once.'), []);
  // a rule repeated in two headers' descriptions is caught too
  const desc = '---\nname: a\ndescription: Runs each check and judges every warning with its line before anything ships.\n---\nBody.\n';
  assert.ok(shared(withHead(desc), withHead(desc.replace('name: a', 'name: b'))).length > 0);
  // curly quotes, invisible characters and full-width letters hide nothing: each plant shares exactly
  // RUN words, so it is caught only if the odd character is normalised
  const eight = "every project's check is judged on its whole";
  assert.equal(eight.split(' ').length, RUN);
  for (const odd of ['every project’s check is judged on its whole', 'every project\'s check is ju\u200Bdged on its whole', 'every project\'s check is ｊｕｄｇｅｄ on its whole']) {
    assert.equal(shared(eight, odd).length, 1, odd);
  }
  // a whole rule inside a bracket is not a pointer
  assert.ok(shared(card, '(card 0012: every check is judged on its whole output, never on its last line or its exit status alone)').length > 0);
  assert.ok(shared(card, '(ladder, Whole output: every check is judged on its whole output, never on its last line or its exit status alone)').length > 0);
});

// Every pointer resolves: "card NNNN" to a card the plugin carries, "(ladder, X)" and "the ladder's X"
// to a heading or a bold bullet in the ladder.
function pointers(raw) {
  const text = raw.normalize('NFKC').replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/[*`]/g, '');
  const cards = [...text.matchAll(/\b(?:cards?|practices?) #?(\d{4}(?:(?:,? and |,? or |, ?| ?[-–&\/] ?| to )\d{4})*)/gi)].flatMap((m) => m[1].match(/\d{4}/g));
  const ladder = [...text.matchAll(/\(ladder, ([^)]+)\)|the ladder's "?([\w' ]+?)"? (?:section|says|calls|call|gives|give)\b/gi)]
    .map((m) => (m[1] ?? m[2]).trim().replace(/[.:]$/, ''));
  const rules = [...text.matchAll(/\brules? (\d+(?:(?:,? and |,? or |, ?| ?[-–] ?| to )\d+)*)/gi)].flatMap((m) => m[1].match(/\d+/g).map(Number));
  return { cards, ladder, rules };
}
const ladderTargets = (text) => new Set([
  ...[...text.matchAll(/^#{2,3} (.+)$/gm)].map((m) => m[1].trim()),
  ...[...text.matchAll(/^- \*\*([^*]+)\*\*/gm)].map((m) => m[1].replace(/[.:]$/, '').trim()),
]);
function broken(files, bundledCards, ladderText) {
  const targets = ladderTargets(ladderText);
  const out = [];
  for (const [f, text] of files) {
    const { cards, ladder, rules } = pointers(text);
    const count = (section(ladderText, 'The four rules').match(/^\d+\. /gm) ?? []).length;
    for (const n of rules) if (n < 1 || n > count) out.push(`${f}: rule ${n}`);
    for (const c of cards) if (!bundledCards.some((b) => b.startsWith(`${c}-`))) out.push(`${f}: card ${c}`);
    for (const l of ladder) if (!targets.has(l)) out.push(`${f}: ladder ${l}`);
  }
  return out;
}

test('every card and ladder pointer in the plugin resolves', () => {
  const files = [LADDER, ...pluginFiles(), ...readdirSync(join(PLUGIN, 'scripts')).filter((f) => /\.(py|sh)$/.test(f)).map((f) => join(PLUGIN, 'scripts', f))]
    .map((f) => [name(f), readFileSync(f, 'utf8')]);
  assert.deepEqual(broken(files, readdirSync(BUNDLED), textOf(LADDER)), []);
});

test('the pointer check catches a card the plugin lacks and a ladder section that is gone', () => {
  const ladder = '## Every agent\n\n- **Stall rule:** text.\n\n## The four rules\n\n1. **One.**\n2. **Two.**\n';
  assert.deepEqual(broken([['a.md', 'As card 0001 says (ladder, Stall rule); the ladder\'s "Every agent" section.']], ['0001-a.md'], ladder), []);
  assert.equal(broken([['a.md', 'As card 0002 says.']], ['0001-a.md'], ladder).length, 1);
  assert.deepEqual(broken([['a.md', 'As rule 2 says.']], ['0001-a.md'], ladder), []);
  assert.equal(broken([['a.md', "the ladder's rule 9: cost"]], ['0001-a.md'], ladder).length, 1);
  assert.equal(broken([['a.md', 'Cards 0001, 0098 and 0099; practice 0097.']], ['0001-a.md'], ladder).length, 3);
  for (const s of ['cards 0001, 0002, and 0099', 'cards 0001–0099', 'CARD #0099', 'cards 0001 & 0099']) {
    assert.deepEqual(broken([['a.md', s]], ['0001-a.md', '0002-b.md'], ladder), ['a.md: card 0099'], s);
  }
  assert.equal(broken([['a.md', 'rule 0']], ['0001-a.md'], ladder).length, 1);
  assert.equal(broken([['a.md', 'the ladder’s “Gone” section']], ['0001-a.md'], ladder).length, 1);
  for (const s of ['**card** 0099', 'card ００９９', "the ladder's *Gone* section", "the ladder's `Gone` section", 'Rule 9', 'rules 2 and 9']) {
    assert.ok(broken([['a.md', s]], ['0001-a.md'], ladder).length > 0, s);
  }
  assert.equal(broken([['a.md', '(ladder, Every agent and more)']], ['0001-a.md'], ladder).length, 1);
  assert.equal(broken([['a.md', '(ladder, Gone rule)']], ['0001-a.md'], ladder).length, 1);
  assert.equal(broken([['a.md', '(ladder, Stall rule of thumb)']], ['0001-a.md'], ladder).length, 1);
  assert.equal(broken([['a.md', "as the ladder's gone section says"]], ['0001-a.md'], ladder).length, 1);
});
