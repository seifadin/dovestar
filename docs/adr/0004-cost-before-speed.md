# 0004. Cost before speed

- **Date:** 2026-12-12
- **Status:** Accepted
- **Topic:** plugin

## Context

Each new agent starts cold and rebuilds the context it needs. The first plan for this repository split the work across four developers, which would have paid for that context four times to save little time.

## Decision

The ladder's fourth rule: split work across agents only when the time saved is worth the context each new agent must rebuild. The session that already holds the context builds, unless the work is too large for one session. Every plan estimates usage and says why each agent is worth its cost.

## Alternatives

- Split by independent groups of files alone: fast, but cost grows with every group.
- Never split: cheap, but large work outgrows one session.

## Consequences

- At size M the main session usually builds; agents test and review.
- Plans show their usage, so the human can weigh it.
