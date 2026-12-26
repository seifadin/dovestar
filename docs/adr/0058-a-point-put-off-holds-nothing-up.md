# 0058. A point put off holds nothing up

- **Date:** 2026-12-26
- **Status:** Accepted
- **Topic:** plugin

## Context

A hand-over, and the handoff document, ask the owner while any point is open. By the end of a long chat most open points were ones he had already said "later" to, and he was asked about them at each file sent. Attaching a public repository to read it asked as well, since its tool's name says "add".

## Decision

- **A third mark, `- [ ] Later: …`,** for a point the work owner himself put off. It stays on the list, is counted in the reminder, is kept through a compaction and goes into the handoff; it holds up neither a hand-over nor a start.
- **It is his to give,** like setting a point aside: Claude writes it only after his word, with the date of that word. No hook can tell, as with a point ticked off.
- **Attaching a repository to read** is a read. To push to one still counts as a hand-over while a point is open.

The owner asked for it in this release (12-26).

## Where

`plugin/scripts/open_points.py`, `plugin/scripts/prompt_reminder.py`, `plugin/scripts/checks/prompt.py`, `plugin/scripts/checks/compaction.py`, `plugin/scripts/checks/delivery.py`, `plugin/scripts/hosts/claude_code.py`, `practices/0014-ready-and-done.md`, `plugin/skills/plan/references/ladder.md`, `plugin/skills/handoff/SKILL.md`, `tests/conditions.test.js`.

## Alternatives

- Tick such a point off: it would be lost from the list and from the handoff.
- Let a yes to the plan cover its hand-over too: not needed once points put off hold nothing up, and a yes to a plan can't know what opens while it is built.

## Consequences

What is asked at a hand-over is only what is really undecided or undone.
