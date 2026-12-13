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

## Model levels

Every agent runs on a level, never on a named model. The project profile's Models section maps each level to the vendor's current model, read from the vendor's own pages (the `setup` skill's Models step); every agent is started on it as the `run` skill's Before starting says.

| Level | Suits | Used for |
|---|---|---|
| **top** | Demanding reasoning and long-horizon agentic work | No role by default. It costs the most usage, so an agent runs on it only with the human's yes for that use (in the confirmed plan, or when asked) |
| **middle** | Long-running agentic coding and knowledge work | The `reviewer` and the `auditor`; every agent checking a high-risk part |
| **entry** | The best combination of speed and intelligence | The `developer`, `tester`, `explorer`, `orchestrator`, `researcher` and `visual-checker` |
| **lite** | High-volume, latency-sensitive tasks such as classification, extraction and routing | Work that only runs scripts |

Readers place models by `LEVEL_DEFINITIONS` in `scripts/model_levels.py`, written once there. The Suits column is for people: Anthropic's own description of its model at each level, from its models overview (<https://platform.claude.com/docs/en/models/overview>).

The main session runs on whatever the human chose. A profile may move a role to another level (Caps).

## Checks by risk

Card 0015 sets the risk levels and the checks each calls for. Dovestar staffs them so:

| Risk | Staffing |
|---|---|
| **Low** | Whoever holds the Tester role at that size runs the project's checks; the review as the size says |
| **Normal** | Whoever holds the Tester role, and the `reviewer`, as the size says |
| **High** | The `tester` and the `reviewer`, at M and up, at the level Model levels gives; each brief names the high-risk parts |

Checks are grouped: in each round, one agent per role and model level, never one per part. All the parts it checks share one brief, each still checked at its own depth; a few lighter parts left over join a run already going rather than starting their own. Every confirmed finding of a round is fixed before anything is checked again; then the fixes are re-checked (card 0015 says what a re-check covers), each by the role whose finding it answers, and again after each later set of fixes, until a round finds nothing blocking. A fix to a high-risk part also gets card 0015's attempts to get past it and its comparison of old and new behaviour, in the medium the part lives in: by the `tester` where the part can be run or exercised (code, hooks, configuration, settings), by the `reviewer` where it is text agents follow, by both where it is both. Every re-check agent is started fresh, and its brief carries only the fixes, what they touch, the findings they answer and the paths it needs, not the whole change again; a finding the human agrees is minor, which no check of the Done list needs, goes on the open-points list, where the human may set it aside for later work (card 0014), rather than starting a round of its own.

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
- **Caps** (from the profile, else the defaults below): agents running at once, the main session not counted; a fresh agent per task; a role moved to another level; agent runs.
- **Budget rule:** the Agent runs cap (Caps) counts the agent runs the work should take. Before starting a run beyond that count, re-checks included, the Sentinel stops and asks the human, saying what the runs so far found and what the next would cost.
- **Stall rule:** start agents in the background where the product allows, and watch their elapsed time. An agent still running past the stall time (Caps) or twice its estimate is stopped; the Sentinel reports what it finished and what's left, and decides with the human whether to restart it fresh or narrow its task.
- **Paths:** agents may not see the plugin's folder variable or the project's documents. Every brief answers 6W1H (card 0016) and carries what the agent needs: the relevant parts of the profile and rules (pasted, or as files on disk), each part's risk level, and absolute paths to this ladder, to `scripts/audit.sh` and to the practices (`practices.md`).
- **Self-contained projects** (card 0007). Dovestar works inside one project at a time; what it learns is shared only as a generic practice card, after the human confirms.
- **One source for everything** (card 0009). The plan names what already covers the work before proposing anything new.

## Defaults

Each adjustable setting's default, written here once; a project changes it in its profile, and the `settings` skill shows both.

| Setting | Default | Changed in the profile's |
|---|---|---|
| Agents running at once | 3 | Caps |
| Stall time | 10 minutes | Caps |
| Agent runs | the number in the confirmed plan's Estimate, re-check runs included; with no number there, the agent runs the plan's team lists plus one re-check run for each checking role in it | Caps |
| Level of each role | as Model levels says | Caps |
| Models for each level | none: read by the `setup` skill's Models step | Models |
| Practices library | Dovestar's own, as `practices.md` says | Practices |
| Models read again after | about a month, unless the vendor's notice period is shorter | Models |
| Sprint log | at the end of the profile | Sprint log |
| Delivery tools and commands | the plugin's own list (README, Hooks); none added | Delivery tools, Delivery commands |
| Accepted warnings, extra audit checks | none | their own sections |

## Every agent

Every agent file points here, and every agent:

- reads its brief first, then this ladder's "Limits that always hold" and the Core cards in `practices/` beside it; if something it needs is missing from the brief, it reports that instead of guessing;
- uses Bash for read-only commands only (searching, reading git history and diffs, running checks and the audit script) when its role writes or changes no code;
- flags every uncertainty and never guesses; it reports back instead of improvising outside its task;
- keeps its report short: what it did, what it found, what's open.
