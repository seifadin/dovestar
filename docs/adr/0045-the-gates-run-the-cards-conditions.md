# 0045. The gates run the cards' conditions

- **Date:** 2026-12-24
- **Status:** Accepted
- **Topic:** plugin

## Context

Card 0014 said what Ready and Done ask for, and the gates held a part of it again in their own code: only the plan's yes. So work started with a question still open, and a plan of size L without its orchestrator was accepted although the ladder calls for one. The work owner asked why the gate doesn't read the rule, and that no condition be passed as optional. Fifteen more checks only warned although their cards say block, since decision [0025](0025-no-files-in-a-project.md) let every new guard warn first. This amends that part, and [0020](0020-guards-check-themselves-and-warn-first.md)'s warning sprints, and builds on [0009](../../practices/0009-one-source-for-everything.md) (one source) and policy as code, where the rule is data and the enforcement point only evaluates it.

## Decision

- **The rule is written once,** as named conditions in the Practice section of its card, each with its exceptions and a mark that names its checks or says why it is judgment. `scripts/records.js` writes them to `guards.json` and refuses a card whose conditions and checks don't match.
- **The ready gates and `done_gate` hold no condition of their own:** they run every one that names them, each by its evaluator in `conditions.py`; one that nobody can open is said before one the work owner may let through, so that his yes never carries a call past it. A gate that can't read its conditions, or meets one it has no evaluator for, stops the call; the free places stay open, so a repair is possible.
- **New conditions run:** an open question stops writes and agent starts, even with a confirmed plan (a point marked as a task doesn't; one with no mark counts as a question); the plan's team holds every role the ladder calls for, the explorer left out only where the plan says how the main session holds the map; at a hand-over, every role of the team has finished.
- **An output tool nobody has listed** counts as a hand-over while points are open: the work owner is asked, one yes covers that tool until his next message, and it never ends the plan. The tools known to send nothing out are listed in the host's adapter, with name patterns for tools that only read (a name that also holds a writing word doesn't count).
- **A guard does what its card says.** Eleven checks that warned now deny; `handoff_before_new_work` asks, since the choice is the owner's; `change_before_yes`, `yes_on_record` and `settings_not_loosened` see their case only afterwards, or watch what may be the owner's own change, so their cards say warn.

## Where

`practices/0001-checks-run-by-hooks.md` to `practices/0022-assumptions-checked-where-they-hold.md`, `scripts/records.js`, `scripts/pre-commit-hook.sh`, `plugin/scripts/guards.json`, `plugin/scripts/conditions.py`, `plugin/scripts/open_points.py`, `plugin/scripts/plan_file.py`, `plugin/scripts/team_sizing.py`, `plugin/scripts/guard_state.py`, `plugin/scripts/guard_engine.py`, `plugin/scripts/defaults.json`, `plugin/scripts/hosts/claude_code.py`, `plugin/scripts/hosts/port.py`, `plugin/scripts/checks/write.py`, `plugin/scripts/checks/agent_start.py`, `plugin/scripts/checks/shell.py`, `plugin/scripts/checks/delivery.py`, `plugin/scripts/prompt_reminder.py`, `plugin/skills/plan/references/ladder.md`, `plugin/skills/plan/references/practices.md`, `tests/conditions.test.js`, `tests/guard-helpers.js`.

## Alternatives

- A second list of conditions beside the cards: the two drift apart, which is the fault this closes.
- A policy engine such as Open Policy Agent: a second language and a program to install, for a dozen conditions.
- Reading the rule's prose with a model at each call: slow, costly, and the model would judge its own work.

## Consequences

A rule changes in one place, and a condition nobody checks says so. A false alarm in a guard that now denies stops the work until it is met another way, where it was a note before; the project's owner can set one guard to warn. What the gates can't see stays judgment, and the cards name it: a point never put on the list, scores that aren't true, a map the main session doesn't really hold, text handed over in a reply. An agent that was stopped counts as finished, since the host says only that it ended.
