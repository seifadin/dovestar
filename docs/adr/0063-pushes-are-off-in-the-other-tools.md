# 0063. Git's pushes are off in the other tools too

- **Date:** 2026-12-27
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0043](0043-pushes-are-turned-off-by-one-variable.md) and [0059](0059-adapters-for-copilot-codex-and-gemini-cli.md). In Claude Code git's own setting stops a push from inside a program, which no reading of the command sees. It works through a file that the host runs before each command, and no other host has one. There only the release guard stood. The owner asked for it there as well (12-27).

Their hook before a command may change the command. 0043 set that aside for Claude Code, since what runs is then no longer what was written; where there is no file, it is the only way.

## Decision

- **The setting is put in front of the command** (`plugin/scripts/pushes_off.py`), in the one variable of 0043: `export GIT_CONFIG_PARAMETERS=…; <the command>`. The user sees it there; the name in it, `the-user-pushes`, says what it is for.
- **Only where it can matter:** in a chat whose guards run, and for a command that can start a program of its own. `ls`, `cat` or `git status` stay as they are; `git commit` gets it, since the project's hooks run then. Settings the user has in that variable stay, before Dovestar's.
- **It never allows anything.** In Copilot a change that comes with an allowance skips the user's own approval, so none is sent.
- **On from the start** in Copilot, Gemini CLI and Grok Build's terminal tool. Each was run for real, with a scripted model: the setting reached the program, and a rule of the user's own that forbids the command still held.
- **Off until the user turns it on** (`- Pushes off in programs: on` under `## Caps`) in two: Codex takes a changed command only together with an allowance, and whether the user's own forbidding rules then still hold was not settled by a trial; Grok Build's desktop app documents the field, and it can't be run here.
- **Not in Antigravity:** the hook format Dovestar uses there has no way to change a command. Its own, native format has one, but no hook for the owner's message ([0060](0060-adapters-for-grok-build-and-antigravity.md)).
- **The guards go on reading what was written:** the setting is taken off again wherever a command comes back to a hook, so a check that ran with it counts as the check it is.

## Where

`plugin/scripts/pushes_off.py`, `plugin/scripts/hosts/`, `plugin/scripts/guard_engine.py`, `plugin/scripts/checks/session_start.py`, `plugin/scripts/profile_snapshot.py`, `plugin/scripts/defaults.json`, `plugin/skills/settings/SKILL.md`, `scripts/live-hosts.js`.

## Alternatives

- Leave it to the release guard: a push in a make target, a package's script or a program too large to read goes through.
- Change every command: more to read for the user, for nothing.
- Have Antigravity's native hooks do it beside the portable ones: two wirings, and which of them runs is not documented.

## Consequences

- A user who approves commands sees a longer one. Where he let a command go on by its exact text, the host may ask again.
- What 0041 and 0043 name as not covered holds here too: a remote with a push address of its own, a remote on this disk, a program that clears the variable or pushes without git.
- PowerShell commands are left as they are, so on Windows only the release guard stops a push in these tools.
- Text sent to a shell that already runs isn't changed either; in Copilot it is now judged as a command.
- `node scripts/live-hosts.js` checks in each real tool whether a program gets the setting, when a release is prepared.
