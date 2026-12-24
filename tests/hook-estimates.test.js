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
  // timeit advises, the two sizes in turn, so that a busy spell of the machine falls on both: another process's load or a slow hook start doesn't count, so the ratio is the code's.
  const probe = `
import math, sys, time
sys.path.insert(0, sys.argv[1])
from shell_commands import Unreadable, simple_commands
from shell_writes import redirect_targets
line = "ls -la /tmp/some/dir && grep -n x file.txt | head -3\\n"
def read(n):
    command = "echo start\\n" + line * n
    start = time.process_time()
    try:
        simple_commands(command)
    except Unreadable:
        pass
    redirect_targets(command)
    return time.process_time() - start
pairs = [(read(1500), read(3000)) for _ in range(5)]
print(math.log2(min(b for _, b in pairs) / min(a for a, _ in pairs)))
`;
  const r = spawnSync('python3', ['-I', '-c', probe, SCRIPTS], { encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  const exponent = Number(r.stdout.trim());
  // 1.5 is halfway, on the doubling scale, between linear (1) and quadratic (2) growth.
  assert.ok(exponent < 1.5, `doubling the line took 2^${exponent.toFixed(2)} times as long: faster than linear (1), toward quadratic (2)`);
});

test('the shell stage takes a time that grows with a script, not faster, whatever fills it', () => {
  // As above, the CPU time of one process, the least of five, the two sizes in turn, with what the process keeps
  // emptied before each. The whole stage runs, every check of it. The shapes are those that once took minutes or ran out of time: a huge quoted
  // text, a huge word, data packed in one, an export per line. (Folder changes are counted in shell.test.js.)
  const probe = `
import contextlib, functools, io, json, math, os, sys, tempfile, time
folder = tempfile.mkdtemp()
os.environ.update(CLAUDE_PLUGIN_DATA=os.path.join(folder, "data"), CLAUDE_PROJECT_DIR=folder, DOVESTAR_GUARD_SECONDS="60")
sys.path.insert(0, sys.argv[1])
import data_guard, guard_engine, shell_commands
shapes = {
    "quoted": lambda n: "echo '" + "a b;c " * (n // 6) + "'\\n",
    "double quoted": lambda n: 'echo "' + "a b;c " * (n // 6) + '"\\n',
    "word": lambda n: "x=" + "a" * n + "\\n",
    "packed": lambda n: 'echo "' + "QUJD" * (n // 4) + '" | base64 -d > /dev/null\\n',
    "exports": lambda n: "".join(f"A{i}=v{i}; export A{i}\\n" for i in range(n // 20)),
}
def emptied():
    for module in list(sys.modules.values()):
        for thing in list(vars(module).values()) if os.path.dirname(getattr(module, "__file__", None) or "") == sys.argv[1] else []:
            if isinstance(thing, functools._lru_cache_wrapper):
                thing.cache_clear()
    shell_commands._read.clear()
    data_guard._real.clear()
    data_guard._real["/"] = "/"
def took(shape, n):
    path = os.path.join(folder, "s.sh")
    with open(path, "w") as f:
        f.write(shape(n))
    event = json.dumps({"session_id": "s", "tool_name": "Bash", "tool_input": {"command": f"bash {path}"}, "cwd": folder})
    emptied()
    sys.stdin, said = io.StringIO(event), io.StringIO()
    start = time.process_time()
    with contextlib.redirect_stderr(said):
        status = guard_engine.main(["guard_engine.py", "shell"])
    spent = time.process_time() - start
    assert status == 0, said.getvalue()
    return spent
for name, shape in shapes.items():
    pairs = [(took(shape, 200_000), took(shape, 400_000)) for _ in range(5)]
    print(name, round(math.log2(min(b for _, b in pairs) / min(a for a, _ in pairs)), 2), sep="\\t", file=sys.__stdout__)
`;
  const r = spawnSync('python3', ['-B', '-c', probe, SCRIPTS], { encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  const exponents = r.stdout.trim().split('\n').map((line) => line.split('\t')).filter((found) => found.length === 2);
  assert.equal(exponents.length, 5, r.stdout);
  for (const [name, exponent] of exponents) assert.ok(Number(exponent) < 1.5, `${name}: doubling the script took 2^${exponent} times as long`);
});
