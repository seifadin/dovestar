# 0014. One shell reader for both hooks

- **Date:** 2026-12-13
- **Status:** Accepted
- **Topic:** plugin

## Context

Two hooks judge shell commands: the release guard (pushes, skipped hooks, releases) and, since 0.3.1, the delivery gate (hand-overs while points are open). Each had grown its own reader of the command line, and reviews kept finding that each missed shapes the other read: `diff <(git push)` and `find -exec` got past the guard, `… | sh`, `time -p` and a split line continuation past the gate. Two readers also meant twice the upkeep. When a hook failed on an unexpected error, it left a one-line note and nothing else, so a bug could keep firing unseen.

## Decision

One module, `plugin/scripts/shell_commands.py`, reads what a command line will run, and both hooks use it. It only reads; each hook keeps its own rules and its own way of failing: the guard blocks what it can't read, the gate lets it through with a note.

- It reads the way the shell does, in one pass that tracks quotes: comments, here-documents (and which ones a shell runs), substitutions and process substitutions outside single quotes, `bash -c`, `eval`, wrappers such as `sudo` and `npx`, text piped into a shell, `find -exec`. NUL bytes are dropped, as bash drops them.
- Script files that exist when the hook runs are read too: `bash x.sh`, `./x.sh` with a shell on its first line, `source x.sh`, `cat x.sh | sh`, `sh < x.sh`.
- A work budget replaces a depth limit: inner texts are read from a queue, up to ten times the command's length (at least 1 MB). Real commands fit at any depth; only deliberately stacked input runs out.
- `plugin/scripts/hook_support.py` holds the data folder and `errors.log`: every hook's safety net writes the full report of an unexpected error there (the newest kept, at most 64 KB) and names the file in its note. Tests fail if a safety net fires on any normal case.
- The launcher scripts set Python's import path themselves, so the modules are found even when `PYTHONSAFEPATH` is set; the guard's launcher blocks if the guard can't start at all.

## Alternatives

- Keep two readers and copy fixes between them: the gaps already showed that copies drift.
- A depth limit (3, then 8): arbitrary, and it cut off real commands sooner than the budget does.
- Read no script files: the common `bash deploy.sh` would pass unread.
- Silence linters' warnings on the safety nets: they are kept on purpose and recorded under the profile's accepted warnings instead.

## Consequences

- A fix to how commands are read reaches both hooks at once; one table of command shapes in the tests holds them alike.
- What still can't be read is listed in one place, the module's own description: a file the same command writes first, a command built while running (`git $(echo push)`), and programs it doesn't know that run other commands.
- A hook that fails leaves its details in `errors.log`, in the plugin's data folder, never in a project.
