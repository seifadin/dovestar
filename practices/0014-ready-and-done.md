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
- **Enforced by:** change_before_yes (tool-batch, warn)
- **Enforced by:** yes_on_record (tool-batch, warn)

## Practice

Each project keeps two short checklists, agreed with the work owner (the person accountable for the work; an agent may own a delegated part, but only that person agrees the checklists or sets a point aside). The Definition of Ready (DoR) is met before work starts, and the Definition of Done (DoD) before work is called finished or handed over. Each holds at least the conditions below and what the project's own rules add. All are required: an exception is written in its condition, or there is none. The gates run the conditions that name them, from this card.

**Ready:**

- **plan-confirmed:** The work is described in a plan (card 0016), small follow-ups included, and the work owner confirmed that plan with his own message. Agreed work ends when it is handed over: a follow-up after that is new work, with its own Ready. Exception: an agent that only reads may start before the yes. *(checked by `ready_gate`, `ready_gate_shell`, `ready_gate_agents`, `record_confirmation`, `change_before_yes`, `yes_on_record`)*
- **no-open-question:** No question on the open-points list is open: a question waits for the work owner's answer, and an open point not marked as a task counts as a question. Exception: an agent that only reads may start, to help answer it. *(checked by `ready_gate`, `ready_gate_shell`, `ready_gate_agents`; judgment: whether every question was put on the list)*
- **sized:** The work is sized from scored facts (how many files and lines, the surfaces, the risk, whether users see it, the unknowns), never by default, and the plan's size is the one its scores give. Exceptions: a plan already larger than its scores keeps its size; a plan kept from before scores were asked for keeps its own. *(checked by `ready_gate`, `ready_gate_shell`, `ready_gate_agents`; judgment: whether the scores are true)*
- **team-complete:** The plan's team holds every role the ladder calls for at its size. Exceptions: a role the ladder gives to the main session at that size; the explorer, when the plan says how the main session came to hold the map; a developer, when the main session builds every part. *(checked by `ready_gate`, `ready_gate_shell`, `ready_gate_agents`; judgment: whether the main session really holds the map, and whether an unknown needs a researcher)*
- **scope-stated:** The scope line is stated (card 0013). *(judgment: no hook reads the reply)*

**While working:**

- **stays-in-size:** Work that grows past what was agreed joins it while the size holds; when it would change the size, the work owner decides first. *(checked by `ready_gate`, `ready_gate_shell`; judgment: a file written by a command line, which the shell gate holds only to the files approved ahead)*
- **points-kept:** Every point raised (a question, a fix, a choice, "what about…?") goes on the open-points list, marked as a question, a task or, once the work owner has put it off, as later, and closes only when it is done, decided, or set aside by the work owner. *(checked by `save_snapshot`, `keep_instructions`, `snapshot_restored`, `profile_health`; judgment: the checks keep the list and the plan through a compaction; whether every point is on it, and rightly closed, is for the reader)*

**Done:**

- **no-open-point:** No point is open, question or task. One the work owner himself put off is no open point: it is marked as later, stays on the list and is named when the work ends. Exception: the work owner lets the hand-over through with his own yes. *(checked by `done_gate`; judgment: text in a reply hands over too, and no hook reads it)*
- **team-ran:** Every role in the plan's team ran and finished. Exception: a developer the plan lists, when the main session built every part. *(checked by `done_gate`; judgment: an agent that was stopped counts as finished, since the host says only that it ended; whether each did its work well)*
- **checks-pass:** The checks pass at each part's risk level (card 0015), each judged on its whole output (card 0012). *(judgment: the project's own hooks run them; whether they are the right ones is for the reviewer)*
- **misses-logged:** The misses found are recorded, or that there were none. Work that misses the DoD isn't finished: it goes back, and a miss found after hand-over is added to the DoD. *(checked by `misses_logged`; judgment: whether every miss was seen)*
- **lists-revised:** Both lists are revised when they slow the work or let a miss through. *(judgment: when a list slows the work is for the people who work with it)*

## Why

Without explicit checklists, "ready" and "done" mean something different to each person: work starts on a guess and is handed over with gaps. Halfway through, a reply to one point is easily taken as approval of the whole, and the work is finalised with other points still open.

## How to check

Both checklists are known: the conditions above plus what the project's own rules add; an open-points list exists for the work in progress. Each condition names its checks, and the gates run it from this card. The recorded confirmation is compared with the chat's own record where the host keeps one the checks can read; a change to the project before it is reported after the command that made it, whatever the command's text said. A tool the gate doesn't know counts as a hand-over while a point is open. Whether the two checklists are the right ones stays judgment.
