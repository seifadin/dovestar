# 0021. Every piece of work is sized

- **Date:** 2026-12-18
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0017](0017-agent-runs-and-check-rounds-are-budgeted.md). Before 0.4.0 a confirmed plan never ended: after delivery it stayed "delivering", so follow-ups were written under the old yes without being sized. A write to a file outside the plan went through without a word. And the ladder's rows were prose ("a few files", "many files"), so a plan's size was the planner's call, with nothing to check it against.

## Decision

- **The ladder has numbers.** Each size's row in `defaults.json` (`ladderFit`) gives its limits: files, lines, surfaces, the highest risk, whether users may see the change, unknowns. XS is 1 file and 10 lines; S up to 5 files and 200 lines; M up to 15 files and 400 lines; L above. The line limits follow common code-review practice, which finds reviews catch the most below about 200–400 changed lines. The ladder shows them as a generated table.
- **A plan carries its scores and a turns estimate** (the main session's model responses, as the ladder's Fit counts them). `plan_file.py write` refuses a plan without them, one that scores fewer files than its parts name outright, and one whose size isn't the smallest row that holds its scores. No size is assumed.
- **A plan ends at delivery.** Any hand-over the delivery guards let through (a y or a warning included) moves a plan being delivered to `delivered`. A delivered plan confirms nothing, so the next write or agent start, a small follow-up included, waits for a new plan, sized and confirmed; the hand-over checks still apply to the delivered work. The plan that follows starts its own counts (agent runs, check runs, rounds, misses) when it is first confirmed; the delivered plan's counts are kept for the sprint log.
- **A write outside the plan** joins the writer's part while the plan keeps its size, with a note. When the file would move the plan up the ladder, the ready gate asks the work owner; y lets the write through and moves the plan to the new size. A plan written before 0.4.0, without scores, grows with a note saying its size wasn't checked.
- **A bare yes is judged on the work owner's own words.** A note the app attaches to his message (a whole `<system-reminder>` block) is left out before the yes is judged; whether a message is a background notification is still judged on its whole text.

## Alternatives

- Keep the ladder in prose: simple, but the size stays the planner's guess, which is what this decision removes.
- Stop every write outside the plan: safest, but a one-file growth inside the same size would cost a round trip to the work owner for nothing.
- Count only files: a one-file change of 2,000 lines would size as XS.

## Consequences

- Plans written by older versions are still read; they lack scores, so only their growth notes say so.
- The plan skill scores the work before choosing its size; the delivery hook marks a plan delivered at its hand-over, and the run skill logs the sprint just before it.
- A plan ends when its hand-over is let through, before the tool runs: if the tool then fails, or another hook stops it, handing over again still works, but a fix needs a new plan.
- Line counts are estimates at plan time; a plan that outgrows them is caught when its files grow, not its lines.
