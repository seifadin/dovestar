---
name: log
description: >
  This skill should be used at the end of a Dovestar sprint, or when the user asks to "log the
  sprint", "record how it went", "was the team the right size", or "tune Dovestar". It records the
  sprint's size, team, time and usage, and proposes tuning when a team was too big or too small.
---

Make the ladder fit this project over time.

## Record

Add one row to the sprint log: `.dovestar/sprint-log.md`, or the log the overrides file's Sprint log section names (its columns: the `setup` skill's sprint log table). An older profile that still holds its table keeps it there until the user moves it.

If the profile's table has no Misses column yet (a profile written before 0.3.0), or no Checks column (before 0.3.5), add it, with an empty cell in the older rows, and show the new header with the row.

- **Team:** the agents used, with models.
- **Checks:** check runs, re-check rounds and hook time, from `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/guard_state.py" summary --file <state file>` (the `Dovestar state file` line of the reminder, as the `run` skill says); it also gives the Misses recorded for the sprint. When the summary has `previousPlan`, a newer plan was confirmed before the log: the sprint's agent runs, check runs, rounds and Misses are in `previousPlan` (hook time covers both plans).
- **Misses:** the entries from the summary, and each other slip that reached the user, in a few words: work done beyond the agreed scope, a point taken as settled that wasn't, a check's warning missed, a wrong reading of an instruction; "none" if none. The learning loop reads these across sprints.
- **Estimate → actual:** time, and usage where the product shows it (for example a usage page per thread or session); otherwise "n/a".
- **Note:** one line: what slowed it down or what was wasted (a late question, an idle agent, a repeated check).

Show the row to the user before saving.

## Guard modes

For each blocking guard in the profile's Guard modes section, count a sprint off its warn period (`<N> sprints left`). When a guard has none left, ask the user whether to switch it to block, or to give it more sprints, one guard at a time (ladder, Guards). Record each answer in that section after their yes.

## Tune

After every few sprints (or when a sprint clearly missed), compare the rows:

- Work sized M that a single developer finished quickly, repeatedly: propose a higher threshold for M.
- Work sized S where the review found many problems: propose sizing similar work as M.
- Questions found after the plan was confirmed: propose a sharper Explorer step for that kind of work.
- The same kind of miss twice: propose a rule, a check or a hook that would catch it, and a generic card if it holds for any project.

Propose each change as a short before/after for the profile's Caps or a note in its Rules pointer. Change nothing until the user confirms.

## Learn

At the end of a sprint, ask whether anything was learned that would hold for any project: a mistake a check could have caught, a step that saved time, a rule that proved itself.

- **Specific to this project:** propose it for the project's own rules, where the profile points.
- **Generic:** draft a practice card (`${CLAUDE_PLUGIN_ROOT}/skills/plan/references/practices.md`, Proposing a new card), with no names, files or rules of this project in it. Show it to the user; deliver it only after they confirm.
