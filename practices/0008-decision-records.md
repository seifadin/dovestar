# 0008. Decisions are recorded

- **Priority:** Recommended
- **Category:** docs
- **Source:** Architecture decision records (Michael Nygard)
- **Applies to:** whoever makes a design or process decision
- **Applies when:** a project makes design or process decisions that later work must respect
- **Applies where:** the project's decision records
- **Status:** Accepted
- **Enforced by:** records_linked (delivery, block)

## Practice

- **record:** Each significant decision gets a short record: its context, the decision, the alternatives set aside and the consequences, and names the files it touches. *(checked by `records_linked`; judgment: the check sees only that a changed record names a changed file; whether a decision is worth a record, and whether its parts are there, is for the reviewer)*
- **superseded:** A changed decision gets a new record that supersedes the old one; records are never rewritten. *(judgment: no check compares a record with its older text)*

## Why

Without the why, a later change undoes a decision for a reason that was already weighed, or keeps one long after its reason is gone.

## How to check

The repository has a folder of numbered records and an index generated from them. A check at hand-over flags a changed record that names none of the other changed files that aren't records; it can't tell that a change needed a record and has none. Whether a decision is worth a record stays judgment.
