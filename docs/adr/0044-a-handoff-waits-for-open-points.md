# 0044. A handoff document waits for open points

- **Date:** 2026-12-24
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0025](0025-no-files-in-a-project.md), under which no delivery guard looks at a write to a Project document, since a handoff lists its open points on purpose. In use, the handoff was then rewritten after single steps while points were open, which the owner had asked not to happen.

## Decision

- Writing the Project's handoff document (`dovestar-handoff.md`, in any folder of the Project) while a point is open asks the owner, through `done_gate`. The question says to write it once, when the work moves to another chat or stops.
- His yes covers every write of it for the same plan until his next message, while no other point is opened, as for files sent to him ([0034](0034-one-question.md)).
- It is still no hand-over: the audit, the review and the Misses are not asked for, and the plan does not end.
- Every other Project document passes as before, and so does deleting the handoff.

## Alternatives

- Deny it while a point is open: a handoff written because work stops must list what is open.
- A note only: it does not stop the write.
- Gate every Project document: notes and records are kept beside the work on purpose.

## Consequences

- A handoff with open points costs the owner one yes.
- A handoff kept in the plugin's data folder, outside a Project, is not asked about.
