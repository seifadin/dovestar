# 0029. Approval ahead and go-ahead words

- **Date:** 2026-12-22
- **Status:** Accepted
- **Topic:** plugin

## Context

Builds on [0024](0024-fewer-better-prompts.md) and [0027](0027-deviations-decided-by-rule.md), and amends [0020](0020-guards-check-themselves-and-warn-first.md), where a plan's confirmation was the same bare yes as a y/N answer. The owner often says more than a yes: "go ahead", or "build 0.7.0, then 0.8.0, if no further questions arise". Each then needed one more message with a bare yes, a prompt that added nothing. Reading what a free sentence means is not something a script does safely: "don't start building yet" holds the words "start building", and a model reading the owner's intent would be judging its own approval.

## Decision

- **Go-ahead words:** a bare word of the `goAhead` list in `defaults.json` (such as "go ahead" or "ابدأ"), by the same rule as a yes (`approval.bare`: the word as listed, with at most courtesy words and plain punctuation), confirms the plan in hand. A spelling that also reads as another word is left out (Arabic "ابدا", without the hamza, is "never"). A y/N question is still answered by a bare yes alone: its stakes are higher, and its words are fewer on purpose.
- **Approval ahead:** a plan may name the work that follows it (`then`, one entry: a name, the largest size, the worst case and the files it may touch). The owner's own confirmation of that plan approves those too; the plan shows them to him before he answers, and the hooks keep them in the chat's state, tied to that confirmation and to the open points of that moment. His next confirmation replaces them; his bare no takes them back. A plan confirmed by an approval ahead grants none of its own, so approvals never chain.
- **The criteria,** each read by the hooks themselves: the plan follows a delivered one, and the approval was granted by that delivered plan's confirmation; its name was approved ahead; its size and each count of its worst case are no larger than approved; every file its parts name lies inside the files approved; it asks nothing (an empty `questions` list, no housekeeping finding routed to the owner's decision, and no point on the chat's open-points list that was not open when he approved). When every one holds, the ready gate confirms the plan and says so; when one fails, the gate stays shut, names it, and his yes is asked for as before. An approval is used once.
- **Files, while building:** a plan started on an approval ahead keeps the files approved; a write outside them is stopped, whatever the size, and the plan is written again for the owner's yes. This holds for an edit and for a command line that writes a file by a redirect or a write program (`ready_gate_shell`, which also makes such a command wait for the plan's confirmation, as an edit does), and a path through a symbolic link is judged where it leads. What a command line's words don't name is not seen: a program that writes files of its own (a build, an installer, a script, `find -delete`, `xargs`, `git checkout`, `patch`, an archive unpacked into the current folder), a redirect inside `bash -c '…'` or written `>&`, a link made in the same command line (it doesn't exist yet when the line is judged), and a path after a `cd` or `pushd` or through a variable (read from the call's folder, so a `cd` can let a write through). A target the gate can't read whole (a quoted name cut at a space, a variable, a command's output) and the project folder itself or a folder above it count as project writes, so they wait. The shell gate is a second line: it reads what a line's words name, and the edit gates and the delivery checks stay the boundary.
- **What stays the assistant's word:** the plan's own name, size, estimate, questions and parts are written by the assistant, as every plan is; the approval bounds them (size, worst case and files the owner saw), the budget guards hold the work to the worst case, and a file outside the plan that would move it up a size still stops. This is a standard change in ITIL's sense only to that extent: pre-authorised within limits that are set, shown and checked.

## Where

`plugin/scripts/approval.py`, `plugin/scripts/guard_state.py`, `plugin/scripts/checks/prompt.py`, `plugin/scripts/checks/write.py`, `plugin/scripts/checks/shell.py`, `plugin/scripts/guard_context.py`, `practices/0014-ready-and-done.md`, `plugin/scripts/checks/agent_start.py`, `plugin/scripts/plan_file.py`, `plugin/scripts/defaults.json`, `plugin/skills/plan/references/ladder.md`, `plugin/skills/plan/SKILL.md`, `practices/0017-mechanical-safeguards-over-remembered-rules.md` (and its bundled copy in `plugin/skills/plan/references/practices/`), `plugin/scripts/guard_engine.py`, `tests/guards.test.js`.

## Alternatives

- Read the meaning of any message: a negation or a quoted phrase confirms by mistake, or the model approves itself.
- Keep the bare yes only: one more prompt for every plan, which teaches people to answer without reading.
- Approve all later work at once: nothing would bound its size, cost or files.
- Let a plan started on approval ahead approve the next: approvals would chain with no word from the owner.

## Consequences

The owner can approve the next piece of work in the same answer as this one, and is asked again only when it grows past what he approved or raises a question; each plan approves at most the one that follows it. The hooks that read this are the installed plugin's: until 0.7.0 is installed, a bare yes is still needed.
