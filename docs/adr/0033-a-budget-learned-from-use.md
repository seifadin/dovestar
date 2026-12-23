# 0033. A budget learned from use, and a team that fits it

- **Date:** 2026-12-23
- **Status:** Accepted
- **Topic:** plugin

## Context

Builds on [0026](0026-estimates-from-the-projects-own-history.md) and [0032](0032-levels-for-a-model-and-an-effort.md). The ladder gives the team a piece of work needs, but nothing said whether the owner's plan has room for it, or what the best team is on the models he has. No host tells a plugin the plan's limits: Claude Code gives the 5-hour and weekly use to the status line alone, which a plugin can't supply, and a hook learns only that a turn ended because a limit was reached, not which one, or when it resets. The owner wants no manual entry.

## Decision

- **Team sizing is its own module** (`plugin/scripts/team_sizing.py`) and works in levels and efforts only: `need` gives the ladder's team, `best` the strongest one within a budget. It goes above the need (cost before speed) only where a level may not be used, never moves anyone to top, leaves what the owner set in the Caps (a level of his that may not be used becomes the nearest that may), and makes roles that build cheaper before roles that check; independent reviews and the checks of high-risk parts never go below middle. It takes a cheaper level only when that is known to lower what goes past; a count of runs is not lowered by levels. When nothing fits, it says so and names what goes past.
- **A budget** is agent runs, tokens and money (at list price) together, with the levels and efforts allowed. It comes from the project's Caps, an administrator's own files on the machine (Claude Code's `managed-settings.json`) and use; where more than one says something, the strictest holds.
- **Learned from use** (`plugin/scripts/limits.py`): what a run of a level takes, from each finished agent's transcript; whether the host gave the model a call asked for, a level asked for five times running and never given being taken as not offered; and, each time a usage limit ends a turn, what was used in the five hours before it. Their medians count only from five observations, the minimum a sprint range needs too (`referenceClass.minimum`); before that nothing is said. Tries again within the same window are one observation. What is left is counted from the last limit reached, since a session that goes on after it shows that the window opened again. Observations older than 30 days are dropped, so a changed plan or a level offered again is learned anew.
- **It only informs:** `team_fits_budget` adds a note when a new plan is written whose team goes past the budget, or uses a level that isn't allowed or offered, with the team that would mend it when there is one. It never stops work. `record_level_given`, `record_agent_usage` and `record_usage_limit` record; a new stage, `turn-failed`, hears of the limit.
- **What is kept:** numbers, times, levels, efforts, agents' ids and Dovestar's own role names (another agent is "other"), in `limits.json` in the plugin's data folder; no text of a chat and no file name. The chat's state file keeps the path of the chat's own transcript, so the reading commands can find it. The guards protect both as they do their other records. "Learned limits: off" in the Caps stops both recording and reading.

## Alternatives

- Ask the owner for his plan's limits: manual entry, and the numbers change without notice.
- Read the status line's figures: the owner would have to install a status line, and only one can run.
- Built-in numbers for each plan: vendors don't publish them as fixed amounts.
- Stop work past the budget: the figure is rough, and a wrong stop costs more than a wrong note (card 0021).

## Consequences

- The learned budget is rough on purpose and errs low: another chat's main session isn't seen, the weekly limit looks like the 5-hour one, a host may report a short throttling or an API key's limit by the same error, and the lower median is taken.
- The money is a weight that makes models comparable, not a bill: a subscription isn't charged by it.
- A cloud chat's data folder starts empty, so nothing is learned there past the chat, and nothing is said.
- A policy delivered from claude.ai, a device profile or the registry isn't read; the levels it takes away are learned from use.
