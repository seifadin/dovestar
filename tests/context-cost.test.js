// context_cost.py: what it reads from a transcript and how it weighs a handoff against staying (card 0019).
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { SCRIPTS } from './guard-helpers.js';

const dir = mkdtempSync(join(tmpdir(), 'dovestar-cost-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const py = (code) => {
  const r = spawnSync('python3', ['-B', '-c', `import json, context_cost as c, levels\n${code}`], { encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS } });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};
const turn = (size, extra = {}) => JSON.stringify({ type: 'assistant', message: { model: 'claude-x-1', usage: { input_tokens: 5, cache_read_input_tokens: size - 105, cache_creation_input_tokens: 100, output_tokens: 7 } }, ...extra });
const file = (name, lines) => { const p = join(dir, name); writeFileSync(p, `${lines.join('\n')}\n`); return p; };
const ROW = { model: 'claude-x', output: 10, cacheRead: 0.1, cacheWrite: 2.5, window: 1000000 };

test('measure: the main session\'s turns only, the context each carried, and the median growth of the last few', () => {
  const path = file('t1.jsonl', [turn(30000), '{broken', JSON.stringify({ type: 'user', message: { content: 'hi' } }), turn(50000), turn(999999, { isSidechain: true }), turn(52000), turn(200000), turn(203000)]);
  const m = py(`print(json.dumps(c.measure(${JSON.stringify(path)})))`);
  assert.deepEqual(m, { first: 30000, now: 203000, turns: 5, model: 'claude-x-1', growth: 20000 }, 'the growths 20000, 2000, 148000, 3000: their median (the upper middle)');
  for (const missing of [join(dir, 'none.jsonl'), '', null]) assert.equal(py(`print(json.dumps(c.measure(json.loads(${JSON.stringify(JSON.stringify(missing))}))))`), null);
  assert.equal(py(`print(json.dumps(c.measure(${JSON.stringify(file('t2.jsonl', ['{}', JSON.stringify({ type: 'assistant', message: { usage: { input_tokens: true } } })]))})))`), null, 'no usable turn');
});

test('levels.row_of: the row for the session\'s model, by its ID or an ID it starts with', () => {
  assert.deepEqual(py(`print(json.dumps(levels.row_of({"middle": ${JSON.stringify(ROW)}}, "claude-x-1")))`), ['middle', ROW]);
  assert.deepEqual(py(`print(json.dumps(levels.row_of({"middle": ${JSON.stringify(ROW)}}, "other")))`), [null, null]);
  assert.deepEqual(py('print(json.dumps(levels.row_of(None, "claude-x")))'), [null, null]);
  assert.equal(py('print(json.dumps(levels.row_of({"a": {"model": "claude-x"}, "b": {"model": "claude-x-5"}}, "claude-x-5-1")[0]))'), 'b', 'the longest ID wins');
});

test('judge: stay against a handoff, the window, and what it cannot judge', () => {
  const costs = '{"handoffOutputTokens": 3000, "freshContextTokens": 40000}';
  const j = (m, row, turns) => py(`print(json.dumps(c.judge(json.loads(${JSON.stringify(m)}), json.loads(${JSON.stringify(row)}), ${turns}, json.loads(${JSON.stringify(costs)}))))`);
  const big = '{"first": 30000, "now": 500000, "turns": 40, "model": "claude-x-1", "growth": 2000}';
  const r = j(big, JSON.stringify(ROW), 20);
  assert.equal(r.handoff, true);
  assert.equal(r.stayUsd, 1);
  assert.equal(r.handoffUsd, 0.165);
  const lean = '{"first": 30000, "now": 60000, "turns": 10, "model": "claude-x-1", "growth": 2000}';
  assert.equal(j(lean, JSON.stringify(ROW), 20).handoff, false);
  const near = '{"first": 30000, "now": 900000, "turns": 40, "model": "claude-x-1", "growth": 60000}';
  const w = j(near, JSON.stringify({ ...ROW, cacheRead: 0 }), 3);
  assert.equal(w.handoff, true);
  assert.match(w.reason, /past the model's window of 1000000/);
  const single = '{"first": 500000, "now": 500000, "turns": 1, "model": "claude-x-1", "growth": 0}';
  assert.equal(j(single, JSON.stringify(ROW), 20).freshContext, 40000, 'one turn: the fresh start is the default');
  assert.equal(j('null', JSON.stringify(ROW), 20).handoff, null);
  assert.match(j(big, 'null', 20).reason, /no row for claude-x-1/);
  assert.match(j(big, JSON.stringify({ ...ROW, cacheRead: null, window: null }), 20).reason, /lacks cacheRead, window/);
});

test('measure: a request written as several lines (one per content block) counts once, at its last line', () => {
  const req = (id, size) => JSON.stringify({ type: 'assistant', message: { id, model: 'claude-x-1', usage: { input_tokens: size } } });
  const path = file('t3.jsonl', [req('a', 10000), req('a', 10000), req('b', 60000), req('b', 60000), req('b', 60000), req('c', 110000), req('c', 110000)]);
  assert.deepEqual(py(`print(json.dumps(c.measure(${JSON.stringify(path)})))`), { first: 10000, now: 110000, turns: 3, model: 'claude-x-1', growth: 50000 });
});

test('the command line: a bad turns value or a missing profile is a message, never a traceback', () => {
  const run = (...args) => spawnSync('python3', ['-B', join(SCRIPTS, 'context_cost.py'), ...args], { encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS } });
  const profile = file('profile.md', ['# P', '', '## Models', '', '| Level | Model | Price in / out (USD per 1M tokens) | Cache read / write (USD per 1M tokens) | Context window (tokens) | Quote | Read | Start value |', '|---|---|---|---|---|---|---|---|', '| middle | claude-x | 4 / 20 | 0.2 / 5 | 1M | q | 2026-12-18 | opus |']);
  const transcript = file('t4.jsonl', [turn(30000), turn(500000), turn(510000)]);
  for (const args of [[transcript, profile, 'many'], [transcript, join(dir, 'none.md'), '5'], [transcript]]) {
    const r = run(...args);
    assert.equal(r.status, 2, args.join(' '));
    assert.doesNotMatch(r.stderr, /Traceback/);
  }
  const ok = run(transcript, profile, '20');
  assert.equal(ok.status, 0, ok.stderr);
  const verdict = JSON.parse(ok.stdout);
  assert.equal(verdict.window, 1000000, 'a real Models header, with the window written as 1M');
  assert.equal(verdict.handoff, true);
});
