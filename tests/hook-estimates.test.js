// The tests' estimates for hook calls (tests/hook-estimates.js): each stage's limit is the host's own timeout for its hook, the engine's
// budget fits inside it, and reading a long command line grows with its length, not faster (a doubling ratio).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { STAGES, estimateSeconds, limitMs, LONGEST_LIMIT_MS } from './hook-estimates.js';
import { spawnSync } from 'node:child_process';
import { HOOK_TIMEOUT_MS, SCRIPTS } from './guard-helpers.js';


test('every stage has a limit, read from the timeout hooks.json gives its hook', () => {
  const hooks = JSON.parse(readFileSync(join(import.meta.dirname, '..', 'plugin', 'hooks', 'hooks.json'), 'utf8'));
  const commands = Object.values(hooks.hooks).flat().flatMap(e => e.hooks);
  assert.ok(STAGES.length >= 9, `stages read: ${STAGES.join(', ')}`);
  for (const stage of STAGES) {
    const hook = commands.find(h => h.command.endsWith(` ${stage}`));
    assert.equal(limitMs(stage), hook.timeout * 1000, stage);
  }
  assert.equal(HOOK_TIMEOUT_MS, LONGEST_LIMIT_MS, 'the helpers use the derived limit, not a number of their own');
  assert.throws(() => limitMs('no-such-stage'), /no hook for the no-such-stage stage/);
});

test("the engine's budget for a stage fits inside the host's timeout for it", () => {
  for (const stage of STAGES) {
    assert.ok(estimateSeconds(stage) * 1000 < limitMs(stage), `${stage}: ${estimateSeconds(stage)} s < ${limitMs(stage)} ms`);
  }
});

test('the shell reader reads a long command line in time that grows with its length, not faster', () => {
  // The reader's own CPU time in one process (time.process_time), the least of five trials at each size, as Python's
  // timeit advises: another process's load or a slow hook start doesn't count, so the ratio is the code's.
  const probe = `
import math, sys, time
sys.path.insert(0, sys.argv[1])
from shell_commands import Unreadable, simple_commands
from shell_writes import redirect_targets
line = "ls -la /tmp/some/dir && grep -n x file.txt | head -3\\n"
def read(n):
    command = "echo start\\n" + line * n
    best = math.inf
    for _ in range(5):
        start = time.process_time()
        try:
            simple_commands(command)
        except Unreadable:
            pass
        redirect_targets(command)
        best = min(best, time.process_time() - start)
    return best
print(math.log2(read(3000) / read(1500)))
`;
  const r = spawnSync('python3', ['-I', '-c', probe, SCRIPTS], { encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  const exponent = Number(r.stdout.trim());
  // 1.5 is halfway, on the doubling scale, between linear (1) and quadratic (2) growth.
  assert.ok(exponent < 1.5, `doubling the line took 2^${exponent.toFixed(2)} times as long: faster than linear (1), toward quadratic (2)`);
});
