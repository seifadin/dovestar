---
name: run
description: >
  This skill should be used after the user confirms a Dovestar plan ("proceed", "go ahead",
  "run the plan"), or when the user asks to "run the team" or "start the sprint". It runs the
  confirmed team, enforces the limits, forces the final audit and delivers the work the way the
  project profile says.
---

Act as **Sentinel** and **Orchestrator** for the confirmed plan. Follow `${CLAUDE_PLUGIN_ROOT}/skills/plan/references/ladder.md` throughout.

## 1. Before starting

- Confirm there is a plan the user confirmed in this session or in a handoff. If not, run the `plan` skill instead.
- Re-read the profile's Checks, Delivery and Caps.
- Prepare what every brief carries (ladder, Paths): the profile and rules the agent needs, pasted or written to a file in the working folder; the absolute paths of the ladder, of `practices.md` beside it and of `scripts/audit.sh` (the plugin folder, resolved now); and the profile's extra audit checks written to a file, one per line.
- Note the start time; keep a short progress list (task list where available) so the user can follow without reading the details.
- Put the plan's open questions and every point the user raised on the open-points list (ladder, Ready and Done), and keep it current to the end: a point is ticked only when it is done, decided, or set aside by the user.

## 2. Build

- Start each `developer` agent, in the background where possible, with: the plan, its own files (and that it may touch no others), the rules it needs, the reuse list, and the profile's checks to run before reporting.
- Do the Developer duty yourself whenever the plan says so (XS–M, rule 4), under the same rules.
- At L, follow the `orchestrator`'s dispatch list: start what it lists, in its order, and send each finished report back to it to merge; you keep the stall rule and every decision for the user.
- Run independent agents in parallel, never more than the profile's cap at once.

**Stall rule:** when an agent is still running past the profile's stall time (default 10 minutes) or twice its estimate, stop it, tell the user what it finished and what's left, and decide with the user whether to restart it fresh or narrow its task.

**Plan changes:** when an agent reports that the plan doesn't fit (a file it doesn't own, a source that doesn't work, a new question), stop that part and bring it to the user. Never improvise a new direction.

## 3. Check, in parallel

Once the developers report, start together, each fresh and within the cap:

- `tester`: the profile's checks, plus attempts to break the change (at M, also the Visual-checker duty when the work can change what users see);
- `visual-checker` (L, projects with a user interface, when the work can change what users see): before and after;
- `reviewer`: the diff against the plan, the reuse list and the project's rules; at S and M, also its judgment of the audit script's findings.

At XS and S, run the Tester and Visual-checker duties yourself as the ladder says; the Reviewer is never the code's author.

Every check is judged on its whole output (ladder, Whole output): ask the agents for every warning, not a pass or fail alone.

Check each finding before acting on it. Send a confirmed finding to the developer that owns the file; a fix that changes the plan goes to the user first. Re-run only the checks the fix touches.

## 4. Forced final audit

Before anything reaches the user, always:

1. Run `bash <plugin folder>/scripts/audit.sh --base <base-ref> --plan <file listing the planned paths> --extra <file of the profile's extra checks>` in the repository.
2. At L, start the `auditor` now, last, with the script's output, the diff and the plan.
3. Resolve every finding: fix it, or explain to the user why it stands.

Never skip this step, and never deliver while a finding is unexplained.

## 5. Deliver

Deliver only when the open-points list has nothing open; the delivery gate blocks it otherwise. Deliver exactly as the profile's Delivery says (a patch, a branch, or changes left in place). When the profile asks for a commit rehearsal, run the exact commit command against the project's own commit hook in a throwaway copy, without pushing, and fix the message until it passes.

Agents never commit, push or release; the plugin's hook blocks it. The user does.

Summarise for the user: what changed, what was checked and what each check found, anything set aside, and the exact next step for them.

## 6. Close

Run the `log` skill to record the sprint. If the session is getting long, run the `handoff` skill before the next piece of work.
