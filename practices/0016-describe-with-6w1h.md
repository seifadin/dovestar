# 0016. Describe with 6W1H

- **Priority:** Core
- **Category:** process
- **Source:** the "Five Ws" of journalism and inquiry, with Whom and How (6W1H)
- **Applies to:** whoever writes something others act on, people and agents
- **Applies when:** anything is written for others to act on: work, a card, a brief, a plan, a handoff, a request, or similar
- **Applies where:** wherever such things are written: the conversation, the repository, briefs and records
- **Status:** Accepted
- **Enforced by:** one_owner_per_file (write, block)
- **Enforced by:** brief_6w1h (agent-start, block)
- **Enforced by:** record_agent_owner (after-check, warn)

## Practice

- **answered:** Anything others act on (a practice card, a brief, a plan, a handoff, a task, a request, or similar) answers who, what, whom, when, where, why and how. Each question is answered once, in one place. Exception: a question that doesn't apply. *(checked by `brief_6w1h`; judgment: whether an answer is a good one, and anything but a brief)*
- **one-owner:** Each file has one owner, named where the work is described, and only that owner changes it. *(checked by `one_owner_per_file`, `record_agent_owner`; judgment: a file changed through the shell)*
- **unanswered-is-open:** A question that can't be answered yet is an open point (card 0014). *(judgment: a script can't tell that a question was left out)*

## Why

A description that leaves a question out is filled in by each reader's guess, differently each time. Asking the same seven questions every time makes a gap visible as an open point instead of a surprise at the end.

## How to check

Cards, briefs, plans and handoffs answer each question that applies, once; any question left unanswered is on the open-points list. A check before each write blocks an edit to a file another part owns, and a check before an agent starts blocks a brief that leaves out a question that applies, or its paths. Whether an answer is a good one stays judgment.
