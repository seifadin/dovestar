# 0042. A plan lists its assumptions, and how each was checked

- **Date:** 2026-12-23
- **Status:** Accepted
- **Topic:** practices

## Context

0.9.1 made every git command fail in Claude cloud chats ([0041](0041-pushes-are-turned-off-without-counting.md)). It passed its tests, three reviews, two test rounds, an audit and a trial in the real host. All of them rested on one unnoticed assumption, that a hook sees the same git settings as a shell command. The owner's answer: don't build on what isn't verified.

## Decision

- Card 0022: a plan lists what it relies on outside its own code, where each point must hold, and how it was checked there.
- The plan file carries `assumptions`, a list ([] when there is none). Each entry has `assumed`, `where`, and either `checked` (how, in that place) or `risk` (what stays open).
- `assumptions_in_plan` (shell stage) refuses to write a plan without it, from the start and with no question, as `housekeeping_in_plan` does: Claude adds the list itself. Both guards judge a line that only writes the plan: another command on it may be putting the file right first. `plan_file.py` and the server's `check_plan` refuse such a plan in every case.
- An open risk is shown in the plan, and the owner's yes accepts it. It keeps a plan approved ahead from starting by itself ([0029](0029-approval-ahead-and-go-ahead-words.md)).
- The `reviewer` looks for assumptions the list doesn't name.

## Alternatives

- A trial in the real place before every release: it finds the fault only once everything is built on it, and costs the owner an install each time. It stays one way to check an assumption.
- Count each unchecked assumption as an unknown, which makes the work size L: the size would then say something about the risk, not about the work.
- A guard that finds assumptions in the change itself: it can't tell a fact from an assumption, so it would flag harmless work (card 0021).

## Consequences

- A guard sees that the list is there, not that it is complete or true.
- A plan written for 0.9.2 or earlier is refused until it has the list; a plan already recorded goes on.
