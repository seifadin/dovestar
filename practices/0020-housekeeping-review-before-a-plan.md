# 0020. Housekeeping review before a plan

- **Priority:** Core
- **Category:** process
- **Source:** Preparatory refactoring (Martin Fowler, "An example of preparatory refactoring", 2015, after Kent Beck: "for each desired change, make the change easy (warning: this may be hard), then make the easy change"); Kent Beck, Tidy First? (O'Reilly, 2023)
- **Applies to:** whoever plans a change, and the work owner who agrees what changes
- **Applies when:** a change is about to be planned
- **Applies where:** the plan, before it is confirmed; the code, files, documents and records the change touches
- **Status:** Accepted
- **Enforced by:** housekeeping_in_plan (shell, block)

## Practice

- **reviewed:** Before every plan, a read-only review of what the change touches: repetition to merge; unused code, files and docs to remove; architectural clean-up, and the structure the change needs added — structure, never behaviour; compliance with the project's own patterns (its ADRs and architecture) and, beyond them, the closest recognised standard or practice, where a gap between the two is raised as a decision, never silently changed; and the refactoring that makes the change easy and integral to the architecture. Each finding names its source and reason. *(checked by `housekeeping_in_plan`; judgment: whether the review was really made, and its findings right)*
- **only-proposals:** Findings are proposals; nothing changes before the owner's yes. *(judgment: the yes itself is checked by card 0014's plan-confirmed)*
- **tidy-first:** Agreed tidying goes first, as its own commit, changing no behaviour. *(judgment: whether behaviour changed is for the review of that commit)*
- **routed:** A finding the change doesn't need joins the plan only when it is in a file the change already touches and keeps the plan at its size; otherwise it goes to the backlog. *(checked by `housekeeping_in_plan`; judgment: whether the change needs the finding)*

## Why

A change laid on top of repetition, dead code or a structure that doesn't fit it is harder to make, review and undo, and it leaves the next change harder still. Making the change easy first, in a separate commit that changes no behaviour, keeps each commit's purpose plain: Beck's advice is to separate the tidying commit from the behaviour change commit. Tidying limited to what the next change needs keeps it from becoming a rewrite; anything beyond that waits in the backlog, where it is weighed on its own.

## How to check

The plan carries the review's findings, or an empty list when it found none. Each finding says where it is, what it is, its kind (repetition, unused, structure, patterns, standard, refactoring), its source (the project's own rule, or the recognised standard), its reason, and its route: tidying first in its own commit, a change made in the plan, the backlog, or a decision for the work owner. Tidying, and a finding made in the plan, are only in files the plan already holds. A plan written without the review is refused, with no question: the review is added and the plan written again. Whether a finding is right, and whether tidying changed behaviour, stays judgment: the review of the tidying commit checks it.
