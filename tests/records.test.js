// The decision records and the practice cards: every one readable, and the generated indexes
// (scripts/records.js) current (practice 0010).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, rmSync, readdirSync, mkdtempSync, mkdirSync, symlinkSync, linkSync, cpSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import { problems, outputs, records, KINDS, fieldKey, BUNDLE, bundled, strays, linkProblems, guardsJson, ladderText, loadStages, loadDefaults, GenerateError } from '../scripts/records.js';

// The stages and defaults of the contract, planted for the cases below (the real files belong to the plugin's engine).
const STAGE_LIST = [
  { name: 'session-start', event: 'SessionStart', matcher: 'startup|resume|clear|compact|fork', failClosed: false },
  { name: 'prompt', event: 'UserPromptSubmit', matcher: null, failClosed: false },
  { name: 'write', event: 'PreToolUse', matcher: 'Edit|Write|NotebookEdit', failClosed: false },
  { name: 'shell', event: 'PreToolUse', matcher: 'Bash', failClosed: true },
  { name: 'delivery', event: 'PreToolUse', matcher: '*', failClosed: false },
];
// the real cards name every stage of the contract
const FULL_STAGES = [...STAGE_LIST,
  { name: 'agent-start', event: 'PreToolUse', matcher: 'Agent|Task', failClosed: false },
  { name: 'after-check', event: 'PostToolUse', matcher: 'Bash|Agent|Task', failClosed: false },
  { name: 'agent-stop', event: 'SubagentStop', matcher: null, failClosed: false },
  { name: 'compaction', event: 'PreCompact', matcher: 'manual|auto', failClosed: false },
  { name: 'tool-batch', event: 'PostToolBatch', matcher: null, failClosed: false }, { name: 'config-change', event: 'ConfigChange', matcher: 'user_settings', failClosed: false },
  { name: 'turn-failed', event: 'StopFailure', matcher: 'rate_limit', failClosed: false }];
const DEFAULT_DATA = {
  version: 1,
  settings: [
    { key: 'agentsAtOnce', label: 'Agents running at once', default: '3', value: 3, profileSection: 'Caps' },
    { key: 'sprintLog', label: 'Sprint log', default: 'at the end | of the profile', value: null, profileSection: 'Sprint log' },
  ],
  allowance: [{ size: 'XS', agents: 0, checkRuns: 2, rounds: 0 }, { size: 'L', agents: 13, checkRuns: 16, rounds: 3 }],
  ladderFit: [{ size: 'XS', files: 1, lines: 10, surfaces: 1, risk: 'low', visible: false, unknowns: 0 }, { size: 'L', files: null, lines: null, surfaces: null, risk: 'high', visible: true, unknowns: null }],
};
const LADDER_TEXT = [
  '# Ladder', '', '## Defaults', '',
  '<!-- BEGIN generated: defaults (from plugin/scripts/defaults.json) -->', '<!-- END generated: defaults -->', '',
  '## Fit', '',
  '<!-- BEGIN generated: fit (from plugin/scripts/defaults.json) -->', '<!-- END generated: fit -->', '',
  '## Allowance', '',
  '<!-- BEGIN generated: allowance (from plugin/scripts/defaults.json) -->', '<!-- END generated: allowance -->', '',
  'Hand-written text stays.', '',
].join('\n');

for (const kind of ['adr', 'practices']) {
  test(`every ${kind} record is readable`, () => {
    assert.deepEqual(problems(kind), []);
  });
}

test('the generated indexes are current', () => {
  for (const [path, content] of Object.entries(outputs())) {
    assert.equal(readFileSync(path, 'utf8'), content, `${path} is out of date: run npm run indexes`);
  }
});

test('the plugin can read index.json as it expects', () => {
  const index = JSON.parse(Object.entries(outputs()).find(([p]) => p.endsWith('index.json'))[1]);
  assert.ok(index.length > 0);
  for (const card of index) {
    const fields = Object.keys(KINDS.practices.fields).map(fieldKey);
    assert.deepEqual(Object.keys(card), ['number', 'title', 'file', ...fields, 'enforcedBy']);   // the fields come from the card checker alone
    assert.ok(Array.isArray(card.enforcedBy));
  }
  assert.equal(fieldKey('Applies where'), 'appliesWhere');
});

test('the plugin carries every Accepted card, and nothing else, in its practices folder', () => {
  const want = bundled(records('practices')).map((r) => r.file).sort();
  assert.ok(want.length >= 10);
  assert.deepEqual(readdirSync(BUNDLE).sort(), want);
  assert.deepEqual(strays(), []);
});

test('an entry in the bundle folder that no card produces is found', () => {
  const dir = mkdtempSync(join(tmpdir(), 'dovestar-bundle-'));
  try {
    const want = bundled(records('practices')).map((r) => r.file);
    for (const f of want) writeFileSync(join(dir, f), '');
    writeFileSync(join(dir, '9999-retired.md'), '# 9999. Retired\n');
    mkdirSync(join(dir, 'sub'));
    assert.deepEqual(strays(outputs(), dir).sort(), [join(dir, '9999-retired.md'), join(dir, 'sub')]);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('each bundled card is its source with the generated note', () => {
  for (const r of bundled(records('practices'))) {
    const copy = readFileSync(join(BUNDLE, r.file), 'utf8');
    assert.equal(copy.replace(/\n<!-- Generated by scripts\/records\.js from practices\/[^ ]+: never edit by hand\. -->\n/, ''), r.text, r.file);
  }
});

const card = (over = {}) => ({
  file: '0001-a.md', number: '0001', title: 'A', priority: 'Core', category: 'review', source: 'Code review',
  appliesTo: 'the author and a reviewer', appliesWhen: 'any change is about to be shared', appliesWhere: 'the review step',
  status: 'Accepted', enforcedByLines: ['check_a (write, block)'],
  text: '\n## Practice\n\n## Why\n\n## How to check\n', ...over,
});
// problems() with the stages of the contract, so the planted cases don't depend on the real stages file
const prob = (list) => problems('practices', list, STAGE_LIST);

test('the decision-record template in CONTRIBUTING.md matches the fields the index checks', () => {
  const text = readFileSync(new URL('../docs/CONTRIBUTING.md', import.meta.url), 'utf8');
  const template = text.slice(text.indexOf('## Decision records'), text.indexOf('## Practice cards'));
  for (const field of Object.keys(KINDS.adr.fields)) assert.match(template, new RegExp(`\\*\\*${field}:\\*\\*`));
  for (const s of KINDS.adr.sections) assert.match(template, new RegExp(`^## ${s}$`, 'm'));
});

test('a planted bad card is caught, field by field', () => {
  assert.deepEqual(prob([card()]), []);
  assert.match(prob([card({ priority: 'Urgent' })]).join(), /Priority/);
  assert.match(prob([card({ category: 'misc' })]).join(), /Category/);
  assert.match(prob([card({ source: 'x' })]).join(), /Source/);
  assert.match(prob([card({ appliesTo: 'x' })]).join(), /Applies to/);
  assert.match(prob([card({ appliesWhen: 'x' })]).join(), /Applies when/);
  assert.match(prob([card({ appliesWhere: 'x' })]).join(), /Applies where/);
  assert.match(prob([card({ status: 'Maybe' })]).join(), /Status/);
  assert.match(prob([card({ status: 'Accepted, mostly' })]).join(), /Status/);
  assert.match(prob([card({ source: ' Code review' })]).join(), /Source/);
  assert.match(prob([card({ appliesTo: ' the author' })]).join(), /Applies to/);
  assert.match(prob([card({ appliesWhere: ' the review' })]).join(), /Applies where/);
  assert.match(prob([card({ priority: 'Core extra' })]).join(), /Priority/);
  assert.match(prob([card({ priority: 'Very Core' })]).join(), /Priority/);
  assert.match(prob([card({ category: 'review x' })]).join(), /Category/);
  assert.match(prob([card({ category: 'x review' })]).join(), /Category/);
  assert.match(prob([card({ status: 'Not Accepted' })]).join(), /Status/);
  assert.match(prob([card({ file: '0002-a.md' })]).join(), /expected number 0001/);
  // every field is required, and each has a shortest allowed value
  for (const key of ['priority', 'category', 'source', 'appliesTo', 'appliesWhen', 'appliesWhere', 'status']) {
    assert.ok(prob([card({ [key]: undefined })]).length > 0, `${key} missing is caught`);
  }
  for (const [key, ok] of [['source', 'Abcde'], ['appliesTo', 'Abcde'], ['appliesWhere', 'Abcde'], ['appliesWhen', 'Abcdefghij']]) {
    assert.deepEqual(prob([card({ [key]: ok })]), [], `${key} at its shortest`);
    assert.ok(prob([card({ [key]: ok.slice(1) })]).length > 0, `${key} one shorter`);
  }
  assert.match(prob([card({ number: '0002' })]).join(), /expected number 0001/);
  assert.match(prob([card({ text: '\n## Practice\n' })]).join(), /## Why/);
  assert.match(prob([card({ text: '\n## Practice\n\n### Why\n\n## How to check\n' })]).join(), /## Why/);
  assert.match(prob([{ file: '0001-a.md', text: '', notFile: true }]).join(), /not a regular file/);
});

test('a planted bad decision record is caught', () => {
  const adr = { ...records('adr')[0] };
  assert.deepEqual(problems('adr', [adr]), []);
  assert.match(problems('adr', [{ ...adr, topic: 'nowhere' }]).join(), /Topic/);
  assert.match(problems('adr', [{ ...adr, date: '12-12-2026' }]).join(), /Date/);
  assert.match(problems('adr', [{ ...adr, status: 'Done' }]).join(), /Status/);
  assert.match(problems('adr', [{ ...adr, status: 'Accepted, extra' }]).join(), /Status/);
  assert.match(problems('adr', [{ ...adr, status: 'Not Accepted' }]).join(), /Status/);
  assert.deepEqual(problems('adr', [{ ...adr, status: 'Superseded by [0002](0002-new-way.md)' }]), []);
  assert.match(problems('adr', [{ ...adr, status: 'Superseded by someone' }]).join(), /Status/);
  assert.match(problems('adr', [{ ...adr, date: 'x2026-12-12' }]).join(), /Date/);
  assert.match(problems('adr', [{ ...adr, date: '2026-12-12x' }]).join(), /Date/);
  assert.match(problems('adr', [{ ...adr, topic: 'plugin x' }]).join(), /Topic/);
  assert.match(problems('adr', [{ ...adr, topic: 'x plugin' }]).join(), /Topic/);
  assert.ok(problems('adr', [{ ...adr, topic: undefined }]).length > 0);
});

test('the bundle is never written through a link: the folder, a card in it, or a folder above it', { timeout: 30000 }, () => {
  assert.deepEqual(linkProblems(), []);
  const root = mkdtempSync(join(tmpdir(), 'dovestar-links-'));
  const away = mkdtempSync(join(tmpdir(), 'dovestar-away-'));
  try {
    const bundle = join(root, 'plugin', 'practices');
    mkdirSync(bundle, { recursive: true });
    assert.deepEqual(linkProblems(bundle, root), []);
    writeFileSync(join(away, 'precious'), 'keep\n');
    symlinkSync(join(away, 'precious'), join(bundle, '0001-a.md'));
    assert.equal(linkProblems(bundle, root).length, 1);
    rmSync(bundle, { recursive: true });
    symlinkSync(away, bundle);
    assert.match(linkProblems(bundle, root).join(), /a link, not a folder|outside the repository/);
    rmSync(bundle);
    rmSync(join(root, 'plugin'), { recursive: true });
    symlinkSync(away, join(root, 'plugin'));
    assert.match(linkProblems(join(root, 'plugin', 'practices'), root).join(), /outside the repository/);
    // the index files too: a link, or a folder that is a link to outside
    mkdirSync(join(root, 'docs'));
    symlinkSync(join(away, 'precious'), join(root, 'docs', 'README.md'));
    assert.match(linkProblems(join(root, 'b'), root, [join(root, 'docs', 'README.md')]).join(), /a link/);
    symlinkSync(away, join(root, 'practices'));
    assert.match(linkProblems(join(root, 'b'), root, [join(root, 'practices', 'index.json')]).join(), /outside the repository/);
    assert.deepEqual(linkProblems(join(root, 'b'), root, [join(root, 'docs', 'other.md')]), []);
    // a hard link, and a folder beside the repository whose name starts with the repository's
    writeFileSync(join(away, 'hard'), 'keep\n');
    linkSync(join(away, 'hard'), join(root, 'docs', 'index.json'));
    assert.match(linkProblems(join(root, 'b'), root, [join(root, 'docs', 'index.json')]).join(), /a link/);
    mkdirSync(join(root, 'b'));
    writeFileSync(join(away, 'hard-card'), 'keep\n');
    linkSync(join(away, 'hard-card'), join(root, 'b', '0001-a.md'));
    assert.match(linkProblems(join(root, 'b'), root).join(), /0001-a\.md: a link or not a regular file/);
    // a named pipe where an index belongs would hang the read
    const pipe = join(root, 'docs', 'pipe.json');
    assert.equal(spawnSync('mkfifo', [pipe]).status, 0);
    assert.match(linkProblems(join(root, 'c'), root, [pipe]).join(), /pipe\.json: a link or not a regular file/);
    // a socket among the bundle entries, and a character device among the files
    mkdirSync(join(root, 'd'));
    const server = spawnSync('python3', ['-c', 'import socket,sys; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1])', join(root, 'd', '0001-a.md')]);
    assert.equal(server.status, 0, String(server.stderr));
    assert.match(linkProblems(join(root, 'd'), root).join(), /0001-a\.md: a link or not a regular file/);
    // a device can't be made inside the repository without root; /dev/null is refused (it lies outside)
    assert.ok(linkProblems(join(root, 'e'), root, ['/dev/null']).length > 0);
    // a record that is a named pipe is never read
    mkdirSync(join(root, 'cards'));
    assert.equal(spawnSync('mkfifo', [join(root, 'cards', '0001-pipe.md')]).status, 0);
    assert.deepEqual(records('practices', join(root, 'cards')).map((r) => r.notFile), [true]);
    const sibling = `${root}-x`;
    mkdirSync(sibling);
    symlinkSync(sibling, join(root, 'near'));
    try {
      assert.match(linkProblems(join(root, 'near', 'b'), root).join(), /outside the repository/);
    } finally {
      rmSync(sibling, { recursive: true, force: true });
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
    rmSync(away, { recursive: true, force: true });
  }
});

// A copy of the generator and its inputs, with the stages, defaults and a marked ladder planted.
function mkRoot() {
  const root = mkdtempSync(join(tmpdir(), 'dovestar-cli-'));
  const repo = join(import.meta.dirname, '..');
  for (const p of ['scripts/records.js', '.commitlintrc.json', 'practices', 'docs/adr', 'plugin/skills/plan/references/practices']) {
    cpSync(join(repo, p), join(root, p), { recursive: true });
  }
  mkdirSync(join(root, 'plugin', 'scripts'), { recursive: true });
  cpSync(join(repo, 'plugin', 'scripts', 'conditions.py'), join(root, 'plugin', 'scripts', 'conditions.py'));
  writeFileSync(join(root, 'plugin', 'scripts', 'stages.json'), JSON.stringify({ stages: FULL_STAGES }));
  writeFileSync(join(root, 'plugin', 'scripts', 'defaults.json'), JSON.stringify(DEFAULT_DATA));
  writeFileSync(join(root, 'plugin', 'skills', 'plan', 'references', 'ladder.md'), LADDER_TEXT);
  return root;
}
const records_js = (root, ...args) => spawnSync('node', [join(root, 'scripts', 'records.js'), ...args], { encoding: 'utf8', timeout: 20000 });

test('records.js itself refuses an index file that links outside, and leaves the target alone', { timeout: 30000 }, () => {
  const away = mkdtempSync(join(tmpdir(), 'dovestar-away-'));
  const root = mkRoot();
  try {
    writeFileSync(join(away, 'precious'), 'keep\n');
    rmSync(join(root, 'practices', 'README.md'));
    symlinkSync(join(away, 'precious'), join(root, 'practices', 'README.md'));
    const r = records_js(root);
    assert.equal(r.status, 1, r.stdout + r.stderr);
    assert.match(r.stderr, /a link/);
    assert.equal(readFileSync(join(away, 'precious'), 'utf8'), 'keep\n');
  } finally {
    rmSync(root, { recursive: true, force: true });
    rmSync(away, { recursive: true, force: true });
  }
});

test('only Accepted cards are bundled, whatever their priority: a Proposed or Retired one is not', () => {
  const list = records('practices');
  const core = list.find((r) => r.priority === 'Core' && r.status === 'Accepted');
  for (const status of ['Proposed', 'Retired']) assert.deepEqual(bundled([{ ...core, status }]), []);
  for (const priority of ['Recommended', 'Situational']) assert.equal(bundled([{ ...core, priority }]).length, 1);
  assert.equal(bundled([core]).length, 1);
});

test('records.js refuses a .commitlintrc.json that is not a regular file', { timeout: 30000 }, () => {
  const root = mkdtempSync(join(tmpdir(), 'dovestar-cfg-'));
  try {
    const repo = join(import.meta.dirname, '..');
    cpSync(join(repo, 'scripts', 'records.js'), join(root, 'scripts', 'records.js'));
    assert.equal(spawnSync('mkfifo', [join(root, '.commitlintrc.json')]).status, 0);
    const r = spawnSync('node', [join(root, 'scripts', 'records.js'), '--check'], { encoding: 'utf8', timeout: 20000 });
    assert.notEqual(r.status, 0, 'refused, not hung');
    assert.match(r.stderr, /not a regular file/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

// ---- Cards carry their enforcement: the `Enforced by` lines, guards.json and the ladder's generated tables ----

const cards = (...specs) => specs.map(([lines, over], i) => card({
  file: `${String(i + 1).padStart(4, '0')}-a.md`, number: String(i + 1).padStart(4, '0'), enforcedByLines: lines, ...over,
}));

test('every Accepted card carries Enforced-by lines; a Proposed card may have none', () => {
  assert.deepEqual(prob(cards([['check_a (write, block)']])), []);
  assert.match(prob(cards([[]])).join(), /Enforced by missing/);
  assert.deepEqual(prob(cards([[], { status: 'Proposed' }])), []);
  assert.deepEqual(prob(cards([[], { status: 'Retired' }])), []);
  assert.deepEqual(prob(cards([['none (judgment)']])), []);
  // the real cards: every Accepted one has a line
  for (const r of records('practices').filter((c) => c.status === 'Accepted')) assert.ok(r.enforcedByLines.length > 0, r.file);
});

test('"none (judgment)" excludes every other line, and stands once', () => {
  assert.deepEqual(prob(cards([['none (judgment)']])), []);
  assert.match(prob(cards([['none (judgment)', 'check_a (write, block)']])).join(), /can't be combined/);
  assert.match(prob(cards([['check_a (write, block)', 'none (judgment)']])).join(), /can't be combined/);
  assert.match(prob(cards([['none (judgment)', 'none (judgment)']])).join(), /can't be combined/);
  assert.deepEqual(prob(cards([['check_a (write, block)', 'check_b (shell, warn)']])), []);
});

test('each check belongs to one card, once', () => {
  assert.deepEqual(prob(cards([['check_a (write, block)']], [['check_b (write, block)']])), []);
  assert.match(prob(cards([['check_a (write, block)']], [['check_a (shell, block)']])).join(), /check_a is already on 0001-a\.md/);
  assert.match(prob(cards([['check_a (write, block)', 'check_a (shell, warn)']])).join(), /check_a is already on/);
  // a Retired or Proposed card has no guards, so its names are free
  assert.deepEqual(prob(cards([['check_a (write, block)']], [['check_a (write, block)'], { status: 'Retired' }])), []);
  assert.deepEqual(prob(cards([['check_a (write, block)']], [['check_a (write, block)'], { status: 'Proposed' }])), []);
  // the real cards
  const names = records('practices').filter((c) => c.status === 'Accepted').flatMap((c) => c.enforcedBy.map((g) => g.check));
  assert.equal(new Set(names).size, names.length);
});

test('a line must be well formed: name, one space, stage and mode in brackets', () => {
  for (const ok of ['check_a (write, block)', 'a1_b2 (shell, warn)', 'x (session-start, warn)']) assert.deepEqual(prob(cards([[ok]])), [], ok);
  for (const bad of ['Check_a (write, block)', '1check (write, block)', 'check-a (write, block)', 'check_a  (write, block)', 'check_a(write, block)',
    'check_a (write,block)', 'check_a (write, maybe)', 'check_a (write)', 'check_a (Write, block)', 'check_a (write, block) extra', 'check_a', 'None (judgment)', 'none']) {
    assert.match(prob(cards([[bad]])).join(), /line not allowed/, bad);
  }
});

test('a guard names a stage the stages file knows', () => {
  assert.deepEqual(prob(cards([['check_a (delivery, block)']])), []);
  assert.match(prob(cards([['check_a (nowhere, block)']])).join(), /unknown stage "nowhere"/);
  assert.match(prob(cards([['check_a (compaction, block)']])).join(), /unknown stage "compaction"/);   // not among the planted stages
  assert.match(prob(cards([['check_a (nowhere, block)'], { status: 'Proposed' }])).join(), /unknown stage/);   // checked on every card
});

test("the cards' guards are parsed into index.json: an array, empty for none", () => {
  const [a, b] = records('practices').filter((c) => ['0003', '0004'].includes(c.number));
  assert.deepEqual(a.enforcedBy, []);
  assert.deepEqual(b.enforcedBy.map((g) => g.check), ['read_only_roles', 'record_review_done', 'review_after_last_edit']);
  assert.deepEqual(b.enforcedBy[0], { check: 'read_only_roles', stage: 'shell', mode: 'block' });
  const index = JSON.parse(readFileSync(join(import.meta.dirname, '..', 'practices', 'index.json'), 'utf8'));
  assert.deepEqual(index.find((c) => c.number === '0003').enforcedBy, []);
  assert.deepEqual(index.find((c) => c.number === '0004').enforcedBy, b.enforcedBy);
});

// a planted card with its lines already parsed, as records() would
const parsed = (lines, over = {}) => {
  const c = cards([lines, over])[0];
  return { ...c, enforcedBy: lines.filter((l) => l !== 'none (judgment)').map((l) => { const m = l.match(/^(\S+) \((\S+), (\S+)\)$/); return { check: m[1], stage: m[2], mode: m[3] }; }) };
};

test('guards.json: ordered by stage, card and check; only Accepted cards; event and matcher from the stages', () => {
  const list = [
    parsed(['check_z (delivery, block)', 'check_b (prompt, warn)']),
    parsed(['none (judgment)'], { file: '0002-a.md', number: '0002' }),
    parsed(['check_p (write, block)'], { file: '0003-a.md', number: '0003', status: 'Proposed' }),
    parsed(['check_c (write, block)', 'check_a (prompt, block)'], { file: '0004-a.md', number: '0004' }),
    parsed(['check_r (write, block)'], { file: '0005-a.md', number: '0005', status: 'Retired' }),
  ];
  const out = JSON.parse(guardsJson(list, STAGE_LIST));
  assert.equal(out.generatedBy, 'scripts/records.js');
  assert.deepEqual(out.guards.map((g) => g.check), ['check_b', 'check_a', 'check_c', 'check_z']);   // prompt (card 0001, then 0004), write, delivery
  assert.deepEqual(out.guards.map((g) => g.stage), ['prompt', 'prompt', 'write', 'delivery']);
  assert.deepEqual(out.guards[1], { check: 'check_a', card: '0004', file: '0004-a.md', priority: 'Core', stage: 'prompt', mode: 'block', event: 'UserPromptSubmit', matcher: null });
  assert.equal(out.guards[2].matcher, 'Edit|Write|NotebookEdit');
  assert.ok(!out.guards.some((g) => ['check_p', 'check_r'].includes(g.check)), 'Proposed and Retired cards have no guards');
});

test('guards.json is current: the committed file is what the cards write', () => {
  const [path, content] = Object.entries(outputs()).find(([p]) => p.endsWith('guards.json'));
  assert.equal(readFileSync(path, 'utf8'), content, 'plugin/scripts/guards.json is out of date: run npm run indexes');
  const { guards } = JSON.parse(content);
  assert.ok(guards.length >= 30);
  // every guard's event is its stage's, from the stages file
  const stages = loadStages();
  for (const g of guards) assert.equal(stages.find((s) => s.name === g.stage)?.event, g.event, g.check);
});

test('the ladder blocks are filled from the defaults, again and again the same', () => {
  const once = ladderText(LADDER_TEXT, DEFAULT_DATA, 'ladder.md');
  assert.match(once, /\| Setting \| Default \| Changed in the profile's \|/);
  assert.match(once, /\| Agents running at once \| 3 \| Caps \|/);
  assert.match(once, /\| Sprint log \| at the end \\\| of the profile \| Sprint log \|/);   // a pipe in a cell is escaped
  assert.match(once, /\| Size \| Agents \| Check runs \| Rounds \|\n\|---\|---\|---\|---\|\n\| XS \| 0 \| 2 \| 0 \|\n\| L \| 13 \| 16 \| 3 \|/);
  assert.match(once, /\| Size \| Files \| Lines \| Surfaces \| Highest risk \| Visible change \| Unknowns \|\n\|---\|---\|---\|---\|---\|---\|---\|\n\| XS \| up to 1 \| up to 10 \| up to 1 \| low \| no \| none \|\n\| L \| any \| any \| any \| high \| yes \| any \|/, 'the fit table: no limit is "any", a zero limit "none"');
  assert.match(once, /never edit by hand\./);
  assert.ok(once.includes('Hand-written text stays.'));
  assert.equal(ladderText(once, DEFAULT_DATA, 'ladder.md'), once, 'nothing changes the second time');
  // a hand edit between the markers is overwritten; a changed value reaches the table
  const edited = once.replace('| Agents running at once | 3 |', '| Agents running at once | 99 |');
  assert.equal(ladderText(edited, DEFAULT_DATA, 'ladder.md'), once);
  assert.match(ladderText(once, { ...DEFAULT_DATA, allowance: [{ size: 'M', agents: 4, checkRuns: 8, rounds: 2 }] }, 'ladder.md'), /\| M \| 4 \| 8 \| 2 \|/);
});

test('missing ladder markers are named in the error', () => {
  const bad = (text, re) => assert.throws(() => ladderText(text, DEFAULT_DATA, 'ladder.md'), (e) => e instanceof GenerateError && /ladder\.md/.test(e.message) && re.test(e.message));
  bad('# Ladder\n', /BEGIN generated: defaults/);
  bad(LADDER_TEXT.replace('<!-- END generated: defaults -->', ''), /END generated: defaults/);
  bad(LADDER_TEXT.replace(/<!-- BEGIN generated: allowance[^\n]*\n/, ''), /BEGIN generated: allowance/);
  bad(LADDER_TEXT.replace(/<!-- BEGIN generated: fit[^\n]*\n/, ''), /BEGIN generated: fit/);
  bad(`${LADDER_TEXT}<!-- BEGIN generated: defaults (from plugin/scripts/defaults.json) -->\n<!-- END generated: defaults -->\n`, /found 2 and 2/);
  bad(LADDER_TEXT.replace(/(<!-- BEGIN generated: defaults[^\n]*)\n(<!-- END generated: defaults -->)/, '$2\n$1'), /comes before/);
});

test('a missing or broken defaults.json or stages.json is a clear error', () => {
  const dir = mkdtempSync(join(tmpdir(), 'dovestar-data-'));
  try {
    assert.throws(() => loadDefaults(join(dir, 'defaults.json')), (e) => e instanceof GenerateError && /defaults\.json is missing/.test(e.message));
    assert.throws(() => loadStages(join(dir, 'stages.json')), /stages\.json is missing/);
    writeFileSync(join(dir, 'defaults.json'), '{oops');
    assert.throws(() => loadDefaults(join(dir, 'defaults.json')), /can't be read as JSON/);
    writeFileSync(join(dir, 'defaults.json'), JSON.stringify({ settings: [], allowance: DEFAULT_DATA.allowance }));
    assert.throws(() => loadDefaults(join(dir, 'defaults.json')), /missing or not allowed: settings/);
    writeFileSync(join(dir, 'defaults.json'), JSON.stringify({ settings: DEFAULT_DATA.settings, allowance: [{ size: 'XS' }] }));
    assert.throws(() => loadDefaults(join(dir, 'defaults.json')), /allowance/);
    for (const ladderFit of [undefined, [], [{ size: 'XS', files: -1, lines: 1, surfaces: 1, risk: 'low', visible: false, unknowns: 0 }], [{ size: 'XS', files: 1, lines: 1, surfaces: 1, risk: 'huge', visible: false, unknowns: 0 }], [{ size: 'XS', files: 1, lines: 1, surfaces: 1, risk: 'low', visible: 'no', unknowns: 0 }]]) {
      writeFileSync(join(dir, 'defaults.json'), JSON.stringify({ ...DEFAULT_DATA, ladderFit }));
      assert.throws(() => loadDefaults(join(dir, 'defaults.json')), /ladderFit/, JSON.stringify(ladderFit));
    }
    writeFileSync(join(dir, 'defaults.json'), JSON.stringify(DEFAULT_DATA));
    assert.equal(loadDefaults(join(dir, 'defaults.json')).allowance.length, 2);
    writeFileSync(join(dir, 'stages.json'), JSON.stringify({ stages: [] }));
    assert.throws(() => loadStages(join(dir, 'stages.json')), /expected/);
    writeFileSync(join(dir, 'stages.json'), JSON.stringify({ stages: STAGE_LIST }));
    assert.equal(loadStages(join(dir, 'stages.json')).length, STAGE_LIST.length);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('records.js --check fails on any stale output (guards.json, the ladder blocks) and names what is missing', { timeout: 60000 }, () => {
  const root = mkRoot();
  try {
    assert.equal(records_js(root).status, 0);
    const ok = records_js(root, '--check');
    assert.equal(ok.status, 0, ok.stdout + ok.stderr);

    const guards = join(root, 'plugin', 'scripts', 'guards.json');
    const good = readFileSync(guards, 'utf8');
    writeFileSync(guards, good.replace('"mode": "block"', '"mode": "warn"'));
    let r = records_js(root, '--check');
    assert.equal(r.status, 1);
    assert.match(r.stderr, /guards\.json is out of date/);
    writeFileSync(guards, good);

    const ladder = join(root, 'plugin', 'skills', 'plan', 'references', 'ladder.md');
    const fine = readFileSync(ladder, 'utf8');
    writeFileSync(ladder, fine.replace('| XS | 0 | 2 | 0 |', '| XS | 0 | 9 | 0 |'));
    r = records_js(root, '--check');
    assert.equal(r.status, 1);
    assert.match(r.stderr, /ladder\.md is out of date/);
    writeFileSync(ladder, fine.replace('Hand-written text stays.', 'Hand-written text changed.'));
    assert.equal(records_js(root, '--check').status, 0, "text outside the blocks is the author's");
    writeFileSync(ladder, fine);

    // a card's check changes: guards.json is stale until written again
    const card6 = join(root, 'practices', '0006-the-human-releases.md');
    const text6 = readFileSync(card6, 'utf8');
    writeFileSync(card6, text6.replace('release_guard (shell, block)', 'release_guard (shell, warn)'));
    r = records_js(root, '--check');
    assert.equal(r.status, 1);
    assert.match(r.stderr, /guards\.json is out of date/);
    assert.equal(records_js(root).status, 0);
    assert.equal(records_js(root, '--check').status, 0);
    assert.match(readFileSync(guards, 'utf8'), /"check": "release_guard",[^}]*"mode": "warn"/);

    // a card with a bad line stops everything, naming the file and the line
    writeFileSync(card6, text6.replace('release_guard (shell, block)', 'release_guard (shell, sometimes)'));
    r = records_js(root, '--check');
    assert.equal(r.status, 1);
    assert.match(r.stderr, /0006-the-human-releases\.md: Enforced by line not allowed/);
    writeFileSync(card6, text6.replace('release_guard (shell, block)', 'release_guard (nowhere, warn)'));
    assert.match(records_js(root, '--check').stderr, /unknown stage "nowhere"/);
    writeFileSync(card6, text6);

    // missing inputs: a clear error naming each, not a stack trace
    rmSync(join(root, 'plugin', 'scripts', 'defaults.json'));
    r = records_js(root, '--check');
    assert.equal(r.status, 1);
    assert.match(r.stderr, /plugin\/scripts\/defaults\.json is missing/);
    assert.doesNotMatch(r.stderr, /at .*records\.js:\d+/);
    writeFileSync(join(root, 'plugin', 'scripts', 'defaults.json'), JSON.stringify(DEFAULT_DATA));
    writeFileSync(ladder, '# Ladder\n');
    r = records_js(root, '--check');
    assert.equal(r.status, 1);
    assert.match(r.stderr, /ladder\.md: needs exactly one "<!-- BEGIN generated: defaults/);
    r = records_js(root);
    assert.equal(r.status, 1, 'writing refuses too');
    assert.equal(readFileSync(ladder, 'utf8'), '# Ladder\n', 'and writes nothing');
    writeFileSync(ladder, fine);
    rmSync(join(root, 'plugin', 'scripts', 'stages.json'));
    r = records_js(root, '--check');
    assert.equal(r.status, 1);
    assert.match(r.stderr, /plugin\/scripts\/stages\.json is missing/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
