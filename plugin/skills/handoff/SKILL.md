---
name: handoff
description: >
  This skill should be used when the user asks to "write a handoff", "hand off", "continue in a
  fresh session", "resume from the handoff", when a Dovestar session's context is getting long, or
  before stopping work that isn't finished. It writes or reads the short file that lets a fresh
  session continue exactly where this one stopped.
---

Keep the Sentinel's context small: when a session grows long or work must pause, write a handoff, and let a fresh session continue from it.

## When to write one

- The session has run long (many turns, large tool outputs, or a summary of earlier context has already happened).
- Work stops before delivery (end of day, waiting on the user, a usage limit).
- Before starting a new piece of work in the same session after a large one.

## Write

Save `handoff.md` next to the profile (the project's docs, or `.dovestar/handoff.md`). Replace any older handoff for the same work. Keep it short and factual:

```markdown
# Handoff — <work> — <date and time>

## Confirmed plan
<scope, size, team, files by owner — or a pointer to where the plan is>

## Done
<what is finished and checked, with commit or patch names>

## In progress
<each agent or task, its state, what's left>

## Open
<questions waiting on the user; findings not yet resolved>

## Next step
<the single next action>
```

Tell the user the handoff is written and that a fresh session can continue with "resume from the handoff".

## Resume

Read the profile, the project's rules and the handoff. Restate the next step in one line, confirm with the user if anything in "Open" needs an answer, and continue with the `run` skill (or `plan`, if the plan isn't confirmed yet). Delete the handoff once the work is delivered.
