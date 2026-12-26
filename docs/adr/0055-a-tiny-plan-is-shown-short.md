# 0055. A tiny plan is shown short

- **Date:** 2026-12-25
- **Status:** Accepted
- **Topic:** plugin

## Context

In a live test, adding one word to a file brought the plan in its eleven parts, longer than the work.

## Decision

At size XS the plan is shown in a few lines: what changes and where, how it is checked, the risks and questions there are, and any work approved ahead, in full. The plan file holds the rest (where there is none, in guidance only with no scripts, the rest is shown too), and the user's yes is needed as at any size. From S up nothing changes.

## Where

`plugin/skills/plan/SKILL.md`.

## Alternatives

- No plan at XS: the yes before work is what the guards are for.

## Consequences

- What his yes covers is always shown; what is left out of sight (reuse, practices, housekeeping, the estimate) can be asked for.
