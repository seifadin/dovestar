---
name: run
description: >
  This skill should be used after the user confirms a Dovestar plan (the ladder's Limits say how), or when the user asks to "run the team" or "start the sprint". It runs the
  confirmed team, enforces the limits, forces the final audit and delivers the work the way the
  project profile says.
---

Act as **Sentinel** and **Orchestrator** for the confirmed plan. Follow `${CLAUDE_PLUGIN_ROOT}/skills/plan/references/ladder.md` throughout.

## 1. Before starting

- Confirm there is a plan the user confirmed in this session or in a handoff: the plan file (the path is on the Dovestar reminder) says `confirmed`, or, in a chat in guidance only, his yes came as the ladder says (ladder, Modes of a chat). If not, run the `plan` skill instead.
- Re-read the settings' Checks, Delivery and Caps (the layers, as the `setup` skill shows them) and the project's own rules, and start only when Ready is met: card 0014's conditions, plus what the project's rules add.
- Prepare what every brief carries (ladder, Paths): the settings and rules the agent needs, pasted or written to a file in the working folder; the absolute paths of the ladder, of `practices.md` beside it, of `scripts/audit.sh` and of `scripts/check_selector.py` (the plugin folder, resolved now); and the settings' extra audit checks written to a file, one per line.
- Note the start time; keep a short progress list (task list where available) so the user can follow without reading the details.
- Start every agent, at any step and from any skill, on its level's model: the start value of its level in the settings' Models (built in; ladder, Model levels), and at its effort (ladder, Model levels), always passed as the call's effort where the host takes one, since agent files name neither. To read the levels again from the vendor's pages, follow `skills/setup/references/model-levels.md`; its second reader is started as that file says. If the host refuses a start value, or an agent comes back on another model than the one passed (the user's settings may force one model for every agent, for example `CLAUDE_CODE_SUBAGENT_MODEL_FORCE`), tell the user before going on.
- Put the plan's open questions and every point the user raised on the open-points list in its form (ladder, Ready and Done), and keep it to the end as card 0014 says.

## 2. Build

- Start each `developer` agent, in the background where possible, with: an `Owner: <name>` line (the guards link its writes to its part of the plan), the plan, its own files (and that it may touch no others), the rules it needs, the reuse list, and how to find its checks: `check_selector.py` prints those for what it changed (ladder, Checks by risk).
- Do the Developer duty yourself whenever the plan says so (XS–M, rule 4), under the same rules.
- At L, follow the `orchestrator`'s dispatch list: start what it lists, in its order, and send each finished report back to it to merge; you keep the stall rule and every decision for the user.
- Run independent agents in parallel, never more than the profile's cap at once.
- Tidying first (card 0020): the plan's tidy-first findings are built before the behaviour change, checked to change no behaviour, and delivered first, as their own patch for the user to commit; the behaviour change follows on top of it.

Apply the stall rule (ladder, Stall rule) and the budget rule (ladder, Budget rule) throughout. The plan file's state moves forward only, in a chat with guards on, through `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plan_file.py" state --file <plan file> --to building|checking|delivering`: `building` when the first agent or write starts after confirmation (the hook does it), `checking` when the developers report, `delivering` before section 4; `delivered` is set by the delivery hook at the hand-over (section 5), never by hand. `<state file>` below is the path the reminder prints as `Dovestar state file: <path>`.

**Questions to the user:** one message for all of them, as the ladder's Guards say under Ask once.

**A subagent's 🔴 question:** the agent stops and reports the question as the hook wrote it. Show it to the user exactly as written, and stop. Only the user's own bare yes answers it (ladder, Guards); a background agent's notification does not. After the yes, retry the blocked action yourself, or restart the agent.

**Plan changes:** when an agent reports that the plan doesn't fit (a file it doesn't own, a source that doesn't work, a new question), stop that part and bring it to the user. Never improvise a new direction.

**Deviations by rule:** a special case a written rule decides is decided and recorded as the ladder's Deviations by rule says, not asked. Ask the user only about what that table leaves to him; a case no rule covers goes to him as a question, with the rule proposed to answer it next time.

## 3. Check, in parallel

Once the developers report, start together, each fresh and within the cap, at the depth and on the levels each part's risk calls for (ladder, Checks by risk), each brief naming the high-risk parts:

- `tester`: the profile's checks, plus attempts to break the change, and the Visual-checker duty where the roles give it to the `tester` (ladder, The nine roles);
- `visual-checker`, where the roles call for it (ladder, The nine roles): before and after;
- `reviewer`: the diff against the plan, the reuse list and the project's rules; at S and M, also its judgment of the audit script's findings.

At XS and S, run the Tester duty yourself (ladder, The nine roles); the Reviewer is never the author (rule 1).

When a lock file changed, look its packages up (card 0023): `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/guard_state.py" vulnerabilities --file <state file> --project <the project's folder>` (with `--base <commit>` when the plan has a `base`), a command of its own, again after each later change of a lock file. Tell the user all it prints, the packages it could not look up included; the hand-over reads its result.

Every check is judged as card 0012 says.

Check each finding before acting on it. Send a confirmed finding to the developer that owns the file; a fix that changes the plan goes to the user first.

While building and in fix rounds, run only the commands `check_selector.py` prints for what changed; never the full set before delivery. After fixes, re-check as the ladder's Checks by risk says, and run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/guard_state.py" round --file <state file>` after each fix round.

## 4. Forced final audit

Before anything reaches the user, always record the sprint's Misses (reuse-map misses, slips, or none): `guard_state.py miss --file <state file> --text "..."` or `miss --none`; the delivery guard asks for it. Then:

1. Run `bash <plugin folder>/scripts/audit.sh --base <base-ref> --plan <file listing the planned paths> --extra <file of the profile's extra checks>` in the repository.
2. At L, start the `auditor` now, last, with the script's output, the diff and the plan.
3. Resolve every finding: fix it, or explain to the user why it stands.

Never skip this step, and never deliver while a finding is unexplained.

## 5. Deliver

Deliver only when Done is met (card 0014's conditions, plus what the project's rules add) and nothing is open; the delivery guards block it otherwise. Here, once, comes the whole of the settings' Checks, in the commit rehearsal (`check_selector.py --full` prints it). Deliver as the settings' Delivery says (by default a patch, rehearsed: run the exact commit command against the project's own commit hook in a fresh clone, without pushing, and fix the message until it passes).

The user commits, pushes and releases (ladder, Agents never commit, push or release).

The hand-over ends the plan (ladder, Fit), so record the sprint with the `log` skill just before it: its `Dovestar-Sprint` trailer goes into the commit message you deliver, so the row ships with the work. A follow-up starts again with the `plan` skill.

Summarise for the user: what changed, what was checked and what each check found, anything set aside, and the exact next step for them.

## 6. Close

The sprint is logged before the hand-over (section 5). If the session is getting long, run the `handoff` skill before the next piece of work.
