# 0053. Reading the overrides folder starts no guards

- **Date:** 2026-12-25
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0051](0051-the-guards-start-when-asked.md). There, any call that named a `.dovestar` folder started the guards, even one that only read it, so that an overrides file couldn't be written before they ran. In the first live test a chat only looked whether the project had such a file, and the guards came on with no question: what 0051 meant to end.

## Decision

- A command that names the folder starts nothing when the whole line is written plainly and every command on it is known only to read.
- **Plainly:** words, quotes, variables by their bare name (`${HOME}` and `${PWD}` too), and the marks between commands. Output may only be thrown away (`>/dev/null`, `2>&1`). Any other syntax (a brace, a substitution, a redirect, a comment, a backslash, a here-document, a line over 2000 characters) starts the guards, whatever it says.
- **Known only to read:** the plugin's list of read-only commands (`readOnlyCommands`) without `less`, `file` and `printf`; `test` and `[`; `find` with nothing it runs, deletes or writes; `sed -n` that prints; a few git commands that look; and `cd` to another folder written out. In PowerShell, one listing or reading command alone on its line.
- `cd` into the folder starts them, since the next command can write there without naming it. So does an edit of a file in it by the write tools, as before, and now a PowerShell command that names it.

The owner chose this over a chat that starts its guards when it only looks (12-25).

## Where

`plugin/scripts/awake.py`, `plugin/skills/plan/references/ladder.md`, `tests/awake.test.js`.

## Alternatives

- List the commands that write, and let the rest pass: such a list always misses some (`sort -o`, `git diff --output`).
- Let the shell reader judge any syntax. This was built first: in one round two agents found more than a dozen ways past it, since bash can hide an option in a brace, a command in a subscript, a folder in a variable. Each needed syntax that a plain look at a file doesn't.
- Let any call pass, and look at the file afterwards: by then it is read as the owner's.

## Consequences

- A harmless line outside the rule still starts the guards (`tree .dovestar`, `echo $(ls .dovestar)`); the line of [0054](0054-a-line-says-when-the-guards-are-on.md) then says so.
- Unseen, as in 0051: a folder whose name is put together from parts, a copied folder, a program written earlier. Also a link to the folder made earlier.
