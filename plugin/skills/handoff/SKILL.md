---
name: handoff
description: >
  This skill should be used when the user asks to "write a handoff", "hand off", "continue in a
  fresh session", "resume from the handoff", when a Dovestar session's context is getting long, or
  before stopping work that isn't finished. It writes or reads the short file that lets a fresh
  session continue exactly where this one stopped.
---

Keep the Sentinel's context small: when the next work no longer needs this session's context, write a handoff, and let a fresh session continue from it.

## When to propose one

Propose a handoff only when the next piece of work doesn't need what this session holds (ladder, Handoff when the context isn't needed), and say why either way:

- **Propose it:** the next work stands on its own (a new feature, a new version with its own plan); or work stops before delivery (end of day, waiting on the user, a usage limit).
- **Stay:** the next work fixes or continues what happened here, and its evidence is in this conversation; a fresh session would lose it.

Every new session is one more chat for the user to keep track of, so don't propose one by habit. When a new plan is written, `handoff_before_new_work` (card 0019) weighs the two costs from this session's own usage; when it asks, show the user its figures and let them decide.

## Write

Save `handoff.md` next to the profile (the project's docs, or `.dovestar/handoff.md`). Replace any older handoff for the same work. Keep it short and factual; it answers 6W1H (card 0016):

```markdown
# Handoff — <work> — <date and time>

## Confirmed plan
<scope, size, team, files by owner — or a pointer to where the plan is, such as this chat's plan file>

## Done
<what is finished and checked, with commit or patch names; the counts the `log` skill reads from `guard_state.py summary`>

## In progress
<each agent or task, its state, what's left>

## Open
<every point still open on the open-points list, as "- [ ] point": questions waiting on the user, findings not yet resolved>

## Next step
<the single next action>
```

The plan file keeps the confirmed plan, and the pre-compaction hook keeps a snapshot of the open points, decisions and paths when this session's context is compacted; the handoff stays the way to continue in a fresh session. Tell the user the handoff is written and that a fresh session can continue with "resume from the handoff".

## Resume

Read the profile, the project's rules and the handoff. Restate the next step in one line, copy the handoff's open points into this session's open-points list, confirm with the user if any needs an answer, and continue with the `run` skill (or `plan`, if the plan isn't confirmed yet: a fresh chat has a new plan file, so the plan is confirmed again there, by the user's own message). Delete the handoff once the work is delivered.
