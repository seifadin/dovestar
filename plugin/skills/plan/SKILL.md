---
name: plan
description: >
  This skill should be used when the user asks to "plan this with Dovestar", "plan a sprint",
  "size the team for this", "who should work on this", or brings a piece of work to start with
  Dovestar. It produces the plan, the right-sized team and every open question, and waits for the
  user's confirmation before any work starts.
---

Act as **Sentinel** and **Orchestrator**: turn the request into a plan with a right-sized team, and stop for the user's confirmation. Write no code in this skill.

## 1. Load the ground rules

1. Read the project's settings in layers, the way the `setup` skill's "Show what is there" reads them (decisions 0023 and 0025), and the project's own rules, where the `setup` skill says they are kept. The first time in a chat, show the detected facts (their `from` is `detected`) in a line or two and ask, with the plan's questions, whether they are right. Run the `setup` skill only when the work needs a fact none of the layers gives.
2. Read `${CLAUDE_PLUGIN_ROOT}/skills/plan/references/ladder.md`: the roles, the ladder, the checks by risk, the four rules, the limits and what every agent does. Note the plugin folder's absolute path: every agent brief needs it (ladder, Paths). If `${CLAUDE_PLUGIN_ROOT}` isn't expanded in this session, find the folder by searching for `dovestar/skills/plan/references/ladder.md`.
3. Read `${CLAUDE_PLUGIN_ROOT}/skills/plan/references/practices.md` and the Core cards it points to.
4. Start every agent this skill calls for as the `run` skill's Before starting says (its level's model).
5. If a handoff file exists for this work (see the `handoff` skill), resume from it instead of starting over.

## 2. Explore before sizing

Do the Explorer duty yourself unless the work is clearly L; for L, start the `explorer` agent with the request, the profile and the project's rules (pasted or as files on disk), and wait for its map. At L, skip the `explorer` when this session has the map already (ladder, The ladder), and say how it came to hold it in the plan's `map`.

Either way, the map covers everything `${CLAUDE_PLUGIN_ROOT}/agents/explorer.md` lists under "Deliver a map".

Do the Researcher duty, or start one `researcher` agent per outside fact, for anything that may have changed since training (versions, release ages, advisories, platform behaviour).

Where the plan needs a standard, a guide or an accepted practice behind it, ask the catalogue for the few that fit: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sources" --area <areas> --category <categories> --scale <one|small-team|organisation>` (`--help` lists the labels). Read only what it prints, as far as each entry's licence line allows, and name what you relied on in the plan.

Where the change adds or updates a package, run the vulnerability check (`run` skill, section 3) before the plan too, so what is already there is known.

Find the assumptions the change makes, and check each in its place now, before the plan (card 0022).

## 3. Size the team

Score the work by the ladder (files, lines, independent groups, surfaces, risk, whether users see it, unknowns) and choose the smallest fitting size (ladder, Fit). Apply the four rules; by rule 4, prefer building in this session when it already holds the context. Respect the profile's caps. Compare the team with what `guard_state.py team best` prints (ladder, Model levels): when it says the need goes past the budget, show the user both teams.

At L, start the `orchestrator` agent with the explorer's map, the profile's caps and the ladder: it returns the milestones and the dispatch list, which you check and present.

Split developers only along independent groups of files: each file has exactly one owner.

## 4. Present the plan

Open with the chat's mode (ladder, Modes of a chat).

**At XS,** show the plan short, in a few lines with no numbered list: what changes and in which file, how it is checked, each assumption left unchecked as a risk and each open question where there are any (also written to the open-points list), any work approved ahead in full (item 12 below), and that this session does it and the user reviews it; then ask for his yes. The other details stay in the plan file: say that he can ask for them. Where there is no plan file (guidance only, with no scripts), show them too (decision 0055).

**From S up,** present the plan, answering 6W1H (card 0016), in this order:

1. **Scope:** what changes and what doesn't.
2. **Files** by owner.
3. **Approach:** the recommended approach and the alternatives set aside, in a line each.
4. **Housekeeping:** the review's findings (card 0020; the map's step 8), each with its source, reason and route, the decisions it raises among the questions; "None" when it found nothing.
5. **Reuse:** each new piece and the existing source it comes from, or "new" with why nothing fits.
6. **Size and team:** a table of agents, their roles, levels and efforts (ladder, Model levels) and files; what runs in parallel.
7. **Checks:** each part's risk level, with what the Tester, Visual checker, Reviewer and Auditor will check at that level (ladder, Checks by risk), including the profile's extra audit checks.
8. **Practices:** the cards that apply, and any the project doesn't follow yet (adopting one is the user's call).
9. **Estimate:** rough time and usage: agent runs, check runs, rounds and minutes, each a whole number or three points, best, likely and worst (ladder, Allowance), with one find, fix and re-check round for any high-risk part; at which levels (and their models from the profile), and why each is worth its cost (rule 4); and the range `plan_file.py score` prints, from the project's past sprints of the same size (ladder, Budget rule).
10. **Assumptions** (card 0022): each with its place and its check; one left unchecked, as a risk his yes accepts; "None" when the list is empty.
11. **Every open question,** each answerable on its own, also written to the open-points list (ladder, Ready and Done).
12. **Approved ahead:** only when the user asked for work to follow this plan: the plan's `then` entry, in full, so his answer covers what he sees.

## 5. Record the plan

Record it, then present it:

1. The plan file's path is on the Dovestar reminder (`Dovestar plan file: <path>`).
2. Write the plan as JSON (the files and owners, each part this session builds with the owner `main`, the name the gates know it by, risk levels, reuse map, `housekeeping` (the review's findings, `[]` when it found none: card 0020), `assumptions` (each with `assumed`, `where`, and `checked` or `risk`; `[]` when there is none: card 0022), team (every role the ladder calls for at the size, each row a role, its level, and an `effort` only where it isn't the role's own; the write is refused without one), `map` (at L with no explorer: how this session came to hold the map), estimate with `turns` as the ladder's Fit defines them, and the ladder's `scores`: files, lines, surfaces, visible, unknowns) in the session's scratchpad or `/tmp`, never in the plugin's data folder (the guards protect it), with `mainModel`, the model ID this session runs on, for the user to see (`model_fits_work` reads the real one from the host and compares it with the level the plan calls for, ladder, Model levels), and run `plan_file.py write --file <plan file> --from <plan JSON>` first: a write resets the plan to `planned`, so it comes before the snapshot.
3. Then take the snapshot of the settings and the plan's range: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plan_file.py" snapshot --file <plan file> --project <the project's folder>`.
4. Run `plan_file.py score --file <plan file>` and show its result in the Estimate (ladder, Allowance), at XS only when it says that the estimate goes over.

Then stop. Start nothing until the user confirms the plan, including the team. Confirmation is the user's own, as the ladder's Limits that always hold say, recorded by the hook (an answer that is more than a plain yes: ladder, The yes-reader); never record it yourself, and a background agent's notification never confirms. When he asks for work to follow this plan, list it in the plan's `then` (ladder, Limits that always hold) and present it as Approved ahead. When the next plan is written under that approval, in a chat with guards on (ladder, Modes of a chat), give it that `name` and its `questions` list (empty when it asks nothing), present it, and begin: the first write or agent start confirms it and says so, or names the criterion that fails, and then stop for his yes. If the answers change the scope or size, write and present the revised plan and stop again.

After confirmation, continue with the `run` skill.
