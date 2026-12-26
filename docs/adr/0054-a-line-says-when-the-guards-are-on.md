# 0054. A line says when the guards are on

- **Date:** 2026-12-25
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0051](0051-the-guards-start-when-asked.md), where a line tells the user that the guards are off after his no, and nothing tells him that they are on. In a live test they had started by themselves, and he learned it from a refused edit.

## Decision

- One line, in his words: "🛡️ Dovestar's guards are on: edits wait for your yes to a plan, pushes are left to you."
- It comes once when the guards start, whatever started them, and once at each later start of a chat that has them on (new, resumed, cleared or forked; a compaction goes on in the same chat). It isn't repeated at each message: a line seen all day is no longer read.
- It goes the way of the "off" line: to the user through the host's own message field, and to Claude, who is told to show it at the top of the next reply. Where nobody would pass it on (a subagent's call, a stage whose answer nobody sees), it waits for the main session's next message or batch of calls.
- A quiet chat where he wasn't asked yet shows neither line, also when a command only reads the overrides folder: nothing is unapproved there, since the first edit still asks him.

## Where

`plugin/scripts/awake.py`, `plugin/scripts/guard_engine.py`, `plugin/skills/plan/references/ladder.md`, `plugin/README.md`, `tests/awake.test.js`.

## Alternatives

- A sign at every message: the reminder already goes to Claude each time, and the user would stop seeing it.
- The "off" line whenever a command only reads the overrides folder: untrue before he was asked, and a repeat after his no.

## Consequences

- Where a host shows its message field, the line may be seen twice, as the "off" line.
- With a call that is refused at once, only Claude is told, since a refusal has no field for the user.
