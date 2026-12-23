# 0039. What a command does, not only what it says

- **Date:** 2026-12-23
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0014](0014-one-shell-reader-for-both-hooks.md), [0020](0020-guards-check-themselves-and-warn-first.md) and [0029](0029-approval-ahead-and-go-ahead-words.md). The guards judged a command by its text. A program's own code, a command put together while it runs and a prompt hook run by hand were limits written in their descriptions. The owner asked for every method that makes misses rarer.

## Decision

Several layers, each covering what the one before it can't see:

1. **The text goes further.** A git command whose verb is built while it runs is stopped, since nobody can read it. So is a program built that way when a word beside it says push (for an agent, commit, publish or release too). Without such a word it passes: `$PYTHON -m pytest` is everyday work, and a guard that stops it teaches people to work around it (card 0021). What another program is given to run (`npm exec`, `uv run`, `flock`, `trap`, `bash -c`) is judged as that command. The code a line gives an interpreter, inline or in a script file, is read for the commands it starts (`program_code.py`), and those are judged like any other.
2. **Git refuses the push itself.** At session start the host's variables file gets `url.<base>.pushInsteadOf`, so a push from any program in the session's commands goes to an address that doesn't work. The owner's own terminal is untouched.
3. **What changed is looked at afterwards** (`checks/tool_batch.py`). A change of the project before the yes, or while a role that only reads works, is reported whatever made it; set to block, it stops the turn.
4. **A yes is compared with the chat's record.** The host writes that record, not a hook, so a yes with no message behind it is found, and taken back when the guard is set to block. A message sent while Claude works carries the id of its turn, so an id can hold several: the record must hold as many answers under it as were taken, and an old id used again is one too many.
5. **A settings file that starts to loosen the guards** is reported, or its reload stopped (`checks/config_change.py`).
6. **The host's sandbox** limits what any program can write and reach. The `setup` skill shows its lines and writes them only at the owner's yes (`sandbox.py`).

The new guards warn first, like any new one ([0020](0020-guards-check-themselves-and-warn-first.md)).

## Alternatives

- Stop every program kept in a variable: built first and dropped, for the reason above.
- Stop every program too large to read: it stops `/usr/bin/git` and bundled tools, so one over 1 MB passes, a limit named in `program_code.py`.
- Turn the sandbox on by itself: a plugin can't, and it changes how every command runs, which is the owner's decision.
- Run each command in a copy of the project and compare: slow, and a push or a request to a server can't be taken back.

## Consequences

- Tried in Claude Code 2.1.357 with a stand-in for the model and these guards set to block: a push with a hidden verb was refused by git, the turn stopped after a program changed a file before the yes, a real yes was found, one sent while Claude was working too, and a made-up one taken back, a settings change that turned the hooks off was not loaded, and inside the sandbox Dovestar's own plan tool found the plans folder read-only.
- Compared with 0.9.0 on real files, before the release: of 5,650 judgments of package and shell scripts, 7 more are stopped, each a real publish. Of 76,763 installed programs, 15 are stopped for an agent, each for a push, a commit or a publish its own code can start.
- Still not stopped before it happens: a remote with a push address of its own (`pushurl`), a push without git, and a change made by a command before the yes, which is reported only after it. The sandbox narrows these where it is on. Each is named in its guard's description.
- A host without a variables file, these two events or a readable record goes on as before; that the record is missing is said once. Claude's cloud chats keep no record the guards can read.
- One more hook runs after each batch of calls, about 0.15 s.
