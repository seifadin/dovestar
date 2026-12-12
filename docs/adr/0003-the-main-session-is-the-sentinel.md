# 0003. The main session is the Sentinel

- **Date:** 2026-12-12
- **Status:** Accepted
- **Topic:** plugin

## Context

Only the main session can start or stop agents; agents can't start agents. Supervision therefore can't be given to an agent, but at size L the planning and merging work is too much for the session that also supervises.

## Decision

The main session is always the Sentinel: intake, supervision, the stall rule, handoffs, and every decision kept with the human. It writes no code as Sentinel. At size L the Orchestrator duty goes to the `orchestrator` agent, which returns milestones and a dispatch list and later merges reports; the main session carries them out.

## Alternatives

- One session for both duties at every size: overloaded at L.
- An orchestrator agent that starts agents itself: not possible, since agents can't start agents.

## Consequences

- The two duties separate as work grows, as the other roles do.
- Nothing an agent decides reaches the human without passing the Sentinel.
