# 0027. Deviations decided by rule

- **Date:** 2026-12-19
- **Status:** Accepted
- **Topic:** plugin

## Context

Builds on [0024](0024-fewer-better-prompts.md) and [0025](0025-no-files-in-a-project.md); makes one exception to [0020](0020-guards-check-themselves-and-warn-first.md). Special cases came to the owner as questions one at a time, as they arose, whether or not they were his to decide: many had an answer in a rule already written, and each question cost his attention. Two guards also flagged harmless work: `accepted_warnings_listed` took a test named "warns on …" for a warning, and `full_set_once` flagged the delivery rehearsal's own full set, the one run its rule asks for. A guard that is known to be wrong teaches people to answer without reading.

## Decision

- **Special cases are decided by written rules,** each with its source, and the decision is recorded as a done line on the open-points list, `- [x] Rule (<the rule>): <what was decided>, because <reason>`, where the owner sees it and a handoff carries it.
- **The owner is asked only about what is his:** the scope, an entry in an allow-list, anything that can't be undone, a change to a rule. The ladder's "Deviations by rule" table lists every question Dovestar asks and who decides it; a case no rule covers goes to the owner as a question, with the rule proposed to answer it next time.
- **A guard ships without a known gap or false alarm** (card 0021): one found is closed, with a planted case, never accepted.
- **The known false alarms are closed:** a line that reports one test's result (`testResultLinePatterns`: a TAP test point or subtest, a spec reporter's mark, pytest's verbose result) is not a warning line; a here-document's body is data, not a redirection (`read_only_roles` reads redirections from the shell reader's own parse); the records folder's own index (`README.md` or `index.md`) is no decision record, while nothing a record says about itself takes it out of the check (`audit.sh --records`); an index made from the files "in this folder" is current when a file of its type beside it, not itself generated, changed, and a note that names no generator or input proves nothing (`generated_current`). `full_set_once` already says nothing while the plan is delivering, which the run skill sets before the rehearsal; a full-set run elsewhere before then is still flagged. Fix texts that offered a y where a guard denies or warns were corrected. Five more found in use are closed the same way, each with its case: a shell run with noexec (`bash -n`) runs nothing, so it is no push, and a shell's options are read as the shell reads them (grouped values such as `-euo pipefail`, `--` before a script named like an option, options after `-c`); a check that takes one file is printed once per file (`{file}`); a plan's paths are matched from its repository's root; the delivery rehearsal's runs in its fresh clone count as one delivery step; and the hooks' share of time is measured from the sprint's first yes, as their timings are.
- **A plan carries its housekeeping review** (card 0020), refused by `plan_file.py` and denied by `housekeeping_in_plan` without it, from the start: the owner chose deny for it, with no warn-first trial ([0020](0020-guards-check-themselves-and-warn-first.md)), since a plan without the review is written again at no cost to anyone, so a gap between the project's patterns and the standard reaches the owner as a decision in the plan, not later as a question.

## Where

`practices/0021-guards-ship-without-known-gaps.md`, `plugin/skills/plan/references/ladder.md` (Deviations by rule), `plugin/skills/run/SKILL.md`, `plugin/scripts/checks/after_check.py`, `plugin/scripts/checks/shell.py`, `plugin/scripts/shell_commands.py`, `plugin/scripts/check_selector.py`.

## Alternatives

- Keep asking case by case: each answer is lost with the chat, and the same case is asked again.
- Decide every case by judgment, unrecorded: the owner can't see what was decided for him, or why.
- Accept known false alarms until they can be fixed properly: card 0021 rules it out.

## Consequences

- The open-points list holds the rules' decisions beside the owner's, so a handoff carries both.
- A rule that decides wrongly is a rule to change, which is the owner's decision; until then it decides as written.
