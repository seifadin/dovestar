# 0046. A script's doubt is asked about

- **Date:** 2026-12-24
- **Status:** Accepted
- **Topic:** plugin

## Context

The data folder guard stopped a real `configure` and 37 more of 683 scripts found on a cloud machine. The shell reader gives a `case` pattern (`/*)`), a comparison (`[[ $x == /* ]]`), an array's item and a variable's glob (`re=[_a-z]*`) the form of a word that could name every folder, and a guard can't tell a harmless one from a deletion's target. Five rules that freed such words were built and tried; independent testers got a real deletion of the guards' records past each one (an array, a here-document, a quoted word that looks like a `case`, `&>`, `$IFS`, `BASH_REMATCH`). The same reading hid a push from the release guard behind `xargs --max-lines`, `xargs --eof`, `dotenv -c` and `git &>file push`.

## Decision

- **The guard judges every word as before.** No pattern is freed by reading: what it stopped in 0.9.4 it doesn't let through by itself.
- **A doubt that only a script's text raises is the work owner's to settle.** Where the line as typed is clean, every script it names could be read, and a pattern in a script could stand for the folder, he is asked y/N (he decided this on 2026-12-24). The question says that the script may change or delete the records, since reading can't rule it out. A word that names the folder with no pattern in it, a step that runs in it, a deletion command given the pattern itself, or a program whose code writes there is refused as before, with no question.
- **His yes covers that command once,** in the folder it was asked for, while what was read (the scripts, the code of the programs they run, and the same for each line those programs start, in both readings below) stays the same. A script swapped for a copy of another one that was read too isn't noticed: the texts are what he approved, not their order.
- **The two guards read some lines a second time, in other ways** (`other_ways`), and stop what either reading stops. The first reading is 0.9.4's, unchanged, so the second can only stop more. It takes `a &>file b` as bash does, one command, where the first takes it as `sh` does, two; and it judges the command that `xargs` or `dotenv` (also `python -m dotenv run`) may run from each word that could start it, since which options take a value differs between versions and programs of one name. A command whose start is still unclear after 500 words is stopped as too large.

## Where

`plugin/scripts/shell_commands.py`, `plugin/scripts/data_guard.py`, `plugin/scripts/release_guard.py`, `plugin/scripts/checks/shell.py`, `plugin/scripts/guard_engine.py`, `tests/guards.test.js`, `tests/release-guard.test.js`.

## Alternatives

- Free `case` patterns, comparisons or globs in variables by a rule: tried five times, and a deletion got through each time.
- Keep refusing: a harmless `configure` has no way to run in a chat.

## Consequences

Of the 38 scripts, one deletes the home folder and is refused; each of the others costs one yes. A wrong yes can let a script change this chat's records, which no yes could before. A command typed with such a pattern is still refused, and can be written without it.

A few deletions passed before this change and still do: a path fed to `xargs` or `read` by a here-document or a here-string, a quoted value that starts with a line break, a brace list (`{rm,-rf,/*}`), a variable set inside `${x:=…}`, and one set from another (`X=$HOME/.claude; rm -rf $X/plugins`). So do files that a script finds only while it runs (his yes lets them run, and a change to one isn't noticed): a path built there (`bash "$(dirname "$0")/b.sh"`), a make file, a script behind a package runner (`uv run bash b.sh`), a program over 1 MB, programs more than three deep, and a relative path in a program started after a `cd`. A push still passes when a loop's items or a variable hold a whole command that hides it (`for c in "dotenv run git push"; do $c; done`, `C="bash push.sh"; $C`). They stay outside what the guard reads, as [card 0018](../../practices/0018-guards-check-themselves.md) says of a path built out of sight.
