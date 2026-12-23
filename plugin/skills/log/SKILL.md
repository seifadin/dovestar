---
name: log
description: >
  This skill should be used at the end of a Dovestar sprint, or when the user asks to "log the
  sprint", "record how it went", "was the team the right size", or "tune Dovestar". It records the
  sprint's size, team, time and usage, and proposes tuning when a team was too big or too small.
---

Make the ladder fit this project over time.

## Record

The sprint's row goes into the release's commit message as a git trailer, counts only, so no file is written into the project and every chat and computer that clones the repository can read it (decision 0025). Print it with `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/guard_state.py" trailer --file <state file> --plan <plan file>` (the reminder's `Dovestar state file` and `Dovestar plan file` lines): `Dovestar-Sprint: size=L runs=4 checks=12 rounds=2 minutes=96`. It goes in the commit message the `run` skill delivers, on its own line just before `Co-authored-by`. Read earlier rows with `git log --grep='^Dovestar-Sprint:' --format=%B`, keeping the lines that start `Dovestar-Sprint:` (a squash merge can move the line out of the last paragraph, where git's own trailer reading looks). A row once committed is not edited: a correction goes in the next one.

Show the user, in the chat, the row's counts and the rest below; only the trailer's counts are kept.

- **Team:** the agents used, with models.
- **Checks:** check runs, re-check rounds and hook time, from `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/guard_state.py" summary --file <state file>` (the `Dovestar state file` line of the reminder, as the `run` skill says); it also gives the Misses recorded for the sprint. When the summary has `previousPlan`, a newer plan was confirmed before the log: the sprint's agent runs, check runs, rounds, Misses and hook time are in `previousPlan`. The trailer reads the current plan, so log before a new plan is confirmed, as the `run` skill says.
- **Misses:** the entries from the summary, and each other slip that reached the user, in a few words: work done beyond the agreed scope, a point taken as settled that wasn't, a check's warning missed, a wrong reading of an instruction; "none" if none. They are shown in the chat and never saved, since a public history would hold them for good.
- **Estimate → actual:** time, and usage where the product shows it (for example a usage page per thread or session); otherwise "n/a".
- **Note:** one line: what slowed it down or what was wasted (a late question, an idle agent, a repeated check).

Show the trailer line to the user before it goes into the commit message.

## Guard modes

For each guard the overrides file's Guard modes section puts in warn for some sprints (a project with no such line needs nothing here: its guards warn, and only the hand-over gate and the plan's budget ask), count a sprint off its warn period (`<N> sprints left`). When a guard has none left, ask the user whether to switch it to block, or to give it more sprints, one guard at a time (ladder, Guards). Record each answer in that section after their yes.

## Tune

The trailers tune the allowance by themselves: once a size has enough past sprints (`referenceClass.minimum` in `defaults.json`), every new plan of that size is held to the range they give, P50 to P90 (`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/estimates.py" range --project <the project's folder> --size <size>`; ladder, Allowance). The trailer's check runs are the sprint's own: the read-only roles' exploration (the tester's, reviewer's and auditor's runs) is counted apart, in the summary's `roleRuns`. After every few sprints (or when a sprint clearly missed), compare each size's range (`estimates.py range`) with the next size's:

- Work of one size whose range sits at or below the smaller size's: propose a higher threshold for that size.
- Work of one size that keeps passing the top of its range: propose sizing similar work one size up.

Within one chat, also compare what it shows (the misses, the questions, the team): questions found after the plan was confirmed suggest a sharper Explorer step for that kind of work; the same kind of miss twice suggests a rule, a check or a hook that would catch it, and a generic card if it holds for any project. Misses are not kept across chats.

Propose each change as a short before/after for the settings' Caps (an overrides line, at the owner's request) or for the project's own rules. Change nothing until the user confirms.

## Learn

At the end of a sprint, ask whether anything was learned that would hold for any project: a mistake a check could have caught, a step that saved time, a rule that proved itself.

- **Specific to this project:** propose it for the project's own rules, where the profile points.
- **Generic:** draft a practice card (`${CLAUDE_PLUGIN_ROOT}/skills/plan/references/practices.md`, Proposing a new card), with no names, files or rules of this project in it. Show it to the user; deliver it only after they confirm.
