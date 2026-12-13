# The Dovestar team: roles, ladder and rules

How a Dovestar team is made: its roles, sizes, staffing and hooks. The principles are the Core practice cards, bundled in `practices/` beside this file (`practices.md` explains them); "card NNNN" below points to one. Each rule is whole in one place (card 0009): this file points to the cards, and every skill and agent points here (decision 0015 in Dovestar's repository).

## The nine roles

Every role is a duty done on every piece of work, however small. Scaling changes how many agents share the roles, never which roles are covered. Only the main session can start agents, so whatever starts or stops an agent stays with it.

| Role | Duty | Done by |
|---|---|---|
| **Sentinel** | Takes the request; keeps the human's decisions with the human; starts and stops every agent and applies the stall rule; writes the handoff. Writes no code | The main session, always |
| **Orchestrator** | Sizes the team; sets the milestones; writes each agent's brief and files; merges the agents' reports into one result. Writes no code | The main session (XS–M); the `orchestrator` agent at L, which returns a dispatch list that the main session carries out |
| **Explorer** | Maps what the change touches, proposes the approaches with their trade-offs, finds what to reuse and every question for the human. Writes no code | The main session (XS–M); the `explorer` agent (L) |
| **Researcher** | Checks outside facts with sources: versions and their age, advisories, platform behaviour | The main session, or one `researcher` agent per open question |
| **Developer** | Writes the code for files it alone owns, its docs and built files | The main session (XS–M, rule 4); `developer` agents, one per independent group of files, when rule 4 allows |
| **Tester** | Runs the project's checks and tries to break the change. Changes no code | The main session (XS–S); the `tester` agent (M–L) |
| **Visual checker** | Compares what the user sees before and after (only for projects with a user interface). Changes no code | The `tester` (M); the `visual-checker` agent (L) |
| **Reviewer** | Independent review against the plan and the project's rules, including design and interfaces: boundaries, names, what each part exposes. Never the change's author; changes no code | The human (XS); a fresh `reviewer` agent from S upward |
| **Auditor** | Forced final check for shortcuts before anything reaches the human, always last. Changes no code | `scripts/audit.sh` always; the `reviewer` judges its findings at S and M; the `auditor` agent at L |

## The ladder

Score the work first:

- **Files** it touches;
- **Independent groups** of files, sharing no file;
- **Surfaces** (for example front end, back end, workers, docs);
- **Risk**: each part's level (card 0015), and whether users can see the change;
- **Unknowns**: facts to look up, decisions for the human.

Then pick the smallest size that fits. "Sessions" counts the main session plus the agents it starts over the whole piece of work (not all at once).

| Size | When | Sessions | Staffing |
|---|---|---|---|
| **XS** | A typo, or a one-line change to docs or comments; Low risk only, no unknowns | 1 | The main session wears every role but Reviewer and Auditor, and runs the audit script; the human reviews and judges its findings |
| **S** | One surface, a few files, no visible change and no high-risk part | 2 | The main session: every role but Reviewer and Auditor, and runs the audit script. A fresh `reviewer`: the review, and its judgment of the audit findings |
| **M** | Several files or two surfaces, a visible change, or a high-risk part | 3–4 | The main session: Sentinel, Orchestrator, Explorer, Researcher, and Developer when it holds the context (rule 4), otherwise a `developer`; the `tester`, also doing the Visual-checker duty when the work can change what users see; the `reviewer`, also judging the audit findings |
| **L** | Many files, several surfaces, unknowns or decisions | 6–9+ | The main session (Sentinel); the `explorer` first; a `researcher` per question; the `orchestrator` for milestones and dispatch; 1–3 `developer`s; then the `tester`, the `visual-checker` when the work can change what users see, and the `reviewer` together; the `auditor` last, after the fixes |

A separate **stream** (work sharing no file with the current work) gets its own chain, sized by the same ladder.

Roles may repeat: one `developer` for each independent group of files, one `researcher` for each open question. Repeats count toward the cap on agents running at once.

## Checks by risk

Card 0015 sets the risk levels and the checks each calls for. Dovestar staffs them so:

| Risk | Staffing |
|---|---|
| **Low** | Whoever holds the Tester role at that size runs the project's checks; the review as the size says |
| **Normal** | Whoever holds the Tester role, and the `reviewer`, as the size says |
| **High** | The `tester` and the `reviewer`, at M and up; every agent checking a high-risk part runs on the strongest model available (card 0015), and each brief names the high-risk parts |

Card 0015's re-checks after fixes are staffed the same way; any agent for them is started fresh.

## The four rules

1. **Independence** (card 0004). From S upward the Reviewer and Auditor roles go to fresh agents; at XS the audit script and the human cover them.
2. **Scripts for mechanical duties.** What a script can check (skipped tests, stubs, debug leftovers, secrets, files outside the plan, the project's own extra patterns) runs as `scripts/audit.sh`, every time. Agents are for judgment.
3. **Split only for a reason:** parallel work saves real time; independence is required; or one agent's context would grow too large, in which case write a handoff and continue fresh. Otherwise keep roles merged; merged is cheaper.
4. **Cost before speed.** Every new agent starts cold and rebuilds the context it needs. Split work across agents only when the time saved is worth that cost; the session that already holds the context builds, unless the work is too large for one session. Estimate usage in the plan, so the human weighs it.

## Limits that always hold

These hold on every request, not only inside a plan: the plugin's reminder hook repeats the first three with each message.

- **Scope line** (card 0013).
- **Ready and Done** (card 0014). The checklists are the profile's Ready and Done sections; the open-points list is one file per chat in the plugin's data folder, and the delivery gate blocks handing work over while it has open points.
- **Whole output** (card 0012). A project's accepted warnings go in its profile's Accepted warnings section.
- **Handoff when the context isn't needed.** Propose a fresh session only when the current one's context isn't needed for the next work, and say why either way.
- **Nothing starts without the human's confirmation** of the plan, team included.
- **Every question for the human is asked in the plan**, before work starts.
- **Agents never commit, push or release** (card 0006). The plugin's release guard blocks it; delivery follows the profile.
- **One owner per file.** Two parts needing one file are one part. A developer that finds it needs another's file stops and reports.
- **Caps** (from the profile; defaults): at most 3 agents running at once, the main session not counted; a fresh agent per task; small models only for running scripts.
- **Stall rule:** start agents in the background where the product allows, and watch their elapsed time. An agent still running past the profile's stall time (default 10 minutes) or twice its estimate is stopped; the Sentinel reports what it finished and what's left, and decides with the human whether to restart it fresh or narrow its task.
- **Paths:** agents may not see the plugin's folder variable or the project's documents. Every brief answers 6W1H (card 0016) and carries what the agent needs: the relevant parts of the profile and rules (pasted, or as files on disk), each part's risk level, and absolute paths to this ladder, to `scripts/audit.sh` and to the practices (`practices.md`).
- **Self-contained projects** (card 0007). Dovestar works inside one project at a time; what it learns is shared only as a generic practice card, after the human confirms.
- **One source for everything** (card 0009). The plan names what already covers the work before proposing anything new.

## Every agent

Every agent file points here, and every agent:

- reads its brief first, then this ladder's "Limits that always hold" and the Core cards in `practices/` beside it; if something it needs is missing from the brief, it reports that instead of guessing;
- uses Bash for read-only commands only (searching, reading git history and diffs, running checks and the audit script) when its role writes or changes no code;
- flags every uncertainty and never guesses; it reports back instead of improvising outside its task;
- keeps its report short: what it did, what it found, what's open.
