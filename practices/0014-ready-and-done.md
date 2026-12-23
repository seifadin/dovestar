# 0014. Definition of Ready (DoR) and Definition of Done (DoD)

- **Priority:** Core
- **Category:** process
- **Source:** the Scrum Guide's Definition of Done, and the Definition of Ready commonly used with it
- **Applies to:** the work owner and everyone doing the work, people and agents
- **Applies when:** work is agreed, started, and handed over
- **Applies where:** the project's own rules, the conversation, and the work's open-points list
- **Status:** Accepted
- **Enforced by:** ready_gate (write, block)
- **Enforced by:** ready_gate_shell (shell, block)
- **Enforced by:** ready_gate_agents (agent-start, block)
- **Enforced by:** done_gate (delivery, block)
- **Enforced by:** misses_logged (delivery, block)
- **Enforced by:** record_confirmation (prompt, warn)
- **Enforced by:** profile_health (session-start, warn)
- **Enforced by:** snapshot_restored (session-start, warn)
- **Enforced by:** save_snapshot (compaction, warn)
- **Enforced by:** keep_instructions (compaction, warn)
- **Enforced by:** change_before_yes (tool-batch, block)
- **Enforced by:** yes_on_record (tool-batch, block)

## Practice

Each project keeps two short checklists, agreed with the work owner (the person accountable for the work; an agent may own a delegated part, but only that person agrees the checklists or sets a point aside). The Definition of Ready (DoR) is met before work starts; at least, the work is described (card 0016), its scope line is stated (card 0013), and it is sized from scored facts (how many files and lines, the surfaces, the risk, whether users see it, the unknowns), never by default, small follow-ups included. Agreed work ends when it is handed over: a follow-up after that is new work, with its own Ready. Work that grows past what was agreed joins it while the size holds; when it would change the size, the work owner decides first. The Definition of Done (DoD) is met before work is called finished or handed over; at least, its checks pass at each part's risk level (card 0015), each judged on its whole output (card 0012). Every point raised (a question, a fix, a choice, "what about…?") goes on an open-points list, and closes only when it is done, decided, or set aside by the work owner; while a point is open, the work is neither ready nor done. Work that misses the DoD isn't finished: it goes back, and a miss found after hand-over is added to the DoD. Both lists are revised when they slow the work or let a miss through. Where possible, a tool blocks hand-over while points are open.

## Why

Without explicit checklists, "ready" and "done" mean something different to each person: work starts on a guess and is handed over with gaps. Halfway through, a reply to one point is easily taken as approval of the whole, and the work is finalised with other points still open.

## How to check

Both checklists are known: the minimum below plus what the project's own rules add; an open-points list exists for the work in progress; work starts only with the DoR met, and is handed over only with the DoD met and the list empty; the project's tooling enforces it where it can. Checks guard each step: a plan's size must be the one its scores give; writes and agent starts wait for a confirmed plan that has not yet been delivered; a write outside the plan joins it while the size holds and otherwise asks the work owner; hand-over waits for an empty open-points list and a Misses entry, and the plan's confirmation is recorded from the work owner's own message, and compared with the chat's own record where the host keeps one the checks can read; a change to the project before that confirmation is reported after the command that made it, whatever the command's text said. Whether the two checklists are the right ones stays judgment.
