// The catalogue of sources (plugin/scripts/sources/, decision 0049): every entry carries allowed labels, a link and a
// licence, and the labels of the work give the few entries that fit.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { KINDS } from '../scripts/records.js';
import { SCRIPTS } from './guard-helpers.js';

const ENTRIES = JSON.parse(readFileSync(join(SCRIPTS, 'sources', 'catalogue.json'), 'utf8')).sources;
const py = (code, given = null) => {
  const r = spawnSync('python3', ['-B', '-c', `import json,sys\ngiven=json.load(sys.stdin)\nimport sources\nfrom sources.port import *\nfrom sources.port import source\n${code}`], { input: JSON.stringify(given), encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS } });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};
const cli = (...args) => { const r = spawnSync('python3', ['-B', join(SCRIPTS, 'sources'), ...args], { encoding: 'utf8' }); return { status: r.status, out: r.stdout, err: r.stderr }; };
const pick = (...args) => py('print(json.dumps([s.id for s in sources.pick(sources.catalogue(), *given)]))', args);

test('every entry of the catalogue is well formed, once, and dated', () => {
  assert.equal(py('print(len(sources.catalogue()))'), ENTRIES.length);
  assert.equal(new Set(ENTRIES.map((e) => e.id)).size, ENTRIES.length);
  for (const e of ENTRIES) assert.match(e.checked, /^\d{4}-\d{2}-\d{2}$/, e.id);
});

test('the categories are the cards\' own, and every knowledge area has a source', () => {
  const [categories, areas] = py('print(json.dumps([CATEGORIES, AREAS]))');
  for (const c of categories) assert.match(c, KINDS.practices.fields.Category, c);
  assert.equal(KINDS.practices.fields.Category.source, `^(${categories.join('|')})$`);
  assert.equal(areas.length, 18, 'SWEBOK Guide 4.0 has 18 knowledge areas');
  for (const a of areas) assert.ok(ENTRIES.some((e) => e.areas.includes(a)), a);
});

test('an entry with a wrong label, no label, a plain link, no licence or an unknown key is refused', () => {
  const refused = (change) => py('try:\n  source(given)\n  print("null")\nexcept ValueError as e:\n  print(json.dumps(str(e)))', { ...ENTRIES[0], ...change });
  assert.equal(refused({}), null);
  for (const change of [{ areas: ['cooking'] }, { scales: [] }, { categories: ['x'] }, { link: 'http://a.example/' }, { licence: '' }, { readable: 'yes' }, { odd: 1 }]) assert.match(refused(change), /^swebok: not allowed/, JSON.stringify(change));
});

test('pick: the few that fit, the closest first, and none for another scale or no match', () => {
  assert.deepEqual(pick(['security', 'testing'], [], 'one'), ['asvs', 'swebok', 'ssdf']);
  assert.deepEqual(pick(['process'], [], 'small-team', 2), ['iso-29110', 'fitsm']);
  assert.deepEqual(pick(['security'], [], 'one', 1).length, 1);
  assert.ok(!pick(['management'], [], 'one', 9).includes('safe'), 'made for many teams');
  assert.ok(pick([], ['docs']).includes('oscal'), 'by category alone');
  assert.deepEqual(pick([], []), []);
});

test('the command: prints link and licence, says which source is the user\'s to open, and refuses an unknown label', () => {
  const shown = cli('--area', 'process', '--scale', 'small-team');
  assert.equal(shown.status, 0, shown.err);
  assert.match(shown.out, /29110[^\n]*https:\/\/www\.iso\.org[\s\S]*?Give the user the link only: don't open it or quote it/);
  assert.match(cli('--area', 'security').out, /An MCP server for it, not made by its publisher/);
  assert.match(cli('--category', 'tooling').out, /No source in the catalogue fits/);
  assert.match(cli('--area', 'cooking').err, /one or more of: requirements/);
  assert.equal(cli().status, 2, 'no label at all');
  assert.equal(cli('--area', ',').status, 2);
});
