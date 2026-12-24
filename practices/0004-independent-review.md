# 0004. Independent review

- **Priority:** Core
- **Category:** review
- **Source:** Code review, the four-eyes principle
- **Applies to:** the author of a change and a fresh reviewer
- **Applies when:** any change is about to be shared
- **Applies where:** wherever changes are reviewed (a review step, a pull request)
- **Status:** Accepted
- **Enforced by:** read_only_roles (shell, block)
- **Enforced by:** record_review_done (agent-stop, warn)
- **Enforced by:** review_after_last_edit (delivery, block)

## Practice

- **not-the-author:** Whoever wrote a change never reviews or audits it. *(checked by `read_only_roles`; judgment: who wrote what through a program the edit tools don't see)*
- **fresh-review:** A fresh reviewer checks it against the plan and the project's rules before it is shared, after its last edit. *(checked by `review_after_last_edit`, `record_review_done`; judgment: whether the review was a good one, and files changed through the shell)*
- **scripts-first:** Mechanical checks run as scripts; judgment comes from the reviewer. *(judgment: which part of a review is mechanical is a matter of reading it)*

## Why

The author reads what they meant, not what they wrote, and repeats their own blind spots.

## How to check

Each change shows a review by someone or something other than its author, and the audit script's output. A shell check keeps the read-only roles from changing files, and a check at hand-over blocks it when a file changed after the last review; a reviewer's stopping is what marks a review done. The hand-over check sees only edits made through the edit tools: a file changed through the shell, or written by a script an interpreter runs, leaves it no trace, and that stays judgment for the reviewer. Whether the review was a good one stays judgment.
