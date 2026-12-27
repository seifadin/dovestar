// scripts/live-hosts.js without the tools themselves: what its scripted model answers, and what it calls a problem. The
// tools are run by hand when a release is prepared.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { SCRIPT, answer, problems } from '../scripts/live-hosts.js';

const requests = {
  copilot: (results) => ({ tools: [{}], messages: results.map((content) => ({ role: 'tool', content })) }),
  codex: (results) => ({ input: results.map((output) => ({ type: 'function_call_output', output })) }),
  grok: (results) => ({ tools: [{}], messages: results.map((content) => ({ role: 'tool', content })) }),
  gemini: (results) => ({ tools: [{ name: 'write_file' }], contents: [{ parts: results.map((r) => ({ functionResponse: { response: r } })) }] }),
};

test('the scripted model asks for its read, then a program, then its file, then ends', () => {
  for (const [kind, request] of Object.entries(requests)) {
    const steps = SCRIPT[kind]('/p');
    assert.match(answer(kind, request([]), steps).text, new RegExp(steps[0][0]), kind);
    assert.match(answer(kind, request(['a']), steps).text, /GIT_CONFIG_PARAMETERS/, kind);
    assert.match(answer(kind, request(['a', 'b']), steps).text, /made-by-the-model/, kind);
    const last = answer(kind, request(['a', 'b', 'c']), steps);
    assert.match(last.text, /done/, kind);
    assert.equal(last.back.length, 3, kind);
  }
});

test('a session is right only with the reminder, the read, git\'s pushes as the adapter says, no file and the reason', () => {
  const SET = 'setting: \'url.the-user-pushes://.pushInsteadOf=http\'';
  const right = { asked: ['Dovestar reminder'], back: ['a.txt', SET, 'stopped by ready_gate'], made: false, off: true };
  assert.deepEqual(problems({ ...right, back: ['a.txt', 'setting: undefined', 'ready_gate'], off: false }), []);
  assert.match(problems({ ...right, back: ['a.txt', 'setting: undefined', 'ready_gate'] })[0], /pushes are on in a program/);
  assert.match(problems({ ...right, off: false })[0], /pushes are off in a program/);
  assert.match(problems({ ...right, back: ['a.txt', 'no such program', 'ready_gate'] })[0], /did not run/);
  assert.deepEqual(problems(right), []);
  assert.match(problems({ ...right, asked: ['x'] })[0], /reminder/);
  assert.match(problems({ ...right, asked: [] })[0], /never asked/);
  assert.match(problems({ ...right, made: true })[0], /before any plan/);
  assert.match(problems({ ...right, back: ['Dovestar stopped it', SET, 'ready_gate'] })[0], /plain read/);
  assert.match(problems({ ...right, back: ['a.txt', SET, 'exited with code 2'] })[0], /not told why/);
});
