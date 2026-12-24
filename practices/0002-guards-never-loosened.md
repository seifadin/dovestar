# 0002. Guards are never loosened to pass

- **Priority:** Core
- **Category:** testing
- **Source:** Learned in project work
- **Applies to:** whoever changes the project, people and agents
- **Applies when:** a project has tests, linters or other guards
- **Applies where:** the repository: tests, linters, allow-lists and their settings
- **Status:** Accepted
- **Enforced by:** guards_not_loosened (delivery, block)

## Practice

- **fix-the-change:** When a guard fails, fix the change, not the guard. A test is never skipped, weakened or rewritten to pass, and no new exception is added to an allow-list. Exception: the human decides it, for a reason recorded next to it. *(checked by `guards_not_loosened`; judgment: a weakening no pattern shows)*
- **ways-around:** When a guard must let something through that it stopped, the change names, before it is built, the ways around it that the narrower guard must still stop (another spelling, a value set out of sight, a step that runs code from elsewhere), and each becomes a case the tests try. *(judgment: no script knows every way around a guard)*

## Why

A guard loosened once to get a change through stops protecting everything after it, and nobody notices.

## How to check

The diff adds no skipped or focused tests, no new allow-list entries and no turned-off rules without a recorded decision; an audit script flags them. A check at hand-over flags added skips, new allow-list entries and turned-off rules. A weakening no pattern shows stays judgment, for the reviewer.
