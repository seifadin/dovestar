# 0040. Words are split by a reader of our own, compared with Python's

- **Date:** 2026-12-23
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0014](0014-one-shell-reader-for-both-hooks.md). The shell reader scanned a script itself and gave the result to Python's `shlex` to split into words. `shlex` adds a word up letter by letter, so its time grows with the square of a word's length: 900 KB of text in quotes, as an installer may carry, took it most of a minute. The guard then ran out of time and stopped a harmless script.

## Decision

- `words_of` in `shell_commands.py` splits with one regular expression, part by part, in a time that grows with the text.
- `shlex` stays as the reference: a test compares the two on every short text of the characters that matter and on 20,000 seeded longer ones.
- What a guard reads must take a time that grows with its size, not faster: a test doubles the shapes that once took minutes and checks the ratio (`tests/hook-estimates.test.js`).

## Alternatives

- Stop a script with a very long word without reading it: every guard would then stop harmless installers.
- Give such words to `shlex` in pieces: a quote can span the pieces, so it needs a reader of our own all the same.
- A higher time limit: the host stops the hook after its own.

## Consequences

- Compared with 0.9.2 on real files, attack lines and seeded lines, no verdict changed by this reader but one, on purpose: a script that keeps over 200 KB in a variable is no longer taken for one whose variable grows without end. Growing past 1 MB, which no text that is read can hold, is still stopped.
- A folder is looked up on disk once for a call, not again for each line below it (a path with `..` in it is still looked up whole). A script that goes thousands of folders deep still takes long, since the path itself grows.
- Hundreds of thousands of tiny commands still take their time, and past the limit the script is stopped. So is one whose large variables come to more than 64 MB when written out where they are used.
