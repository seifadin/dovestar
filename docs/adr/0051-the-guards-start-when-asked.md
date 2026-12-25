# 0051. The guards start when asked

- **Date:** 2026-12-25
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0025](0025-no-files-in-a-project.md). Until now the guards ran in every chat from the moment the plugin was installed: each message brought the reminder, and every edit of a project, a typo included, waited for a confirmed plan. That suits an owner who chose it. Someone who only tries the plugin meets refusals he never asked for, in all his projects, and takes it out again. The guards also began before Dovestar had said a word about itself.

This loosens guards on purpose, which [card 0002](../../practices/0002-guards-never-loosened.md) leaves to the work owner: he decided it on 2026-12-25, with the question, its line for a no, `guards on`, and that the work goes on where nobody answers.

## Decision

- **A chat is quiet until Dovestar is asked for:** nothing is stopped, said or learned, and the state file holds only what a later start needs.
- **What asks for it, for the rest of the chat:** the `plan`, `run` or `handoff` skill, called or typed; one of Dovestar's agents; a plan being written, or a plan the chat already has.
- **What asks for it, for the project:** the user's `guards on` as a whole message; or his yes to one question, asked at the first call of a quiet chat that a guard would have stopped: an edit of the project, or a push. The moment is found by those guards themselves (`ready_gate`, `ready_gate_shell`, `release_guard`), so there is no second list of what counts.
- **Always on:** a project with an overrides file, since its owner asked for Dovestar there, and an environment with `DOVESTAR_GUARDS=always`.
- **An answer that is neither** leaves the guards off in that chat, keeps nothing for the project, and brings the same line, so he knows it.
- **His no** is kept for the project. It is told at once and at the start of each chat there, in one line that says what is off and how to turn it on. It is not repeated at each message: a warning seen all day is no longer read.
- **The question comes once a chat.** Until it is answered, other edits and pushes are stopped with it too, since several can come at once. The very same call of the same caller goes on when it comes again, and when it is the main session's the question is withdrawn, so a run with nobody to answer isn't held for good. A subagent's takes nothing back, since the user may be reading the question. It is withdrawn too once the guards start another way: his next yes or no is then about something else.
- **Once on, on to the chat's end.** The reason is kept in the chat's state, so a deleted overrides file, another folder or a cleared variable doesn't quiet it. No skill, agent or setting turns the guards off in it; the choice is one of the guards' own records.
- **The guards' own records are protected in every chat, quiet or not,** or a quiet chat could write the plan, the yes or the choice that another one goes by.
- **An overrides file isn't written in a quiet chat:** a call that names its folder, even to read it, starts the guards first, a folder at home included, since it rules every project below it, or Claude could loosen them before they begin.
- **What can't be told counts as on:** a damaged plan, state or choice file. An error while looking for the moment to ask is a moment to ask. Only where the state can't be saved does the question not stop the call: no answer could be kept, and it would be asked for ever.
- **Late is as good as early:** when the guards start in a chat that was quiet, whatever started them, what the start hook does and finds is done and said then, with the reminder that the message didn't bring; only the guards' look at themselves is left out, since it takes seconds: it runs at the start of a chat whose guards are on by then. Pushes are turned off through the file the host named at the start, when the same run of the host goes on.

## Where

`plugin/scripts/awake.py`, `plugin/scripts/guard_engine.py`, `plugin/scripts/guard.sh`, `plugin/scripts/asked-for.sh`, `plugin/scripts/guard_context.py`, `plugin/scripts/guard_state.py`, `plugin/scripts/checks/session_start.py`, `plugin/scripts/hosts/`, `plugin/skills/plan/references/ladder.md`, `plugin/README.md`, `tests/awake.test.js`.

## Alternatives

- Hooks in the skills' own headers, which run once the skill does: the host drops them when a chat is resumed, and the reminder on each message would go with them.
- Wake on the word "Dovestar" in a message: a passing mention would start refusals.
- Ask at the start of each chat: most chats change nothing, and a question asked for nothing is soon answered without reading ([0024](0024-fewer-better-prompts.md)).
- Keep the push guard on in a quiet chat: a refusal nobody asked for; the question comes at the first push instead.
- Leave it on, and explain it better: the refusals would still come first.

## Consequences

- In a quiet chat, after a no or once the question went unanswered, Claude may commit, push and publish as it could without the plugin.
- The choice is kept on the computer. A cloud session starts with an empty data folder, so there the question may come once in each chat.
- Turning the guards off again for a project is done by turning the plugin off there; the owner has not asked for a word for it.
- The line at the start of a chat goes to the user through the host's own message field and to Claude, who is told to open with it: which hosts show the field is not known, so in some the line may be seen twice.
- The question can come from a command that only looks like a write, where the shell reader can't tell.
- Without a working `python3`, a computer where nobody asked for Dovestar stays silent; before, every push there was refused.
- A program that loads the guards' own modules and calls them can write their records, the choice included, without naming the folder; the shell reader doesn't see that. It could write a plan or a state so before this decision too.
- With the guards on, a write outside the project is not held, an overrides file at home included: as before this decision.
- A fork of a chat has a new id, so it starts quiet unless the project says otherwise. The overrides file can still come in unseen where no call names it: a name put together from parts, a copied folder, an archive, a checkout or a tool of another server; it shows in the repository's changes.
