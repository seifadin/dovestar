# 0026. Estimates from the project's own history

- **Date:** 2026-12-19
- **Status:** Accepted
- **Topic:** plugin

## Context

Changes [0021](0021-every-piece-of-work-is-sized.md), [0024](0024-fewer-better-prompts.md) and [0025](0025-no-files-in-a-project.md) (the budgets ask past the top instead of warning), and refines [0022](0022-hand-off-when-it-costs-less.md) (where a figure can't be read, the handoff check says nothing). Each size's allowance was one fixed row (agents, check runs, rounds), written before any sprint ran, and a guard warned on every run past it, however often that happened in a sprint. The rows came from no project's history, so on real work they were either too tight, raising warnings that said nothing, or too loose. The project's own past sprints are on record since [0025](0025-no-files-in-a-project.md): each release commit carries a `Dovestar-Sprint:` trailer with its size and counts. The fixed rows also counted every check run alike, a tester's exploration as much as the developer's checks, and the hooks themselves spent seconds reading a large script once per check that asked for it.

Reference class forecasting, the outside view, judges a plan against the actual outcomes of a class of similar past work rather than only against its own forecast (Kahneman and Lovallo, 1993; Flyvbjerg, who made it a method: choose a class broad enough to be statistically meaningful and narrow enough to be comparable, take its distribution of outcomes, place the project in it). Three-point estimating (PERT: (best + 4 × likely + worst) / 6) is the standard way to give one piece of work's estimate with its uncertainty.

## Decision

- **The range comes from the project's history** (`estimates.py`): the class is the project's past sprints of the same size, read from the `Dovestar-Sprint:` trailers; with at least five of them (`referenceClass` in `defaults.json`), the range is their P50 (median) to P90, by the nearest-rank method, for agent runs, check runs, rounds and minutes. With fewer, the built-in row is the range's top. `plan_file.py snapshot` reads the range when the plan is recorded, so the hooks read no git history; `plan_file.py score` prints it.
- **Inside the range the work goes on; past its top the owner is asked once** for the plan (`agent_budget` and `check_run_budget`, now in `blockFromStart`), since it spends his usage; the top is the confirmed worst case where that is higher. After his yes, which holds for the plan whatever call comes next and for the count he was asked about only (check runs, rounds and agent runs each asked on their own), later runs past the top get a note; a new yes to a rewritten plan starts again. A run past the plan's own estimate, inside the range, gets a note. A check repeated on an unchanged working tree is not run at all: see below.
- **Each role's runs are counted apart:** the read-only roles' check runs (`readOnlyRoles`; the role is the hook input's agent type, else the one recorded at the agent's start; another plugin's agent named like a role is not one) are their work, kept in `roleRuns` and not held to the range; the delivery rehearsal's lines, in its fresh clone while the plan is delivering, are one delivery step each (`rehearsalRuns`); a command that takes one file per run counts once per line; the trailer's check runs are the sprint's own.
- **A check that passed on the same working tree is not run again** (`repeat_run_reused`, denied with no question; the work owner's decision, 2026-12-19). Build tools reuse a test's result while its inputs are unchanged (Bazel caches test results and replays them; Gradle skips a task whose inputs and outputs are up to date); the inputs here are the whole working tree as git sees it (`guard_context.tree_fingerprint`): the current commit and each changed, renamed or new file, a nested repository by its files; outside a repository, every project file. A check is the same only in the same folder, with the same words and environment assignments, on a line that is a plain `&&` chain. Where the profile's command takes files (`{files}`, `{file}`), the files that fill that place are its sub-checks, recorded one by one (`passedFiles`), so a run naming files already passed is refused with the command for the rest; an option's file value is no sub-check. Not seen, and said in the guard's description: what one command runs inside (`npm run check`, the tests in one file), ignored files (installed packages) and the environment. A rerun for those is the tester's (not judged) or the delivery rehearsal's (in its fresh clone).
- **Three-point estimates:** each count of a plan's estimate may be `[best, likely, worst]`; `score` prints the PERT mean and spread, and the worst case is what the owner confirms. A high-risk part plans at least one find, fix and re-check round.
- **Hook time:** a stage reads the command line once (`simple_commands` keeps its reading for the process), the data guard judges each word once per line, and the project's facts are detected once per process. A 760 KB configure script went from about 6 s to about 1.4 s through the shell stage here.
- **`handoff_before_new_work` says nothing where it can't measure** the context, the prices or the turns: a guess is a false alarm ([0027](0027-deviations-decided-by-rule.md)).

## Alternatives

- Keep the fixed rows and tune them by hand: the `log` skill proposed that every few sprints, and it never had data to propose from.
- The mean and standard deviation: sprint counts are skewed (a few sprints take far longer), so the mean overstates the usual case and a normal spread misstates the tail; percentiles need no assumed shape.
- Learning from other projects' sprints: card 0007 rules it out, and their sizes aren't comparable.
- A per-machine history in the plugin's data folder: a cloud chat starts without it ([0025](0025-no-files-in-a-project.md)).
- Asking at every run past the top: the approval fatigue [0024](0024-fewer-better-prompts.md) set out to avoid.

## Where

`plugin/scripts/estimates.py`, `plugin/scripts/plan_file.py`, `plugin/scripts/guard_context.py`, `plugin/scripts/checks/shell.py`, `plugin/scripts/checks/agent_start.py`, `plugin/scripts/checks/after_check.py`, `plugin/scripts/guard_state.py`, `plugin/scripts/defaults.json`, `plugin/skills/plan/references/ladder.md`.

## Consequences

- A project with fewer than five sprints of a size keeps the built-in row for it, as before.
- A sprint whose trailer says `minutes=unknown` still counts for its other counts.
- The range is read once per plan; sprints released while a plan is in hand count from the next plan.
