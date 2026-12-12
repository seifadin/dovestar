# 0006. A forced final audit

- **Date:** 2026-12-12
- **Status:** Accepted
- **Topic:** plugin

## Context

Agents under pressure to finish may skip a test, add an exception or fake a result, and a reviewer can miss it.

## Decision

Before anything reaches the human, `scripts/audit.sh` runs on the change, every time: skipped or focused tests, stubs, unfinished markers, debug leftovers, likely secrets, loosened checks, files outside the plan, and the project's own extra checks. Its findings are judged by the reviewer (S, M) or the `auditor` agent (L); each one is fixed or explained.

## Alternatives

- An audit by an agent alone: slower, costlier, and less consistent than a script for mechanical checks.
- An audit only at large sizes: shortcuts happen in small work too.

## Consequences

- Mechanical checks cost almost nothing and never get tired.
- A project adds its own checks in its profile.
