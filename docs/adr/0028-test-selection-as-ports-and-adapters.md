# 0028. Test selection as ports and adapters

- **Date:** 2026-12-22
- **Status:** Accepted
- **Topic:** plugin

## Context

Builds on [0023](0023-settings-in-layers.md) and [0026](0026-estimates-from-the-projects-own-history.md). Which checks a change needs was read in one function, `project_facts.detect_now`, from a fixed list of tools; adding a project's own affected-tests tool meant editing that function. Bazel shows the exact answer: a build tool that knows each target's inputs re-runs only what a change affects. Many projects already have such a tool. The tests also stopped a hook call after a fixed 30 seconds, a number picked by hand, and the clock override `DOVESTAR_NOW` (0.6.1) was honoured wherever it was set.

## Decision

- **One port, several adapters** (Cockburn's hexagonal architecture): `plugin/scripts/selection/` holds the port, a provider that takes the project (root, files, package folders) and returns rules and full-set commands. `selection.providers()` lists them in order. The first are the tools Dovestar already read (package scripts with the whole-tree rule for a file in no package, Python, make, markdownlint, shell scripts), moved behind the port with no change in behaviour (this repository's detected facts are the same before and after, and the existing tests pass unchanged).
- **A project's own affected-tests tool where it tracks what a change affects itself:** pytest-testmon declared (in any spelling PEP 503 treats as one, comments aside) narrows pytest to `--testmon` for Python files, since testmon follows the code the tests ran, while a change to `pyproject.toml` (pytest's own settings) or a `conftest.py` (run as pytest collects) runs every test; a Bazel workspace whose BUILD files declare a test rule runs `bazel test //...`, exact by Bazel's own cache of each target's declared inputs (with no test rule it would exit 4), and not in the whole set when a root `check` script is the whole set. The whole set still runs every test at delivery.
- **No narrowing from a file list.** Jest's and Vitest's related tests follow imports only, while tests also reach files no import leads to (fixtures read from disk, setup files and environments named in a config or a test's docblock, transformers, Babel plugins, presets); three review rounds each found another such path, and a run that tests nothing is reported as a pass. So their test scripts run whole, as before; a later provider may ask the tool itself which tests a file reaches.
- **Nx and Turborepo are left for later providers.** Their affected sets include the packages that depend on a changed one, which Dovestar's nearest-package rule does not (it runs the changed package's own scripts); until they have providers, the whole set at delivery covers the dependents. Nx can read the working tree (`nx affected --files`, `--uncommitted`, `--untracked`); Turborepo's `--affected` compares commits (`main...HEAD` by default, and a shallow checkout counts every package as changed), so its provider needs more than one flag.
- **A file no rule covers is unmapped,** and the whole set at delivery covers it: the fallback stays.
- **A hook call in the tests is limited by the host's own timeout for that stage** (`hooks.json`), read by `tests/hook-estimates.js`, since past it the host stops the hook in real use. The engine's own budget (`stageSeconds`) must fit inside it, which a test checks. A slowdown is caught by a doubling ratio (Sedgewick and Wayne, *Algorithms*, 4th ed., 1.4): the reader's CPU time at 2n over its time at n, in one process, the least of five trials each (Python's timeit), so the machine's speed and its load cancel out; linear work reads as about 1, quadratic as about 2, and 1.5 is the line between.
- **`DOVESTAR_NOW` is honoured and said:** no standard signal tells a test run from real use, so a session that starts with it set to a number (the only value the hooks honour) is told (`fixed_clock`, card 0018) that the guards' times don't measure.

## Where

`plugin/scripts/selection/` (the port, its adapters and their shared readings), `plugin/scripts/project_facts.py`, `plugin/scripts/checks/session_start.py`, `tests/hook-estimates.js`, `tests/guard-helpers.js`, `tests/hook-estimates.test.js`, `tests/project-facts.test.js`.

## Alternatives

- Keep one detection function: each new tool edits it, and nothing says where a tool's answer fits.
- Narrow Jest and Vitest by `--findRelatedTests` and `vitest related` with lists of the files they load by themselves: each list missed a path (see above).
- Add Nx and Turborepo providers now: each needs its own reading of the working tree and its own tests; the port takes them later without change.
- A derived import graph now: parsing JavaScript and Python imports is its own piece of work; it can be a later provider behind the same port.
- A wider fixed limit in the tests: a number picked by hand again.
- Honour `DOVESTAR_NOW` only in tests: nothing standard says when a run is a test.

## Consequences

Adding a tool is a new provider and its test, not an edit to detection. A test of a hook that takes longer than the host allows fails, on any machine. One test times the shell reader: its own CPU time in one process at two sizes, the least of five trials each (as Python's timeit advises), so another process's load doesn't count.
