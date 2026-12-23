# 0038. Related tests run first, and a result is reused by what it read

- **Date:** 2026-12-23
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0028](0028-test-selection-as-ports-and-adapters.md). Jest and Vitest can run the tests that import a changed file. Their selection misses a test that reads a file without importing it, so 0028 did not use them. And a passed check was reused only while the whole tree stayed the same, though `bash -n` on one file depends on that file alone.

## Decision

- **Related tests first, then all of them.** Where the project is one package and its test script is Jest or Vitest alone, the related command is printed first and the whole script always follows. A failure shows sooner, and no test is missed.
- **A rule may say what its result depends on** (`inputs` in `selection/port.py`: a command and the globs it reads besides the files it is given). A passed result is then reused while the files and those inputs are the same. A command with no such line depends on the whole tree, as before.

## Alternatives

- Related tests alone while building, all at delivery: faster, and it misses exactly the tests its selection can't see.
- Guess inputs from a tool's name: a plugin or a config that reads more would make a stale result pass.

## Consequences

- A change in a Jest or Vitest package runs some tests twice, and the related run counts as a check run of its own.
- A repository with packages inside it keeps the nearest-package rule, or Nx's and Turborepo's.
- Only two commands name their inputs so far: `bash -n` (none) and markdownlint (its configs and the lock files, unless a config loads code of its own).
