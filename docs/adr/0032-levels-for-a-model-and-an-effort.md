# 0032. Levels for a model and an effort

- **Date:** 2026-12-23
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0016](0016-agents-run-on-levels.md), where a level named a model alone. A model now also runs at an effort (low, medium, high, xhigh, max), which changes how well it works and what it costs, so a model's name no longer says enough. The host now tells a hook which model and effort really run (Claude Code: the `model` and `effort` fields of a hook's input, from 2.1.345), and takes an effort on each agent call (from 2.1.292), so neither has to be asked of the model or written into the agent files.

## Decision

- **A level belongs to a pair,** a model and an effort (`plugin/scripts/levels.py`). The model's row gives it, from the vendor's own tiering as before. An effort moves it only where the row says so (`efforts`), which is written only when the vendor's page compares the two models itself, by one step at most, and never to top: top runs only on the owner's yes, whatever the effort. No row says so today: Anthropic's effort page suggests comparing Haiku 5.5 at xhigh or max with Sonnet 5.6, and doesn't say they are equal.
- **Efforts by role:** an agent that checks high-risk parts runs at `high` (where a plan has agents of one role on several levels, those on the highest check them, as the ladder says); every other agent at its model's own default, which the vendor chose for general use. The plan may give an agent another, and the project's Caps a role another; an administrator's or the project's highest effort holds over all of them. Where one of these would move the model off its level, its default is asked instead, or the nearest effort that keeps it there.
- **Read from the host:** the session's model comes from the hook's own input, else the transcript (no longer from the plan's `mainModel`, which the session writes itself); its effort from the hook's input alone; never from what a model says of itself. `agent_level` holds an agent to its effort as it does to its level. A call names the effort, as it names the model (where the role, the model or the Caps give one to name): with none, what the agent runs at depends on the session's effort, one saved for the model and one set for all subagents, which a hook can't all see, so the guard asks for it instead of guessing. It asks only where the host names the session's model (from 2.1.345), since older hosts may not take an effort on a call; from 2.1.292 to 2.1.344 a missing effort goes unsaid. Where the host forces one effort on every agent (`CLAUDE_CODE_EFFORT_LEVEL`), it says nothing: no call could change it.
- **A price that changes with the prompt's length** is a second set of prices in the model's row (`longPrompt`), used for the whole request past the length, cache reads counted in it, as the vendor bills it. Haiku 5.5 has one, past 100,000 tokens.

## Alternatives

- A table of levels for every pair, written by us: no vendor publishes one, so each cell would be a guess that looks like a fact.
- Let high effort count as top: the owner's yes would be passed over by a setting.
- The effort in each agent file: it can't follow the risk of the work, and a changed model leaves it stale.

## Consequences

- An agent's effort costs usage where it matters, on the checks of high-risk parts, and nowhere else by default.
- When a vendor states that a model at an effort matches the one above it, a new reading of the pages adds one entry, with no change to the code.
- An agent file that names its own effort isn't seen by the guard: Dovestar's name none.
