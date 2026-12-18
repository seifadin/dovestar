# 0017. Mechanical safeguards over remembered rules

- **Priority:** Core
- **Category:** tooling
- **Source:** Learned in project work
- **Applies to:** whoever sets the rules of a project, and whoever follows them, people and agents
- **Applies when:** a project has a rule that a check could enforce
- **Applies where:** the project's hooks, scripts and tests, and the cards or rules they enforce
- **Status:** Accepted
- **Enforced by:** record_yes_no (prompt, warn)

## Practice

A rule a check can enforce is enforced by a check, not left to recall. Each safeguard is planned once, in one place, with no overlap or bottleneck: one guard per risk, at the earliest point it can be caught. It catches its case before the action runs, blocks it, and reports what it found, with a suggested fix where it has one. A rule no check can enforce stays text, and says so.

A guard that blocks asks the human first: it shows what it caught and its fix as a question with a default of no, and lets the action through once only when the human's own next message says yes. The guard reads that message, so the assistant can't answer for the human. The same holds for the human's confirmation of a plan: it is the human's own bare yes (the message is only a yes word the plugin's defaults list, with at most courtesy words and plain punctuation around it), recorded by a hook, never taken from the assistant's reading.

## Why

Rules left to recall fail when the work is busy: the rule is read once, then forgotten under the pressure it was written for. A check does not forget, and a rule that says plainly it is judgment tells everyone where their own attention is needed.

## How to check

Each guard is named on the card it enforces, with the point it runs at and whether it blocks or warns; every card without a guard says that it is judgment. Each check has its own planted case (card 0003). The mechanical part is that a check's name belongs to one card; whether two different checks catch the same case stays with the reviewer. The check named here records the human's yes or no to a guard's question.
