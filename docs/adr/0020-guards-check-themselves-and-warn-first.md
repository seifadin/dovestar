# 0020. Guards check themselves and warn first

- **Date:** 2026-12-18
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0019](0019-cards-carry-their-enforcement.md). Guards depend on things the plugin doesn't control: the fields Claude Code gives its hooks, its version, its settings. A guard that silently stops working puts the rule back on recall. New blocking guards can also be wrong, and a wrong block costs the work it interrupts.

## Decision

- **A guard that blocks asks first.** It stops the action and shows what it caught, with its suggested fix, as a question with a default of no. The user's next message lets the action through once when it is only an entry of the `yes` list in `defaults.json`; any other message, an entry of the `no` list included, clears the question and means no. A background agent's notification (the `notificationMarkers` list there) is not the user's message and changes nothing. A plan's confirmation is the same bare yes. The hook reads the message, so the assistant can't answer for the user. The release guard has no such override: the human releases (card [0006](../../practices/0006-the-human-releases.md)).
- **Warn first.** A new blocking guard warns for two sprints. Then the log skill asks the user, guard by guard, to switch it to block or give it more sprints. The hand-over gate of 0.3.4, `done_gate`, is the exception: `blockFromStart` in `defaults.json` lists it, so it blocks from the start unless the profile's Guard modes line says otherwise. A check that can't be overridden blocks at once at any stage that can deny.
- **Guards check themselves** (card [0018](../../practices/0018-guards-check-themselves.md)). At the start of a session a check confirms that the guards are wired and saves a fingerprint of the plugin's version, the list of guards and the version of Claude Code. The fingerprint also covers the data files the guards read (hook wiring, stages, defaults, secret patterns). It runs again only when one of them changes. A field that appears only on use is checked on its first use, once. The release and delivery guards fail closed when a field they need is missing; every other guard fails open, with a warning. Which guards fail closed is named in one place, where the checks are registered, not in a document. The hand-over decision as a whole fails open when it can't run, as a deliberate exception: it runs on every action, and a failure there would stop all work. The data folder holding the plan, the state and the fingerprint is protected from the assistant: an edit there is denied, and a shell command that names the folder is denied unless it runs the plugin's own `plan_file.py` or `guard_state.py` from the plugin's scripts folder, only reads, or keeps the open-points list or `errors.log` by a path named in full.
- **Hook time is measured, not capped.** The time each stage takes is logged and flagged by a proportion rule against the whole work, with no fixed number in the code.

## Alternatives

- Block from the first day: simpler, but a wrong guard would stop real work before anyone had seen it run.
- Never ask, only block: leaves the user no way past a guard that is wrong in a case nobody planned.
- Check the fingerprint on every message: costs time on every action, for a change that happens a few times a month.

## Consequences

- The first two sprints after a new guard are its trial; the sprint log shows what it found.
- A change of Claude Code's version is noticed at the next session start, not by a guard that has quietly stopped.
- A missing field in a fail-open guard shows as a warning rather than as a silent pass.
