# 0002. Nine fixed roles that scale

- **Date:** 2026-12-12
- **Status:** Accepted
- **Topic:** plugin

## Context

Large work needs many agents; small work wastes money on them. A fixed team shape is either too big for a typo or too small for a feature.

## Decision

Nine roles, with fixed names: Sentinel, Orchestrator, Explorer, Researcher, Developer, Tester, Visual checker, Reviewer, Auditor. Every role is covered on every piece of work; scaling changes only how many agents share them. A size ladder (XS, S, M, L) picks the smallest team that fits, scored by files, independent groups, surfaces, risk and unknowns. The roles, the ladder and its rules are kept in one file, `plugin/skills/plan/references/ladder.md`.

## Alternatives

- A fixed team for all work: too costly for small work, too thin for large work.
- Roles invented per project: no shared rules, and nothing to compare between sprints.

## Consequences

- Small work runs in one session wearing every role.
- Large work spreads the roles across agents, repeating some (a developer per independent group of files).
