// The decision records and the practice cards: every one readable, and the generated indexes
// (scripts/records.js) current (practice 0010).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { problems, outputs, records } from '../scripts/records.js';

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
    assert.deepEqual(Object.keys(card), ['number', 'title', 'file', 'priority', 'category', 'appliesWhen', 'status']);
  }
});

const card = (over = {}) => ({
  file: '0001-a.md', number: '0001', title: 'A', priority: 'Core', category: 'review',
  appliesWhen: 'any change is about to be shared', status: 'Accepted',
  text: '\n## Practice\n\n## Why\n\n## How to check\n', ...over,
});

test('the decision-record template in CONTRIBUTING.md matches the fields the index checks', async () => {
  const { KINDS } = await import('../scripts/records.js');
  const text = readFileSync(new URL('../docs/CONTRIBUTING.md', import.meta.url), 'utf8');
  const template = text.slice(text.indexOf('## Decision records'), text.indexOf('## Practice cards'));
  for (const field of Object.keys(KINDS.adr.fields)) assert.match(template, new RegExp(`\\*\\*${field}:\\*\\*`));
  for (const s of KINDS.adr.sections) assert.match(template, new RegExp(`^## ${s}$`, 'm'));
});

test('a planted bad card is caught, field by field', () => {
  assert.deepEqual(problems('practices', [card()]), []);
  assert.match(problems('practices', [card({ priority: 'Urgent' })]).join(), /Priority/);
  assert.match(problems('practices', [card({ category: 'misc' })]).join(), /Category/);
  assert.match(problems('practices', [card({ appliesWhen: 'x' })]).join(), /Applies when/);
  assert.match(problems('practices', [card({ number: '0002' })]).join(), /expected number 0001/);
  assert.match(problems('practices', [card({ text: '\n## Practice\n' })]).join(), /## Why/);
});

test('a planted bad decision record is caught', () => {
  const adr = { ...records('adr')[0] };
  assert.deepEqual(problems('adr', [adr]), []);
  assert.match(problems('adr', [{ ...adr, topic: 'nowhere' }]).join(), /Topic/);
  assert.match(problems('adr', [{ ...adr, date: '12-12-2026' }]).join(), /Date/);
});
