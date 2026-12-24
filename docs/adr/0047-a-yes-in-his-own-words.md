# 0047. A yes in his own words

- **Date:** 2026-12-24
- **Status:** Accepted
- **Topic:** plugin

## Context

Decision [0029](0029-approval-ahead-and-go-ahead-words.md) lets a bare yes or go-ahead word confirm a plan, and nothing else. The work owner wrote "yes please continue as recommended" beside a thank-you, and was asked to write a bare yes. A longer word list would keep growing and still misread: "sure, why not" holds a "not", and "yes, I see the problem" approves nothing. The session itself can read what he means, but it is the one waiting for permission.

## Decision

This adds a third way to confirm a plan; the two of 0029 stay.

- **A separate reader judges his words:** the `yes-reader` agent sees his last message, whole, and nothing of the work. It answers approves, refuses or unsure.
- **The guards own both ends.** The prompt hook keeps the message. The reader starts only on the brief that `reading.py` writes from it, to the letter, and once for a message. The verdict is taken only from a command the reader itself runs, since the host names the agent behind each command; the reader can run nothing else, and nothing may be said to it meanwhile. Only the plugin's own `dovestar:yes-reader` counts, one at a time, and one that has ended is never heard again, so none can be prepared beforehand. The plan, the message and any question must still be the same.
- **Only a clear approval confirms.** Anything else leaves the plan waiting, and the session asks one short question in its own words. A red y/N question is still answered by a plain yes alone: its stakes are higher.
- **The reader is told no rules,** so its file is the one agent file without the pointer to the ladder.

## Where

`plugin/scripts/reading.py`, `plugin/agents/yes-reader.md`, `plugin/scripts/checks/prompt.py`, `plugin/scripts/checks/agent_start.py`, `plugin/scripts/checks/shell.py`, `plugin/scripts/checks/delivery.py`, `plugin/scripts/checks/tool_batch.py`, `plugin/scripts/approval.py`, `plugin/scripts/plan_file.py`, `plugin/skills/plan/references/ladder.md`, `practices/0017-mechanical-safeguards-over-remembered-rules.md`, `tests/conditions.test.js`, `tests/plugin.test.js`.

## Alternatives

- The session reads the answer itself: it would approve its own work.
- Claude Code's own prompt hooks, the form first agreed with the work owner: on his message, a negative judgment would end the turn and cut a question off; on a later step, no other hook can read the verdict.
- The agent's final report as the verdict: some hosts hand it back in a form the hooks don't see.

## Consequences

He can answer as he speaks, in any language, at the cost of one small agent and some seconds when his yes isn't a plain one. A reader can misread; a wrong approval starts work that he can stop, and nothing is committed or pushed by an agent. Where the reader can't run, the session asks.
