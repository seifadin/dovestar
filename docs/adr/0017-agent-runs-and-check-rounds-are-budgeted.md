# 0017. Agent runs and check rounds are budgeted

- **Date:** 2026-12-13
- **Status:** Accepted
- **Topic:** plugin

## Context

Building 0.3.3, four check rounds each started a fresh tester and reviewer on the full change. Each round found narrower gaps than the last, nothing stopped the next one, and the maintainer's weekly usage ran out before the work was handed over. The ladder's rule 4 (cost before speed) said what to weigh but set no limit.

## Decision

- The plan's Estimate counts the agent runs the work should take, check rounds included. Before a run beyond that count, or a round beyond one re-check, the Sentinel stops and asks the human (the ladder's Budget rule; its Defaults table holds both limits). The limit of one re-check was changed by decision [0018](0018-re-check-until-clean.md).
- A re-check brief carries only the fixes and the findings they answer.
- A minor finding no Done check needs goes on the open-points list, where the human may set it aside for later work, instead of starting a round.

## Alternatives

- A limit in tokens or money: the plugin cannot read either during a session, so it could not keep the limit.
- No limit, trusting judgment: that is what ran the usage out.

## Consequences

- Long check loops become the human's choice, made with what the rounds so far found.
- Minor findings the human set aside are carried into later work, such as the backlog; the open-points list is still empty at hand-over (card 0014).
