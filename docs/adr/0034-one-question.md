# 0034. One question where one answer is enough

- **Date:** 2026-12-23
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0024](0024-fewer-better-prompts.md) and [0026](0026-estimates-from-the-projects-own-history.md). The guards asked about each count past the plan's limit on its own: agent runs, then check runs, then rounds, though the owner's answer is about one thing, his usage. A yes to a hand-over was spent on one file, so the next file of the same delivery asked again. And the assistant asked in its own words first, after which the guard asked the same thing. While 0.9.0 was built the owner had to say yes twice to the same two agents, and asked for the questions to be merged.

## Decision

- **One budget question for the plan.** Whichever count passes its top first, the question shows all three with their limits, and a yes covers all three for the rest of the plan (`pastTop` in the chat's state). It belongs to the plan it was asked for: each write of a plan gives it an ID (`plan_file.identity`), which confirming, delivering and a file that joins a part keep, and a rewrite doesn't. So a plan written again asks anew, whatever changed in it, as 0026 has it. A guard the owner set to deny stays closed. Until a plan that follows a delivered one is confirmed, what the delivered plan used isn't held against it.
- **One yes for a hand-over.** A yes to `done_gate` covers every file sent with the same tool, for the same plan, until the owner's next message, while no point is open that wasn't when he answered; the question says so. This holds for tools that only send files to him (the host's `FILE_TOOLS`). Any other hand-over (a command, a merge, a deletion, a page published) is still agreed to on its own, once, for exactly that input (a command: in that folder too): the next one may do something else, or something that can't be undone. A point opened since ends that yes too.
- **The guard's question first.** Where a guard will ask, the assistant makes the call and shows the guard's question exactly as written, with its own reasons and everything else that waits on the owner in the same message; it doesn't ask in its own words first. This is an instruction (the ladder and the `run` skill), not a check.

The code: `plugin/scripts/guard_context.py` (the budget), `plugin/scripts/checks/delivery.py` (the hand-over), `plugin/scripts/checks/prompt.py` (the answer).

What doesn't change: only the owner's bare yes answers; anything else means no; a background agent's notification answers nothing; the release guard asks nothing and lets nothing through; the plan itself always waits for his yes.

## Alternatives

- A budget with a new limit in the question (so many more runs, then ask again): closer control, and one more question each time. The question already says what was used, and a note goes on naming every run past the top.
- Tie a yes to the plan's contents (name, size, parts, estimate), so that an unchanged rewrite keeps it: built first, and dropped, since a rewrite with other files under the same part names kept it too.
- A yes to a hand-over that holds for the whole chat: a later hand-over, of something he hasn't seen, would pass on it.
- Read the owner's free answer to several questions at once: a script can't do that safely (decision 0029).

## Consequences

- The hand-over gate is looser, so its ways around are named (card 0002). Within one plan and one message of the owner's, a second file goes out unseen: the question says that its yes covers it. The owner's answer is read from the state file, which the data folder guards protect; where a host names no data folder (`CLAUDE_PLUGIN_DATA`), those guards don't see a forged message to the prompt stage, as before this decision, and one now opens more than one call.
- A plan not yet confirmed is held to its size's row, not to its own estimate, since nobody agreed to that estimate.
- A yes past the top no longer tells agent runs from rounds: who wants to stop one of them says so, or answers no.
- A yes, or a question still waiting, from 0.8.0 is asked again once.
