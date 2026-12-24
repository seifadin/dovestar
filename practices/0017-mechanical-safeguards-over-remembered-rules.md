# 0017. Mechanical safeguards over remembered rules

- **Priority:** Core
- **Category:** tooling
- **Source:** Learned in project work
- **Applies to:** whoever sets the rules of a project, and whoever follows them, people and agents
- **Applies when:** a project has a rule that a check could enforce
- **Applies where:** the project's hooks, scripts and tests, and the cards or rules they enforce
- **Status:** Accepted
- **Enforced by:** record_yes_no (prompt, warn)
- **Enforced by:** reading_brief (agent-start, block)
- **Enforced by:** confirm_by_reading (shell, warn)
- **Enforced by:** reader_only_answers (shell, block)
- **Enforced by:** reader_alone (delivery, block)

## Practice

- **checked-not-recalled:** A rule a check can enforce is enforced by a check, not left to recall. A rule no check can enforce stays text, and says so. *(judgment: whether a check could enforce a rule is a design question; the cards' own marks are tested in Dovestar's repository)*
- **planned-once:** Each safeguard is planned once, in one place, with no overlap or bottleneck: one guard per risk, at the earliest point it can be caught. *(judgment: whether two checks catch the same case is for the reviewer)*
- **before-it-runs:** It catches its case before the action runs, blocks it, and reports what it found, with a suggested fix where it has one. Exception: a check that can only see its case afterwards, that watches what may be the human's own change, or that can't be sure of its case, warns, and its card says so. *(judgment: where a case can first be seen is a design question)*
- **human-answers:** What is the human's to decide is asked as a question with a default of no, and goes through only when the human's own next message says yes: once, or for what the question says it covers. Every other finding stops the action with no question. The guard reads that message, so the assistant can't answer for the human. *(checked by `record_yes_no`)*
- **confirmation-is-his:** The human's confirmation of a plan comes from the human's own message, in his own words, within the limits the ladder's Limits name, recorded by a hook, never taken from the reading of the assistant whose work waits on it. *(checked by `reading_brief`, `reader_only_answers`, `reader_alone`, `confirm_by_reading`; judgment: a separate reader judges words that aren't a plain yes)*

## Why

Rules left to recall fail when the work is busy: the rule is read once, then forgotten under the pressure it was written for. A check does not forget, and a rule that says plainly it is judgment tells everyone where their own attention is needed.

## How to check

Each guard is named on the card it enforces, with the point it runs at and whether it blocks or warns; every card without a guard says that it is judgment. Each check has its own planted case (card 0003). The mechanical part is that a check's name belongs to one card; whether two different checks catch the same case stays with the reviewer. The checks named here record the human's yes or no to a guard's question, and his confirmation of a plan where his words are more than a plain yes: a separate reader, started only on his own message, judges them.
