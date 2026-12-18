# 0022. Hand off when it costs less

- **Date:** 2026-12-18
- **Status:** Accepted
- **Topic:** plugin

## Context

The ladder's "Handoff when the context isn't needed" was a rule to remember. Every turn carries the whole conversation again, so new work started on a long one costs more on every turn, and near the model's context window the tool drops earlier context on its own. A fixed threshold would be wrong for most models, prices and pieces of work.

## Decision

- **A guard weighs the two costs when a new plan is written** (`handoff_before_new_work`, shell stage, card [0019](../../practices/0019-start-new-work-on-a-lean-context.md)), in `context_cost.py`. Staying costs the plan's turns times the context now, at the cache-read price. A handoff costs writing it, a fresh session's start at the cache-write price, and the same turns on that fresh context. It also projects the context at this session's own rate of growth and checks it against the model's window.
- **The figures are read, not fixed.** The context comes from the session's transcript (the main session's model responses only, each counted once however many lines it is written in; the rate of growth is the median of the last few); the fresh start, from the session's own first turn; the prices and window, from the profile's Models table, which the setup skill's Models step now reads from the vendor's pricing and models pages (cache read and write, context window). Only the handoff's own writing cost, and the fresh start when a session has a single turn, are defaults (`handoffCost`).
- **Only new work is weighed.** A rewrite that keeps every file of the confirmed plan in hand (to widen it, say) is not judged; a plan for other work is.
- **y keeps its one meaning.** When a handoff is cheaper, the guard stops the plan's write and asks; y lets it through once, so the work goes on here. Anything else leaves it stopped, and the fix suggests the handoff.
- **What can't be read is named.** With no transcript, no Models row for the session's model, a row without these prices, or a plan without a turns estimate, the guard warns what it lacks and lets the work go on.
- **It is card 0019's guard,** accepted by the maintainer with this decision; like every new blocking guard it warns for two sprints first ([0020](0020-guards-check-themselves-and-warn-first.md)).

## Alternatives

- A fixed share of the context window: easy, but blind to prices, to the work's length and to the cost of the handoff itself.
- Ask at every message past a size: interrupts work that needs this conversation's evidence.
- Count characters of the conversation instead of the transcript's usage: guesses what the model really carried, cache hits included.

## Consequences

- Where Claude Code keeps no transcript the session can read, the guard can only warn that it can't measure.
- A model priced by the prompt's length is costed at its shortest-prompt prices.
- The profile's Models table gains two columns; older tables still work, without this guard's figures.
