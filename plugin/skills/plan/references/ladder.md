# The Dovestar team: roles, ladder and rules

How a Dovestar team is made: its roles, sizes, staffing and hooks. The principles are the Core practice cards, bundled in `practices/` beside this file (`practices.md` explains them); "card NNNN" below points to one. Each rule is whole in one place (card 0009): this file points to the cards, and every skill and agent points here (decision 0015 in Dovestar's repository).

## The nine roles

Every role is a duty done on every piece of work, however small. Scaling changes how many agents share the roles, never which roles are covered. Only the main session can start agents, so whatever starts or stops an agent stays with it.

| Role | Duty | Done by |
|---|---|---|
| **Sentinel** | Takes the request; keeps the human's decisions with the human; starts and stops every agent and applies the stall rule; writes the handoff. Writes no code | The main session, always |
| **Orchestrator** | Sizes the team; sets the milestones; writes each agent's brief and files; merges the agents' reports into one result. Writes no code | The main session (XS–M); the `orchestrator` agent at L, which returns a dispatch list that the main session carries out |
| **Explorer** | Maps what the change touches, proposes the approaches with their trade-offs, finds what to reuse and every question for the human. Writes no code | The main session (XS–M, and L when it already holds a map of the work); otherwise the `explorer` agent (L) |
| **Researcher** | Checks outside facts with sources: versions and their age, advisories, platform behaviour | The main session, or one `researcher` agent per open question |
| **Developer** | Writes the code for files it alone owns, its docs and built files | The main session (XS–M, rule 4); `developer` agents, one per independent group of files, when rule 4 allows |
| **Tester** | Runs the project's checks and tries to break the change. Changes no code | The main session (XS–S); the `tester` agent (M–L) |
| **Visual checker** | Compares what the user sees before and after (only for projects with a user interface). Changes no code | The `tester` (M); the `visual-checker` agent (L) |
| **Reviewer** | Independent review against the plan and the project's rules, including design and interfaces: boundaries, names, what each part exposes. Never the change's author; changes no code | The human (XS); a fresh `reviewer` agent from S upward |
| **Auditor** | Forced final check for shortcuts before anything reaches the human, always last. Changes no code | `scripts/audit.sh` always (the delivery guards run it too); the `reviewer` judges its findings at S and M; the `auditor` agent at L |

## The ladder

Score the work first:

- **Files** it touches, and the **lines** it changes;
- **Independent groups** of files, sharing no file;
- **Surfaces** (for example front end, back end, workers, docs);
- **Risk**: each part's level (card 0015), and whether users can see the change;
- **Unknowns**: facts still to look up, and decisions the human hasn't made yet (one already answered no longer counts).

Then pick the smallest size that fits: every piece of work, a small follow-up included, is scored and sized before it starts, and no size is assumed. "Sessions" counts the main session plus the agents it starts over the whole piece of work (not all at once).

| Size | When | Sessions | Staffing |
|---|---|---|---|
| **XS** | A typo or a tiny change within its Fit row; Low risk only, no unknowns | 1 | The main session wears every role but Reviewer and Auditor, and runs the audit script; the human reviews and judges its findings |
| **S** | One surface, a few files, no visible change and no high-risk part | 2 | The main session: every role but Reviewer and Auditor, and runs the audit script. A fresh `reviewer`: the review, and its judgment of the audit findings |
| **M** | Several files or two surfaces, a visible change, or a high-risk part | 3–4 | The main session: Sentinel, Orchestrator, Explorer, Researcher, and Developer when it holds the context (rule 4), otherwise a `developer`; the `tester`, also doing the Visual-checker duty when the work can change what users see; the `reviewer`, also judging the audit findings |
| **L** | Many files, several surfaces, unknowns or decisions | 6–9+ | The main session (Sentinel); the `explorer` first, unless the main session holds the map already: it then does the Explorer duty, and the plan says so; a `researcher` per question; the `orchestrator` for milestones and dispatch; 1–3 `developer`s; then the `tester`, the `visual-checker` when the work can change what users see, and the `reviewer` together; the `auditor` last, after the fixes |

### Fit

The numbers behind each row: a size fits when the work stays within its limits in every column (risk is the highest part's). The plan carries the scores (`scores`: files, lines, surfaces, visible, unknowns) and a turns estimate (`estimate.turns`: the main session's model responses, each counted once however many tool calls it makes); the files it scores are at least the files its parts name outright; `plan_file.py write` refuses a plan whose size isn't the smallest row that holds them, and `plan_file.py fit` prints that row.

<!-- BEGIN generated: fit (from plugin/scripts/defaults.json) -->

| Size | Files | Lines | Surfaces | Highest risk | Visible change | Unknowns |
|---|---|---|---|---|---|---|
| XS | up to 1 | up to 10 | up to 1 | low | no | none |
| S | up to 5 | up to 200 | up to 1 | normal | no | none |
| M | up to 15 | up to 400 | up to 2 | high | yes | none |
| L | any | any | any | high | yes | any |

Generated by scripts/records.js from plugin/scripts/defaults.json: never edit by hand.

<!-- END generated: fit -->

A plan ends at delivery: the hand-over marks it `delivered` (the delivery hook), and the next write or agent start waits for a new plan, which starts its own agent and check-run counts once confirmed. A write to a file outside the confirmed plan joins the writer's part while the plan keeps its size; when it would move the plan up a row, the ready gate stops it, and the plan is written again at the new size for the human's yes (the scope is his).

A separate **stream** (work sharing no file with the current work) gets its own chain, sized by the same ladder.

Roles may repeat: one `developer` for each independent group of files, one `researcher` for each open question. Repeats count toward the cap on agents running at once.

## Model levels

Every agent runs on a level, never on a named model, and at an effort. Each level's model is built in (`scripts/models.json`, read from the vendor's own pages by the `setup` skill's Models step and refreshed with each release), unless the project's overrides file names others; every agent is started on it as the `run` skill's Before starting says.

| Level | Suits | Used for |
|---|---|---|
| **top** | Demanding reasoning and long-horizon agentic work | No role by default. It costs the most usage, so an agent runs on it only with the human's yes for that use (in the confirmed plan, or when asked) |
| **middle** | Long-running agentic coding and knowledge work | The `reviewer` and the `auditor`; every agent checking a high-risk part |
| **entry** | The best combination of speed and intelligence | The `developer`, `tester`, `explorer`, `orchestrator`, `researcher` and `visual-checker` |
| **lite** | High-volume, latency-sensitive tasks such as classification, extraction and routing | Work that only runs scripts |

Readers place models by `LEVEL_DEFINITIONS` in `scripts/model_levels.py`, written once there. The Suits column is for people: Anthropic's own description of its model at each level, from its models overview (<https://platform.claude.com/docs/en/models/overview>).

The main session runs on whatever the human chose, and the plan says which (`mainModel`). Its level fits the work when it is middle for size M or L or any high-risk part, and entry otherwise; top only on the human's yes. When a new plan is written, `model_fits_work` (shell stage, card 0015) notes a session above or below that level, so the human can start the work on the right model: a switch mid-chat re-reads the whole conversation without the cache. A profile may move a role to another level (Caps).

**Effort** (decision 0032): an agent that checks high-risk parts (`tester`, `visual-checker`, `reviewer`, `auditor`) runs at `high` (where a role has agents on several levels, the ones on the highest do), every other agent at its model's own default, none above the highest effort allowed, and none at an effort that would move its model off its level (the model's default then, or the nearest that keeps it); the plan's `team` may give an agent another (`effort`), and the Caps a role another. A level belongs to a model at an effort: an effort moves it only where the vendor's own page compares the two models, by one step at most and never to top. `agent_level` (agent-start stage) holds each agent to its level and its effort; the model and effort a session runs on are read from the host, never from what a model says of itself.

**Budget** (decision 0033): `python3 <plugin folder>/scripts/guard_state.py team need --file <the reminder's state file> --plan <plan JSON> --project <folder>` prints the team this ladder calls for, and `team best` the strongest one within the budget: the Caps, the levels that are allowed and offered, and what is left of the usage window as learned from past limits. It goes above the need only where a level may not be used, never to top, and doesn't put an independent review or a check of a high-risk part below middle; what the human set in the Caps stays, unless that level may not be used (then the nearest that may). `team_fits_budget` (shell stage) notes a plan that goes past the budget or uses a level it may not; the human decides. What the Caps set is judged at once; what is learned says nothing until five observations.

## Checks by risk

Card 0015 sets the risk levels and the checks each calls for. Which commands run depends on what changed: while building and in each fix round, only the commands `check_selector.py` prints for the changed files (it reads the profile's Checks by path); the full set of the profile's Checks runs once, at delivery, in the fresh-clone rehearsal. Developers and testers never run the full set before that. Dovestar staffs the checks so:

| Risk | Staffing |
|---|---|
| **Low** | Whoever holds the Tester role at that size runs the project's checks; the review as the size says |
| **Normal** | Whoever holds the Tester role, and the `reviewer`, as the size says |
| **High** | The `tester` and the `reviewer`, at M and up, at the level Model levels gives; each brief names the high-risk parts |

Checks are grouped: in each round, one agent per role and model level, never one per part. All the parts it checks share one brief, each still checked at its own depth; a few lighter parts left over join a run already going rather than starting their own. Every confirmed finding of a round is fixed before anything is checked again; then the fixes are re-checked (card 0015 says what a re-check covers), each by the role whose finding it answers, and again after each later set of fixes, until a round finds nothing blocking. A fix to a high-risk part also gets card 0015's attempts to get past it and its comparison of old and new behaviour, in the medium the part lives in: by the `tester` where the part can be run or exercised (code, hooks, configuration, settings), by the `reviewer` where it is text agents follow, by both where it is both. Every re-check agent is started fresh, and its brief carries only the fixes, what they touch, the findings they answer and the paths it needs, not the whole change again; a finding the human agrees is minor, which no check of the Done list needs, goes on the open-points list, where the human may set it aside for later work (card 0014), rather than starting a round of its own.

## The four rules

1. **Independence** (card 0004). From S upward the Reviewer and Auditor roles go to fresh agents; at XS the audit script and the human cover them. Enforced by `review_after_last_edit` (delivery stage) and `read_only_roles` (shell stage).
2. **Scripts for mechanical duties.** What a script can check (skipped tests, stubs, debug leftovers, secrets, files outside the plan, the project's own extra patterns) runs as `scripts/audit.sh`, every time. Agents are for judgment.
3. **Split only for a reason:** parallel work saves real time; independence is required; or one agent's context would grow too large, in which case write a handoff and continue fresh. Otherwise keep roles merged; merged is cheaper.
4. **Cost before speed.** Every new agent starts cold and rebuilds the context it needs. Split work across agents only when the time saved is worth that cost; the session that already holds the context builds, unless the work is too large for one session. Estimate usage in the plan, so the human weighs it.

## Limits that always hold

These hold on every request once the guards run (Guards, Modes of a chat), not only inside a plan: the plugin's reminder hook repeats the first three with each message.

- **Scope line** (card 0013), three lines. The reminder hook (`working_reminder`, prompt stage) repeats it.
- **Ready and Done** (card 0014). The checklists are card 0014's conditions plus what the project's own rules add. The ready gates (`readyChecks` in `defaults.json`: write, shell and agent-start stages) and `done_gate` (delivery stage) run those conditions from the card itself, through `conditions.py` (decision 0045; when each blocks: Guards, Modes). The open-points list is one file per chat in the plugin's data folder: `- [ ] Question: …` waits on the human, `- [ ] Task: …` is work to do, `- [ ] Later: …` is one he himself put off (it holds nothing up; decision 0058), and a point with neither mark counts as a question. `misses_logged` (delivery) stops a hand-over without the sprint's Misses entry (in the chat's state, shown when the sprint is logged).
- **Whole output** (card 0012). A project's accepted warnings go in its profile's Accepted warnings section. Enforced by `pipes_hide_output` (shell stage) and `accepted_warnings_listed` (after-check stage).
- **Hand-over is through a tool.** The delivery guards fire on a tool or command that hands work over (the profile's Delivery tools and commands, else the plugin's own list). A final reply fires nothing, so a profile delivers through a tool; no hook stops every reply, since that would block questions to the human too.
- **Handoff when the context isn't needed.** Propose a fresh session only when the current one's context isn't needed for the next work, and say why either way. Before a new plan is written, `handoff_before_new_work` (shell stage, card 0019) weighs going on here against a handoff, using this session's token usage, the vendor's prices, the context window and the turns estimate, never a fixed number; when a handoff is cheaper it asks the human, with the figures. Where any of these can't be read, it says nothing: a guess would be a false alarm (card 0021).
- **Nothing starts without the human's confirmation** of the plan, team included. The plan is confirmed only by the human's own message, a bare yes as Guards, The y/N question says, or a bare go-ahead word (`goAhead` in `defaults.json`), recorded by the hook (`record_confirmation`, prompt stage); by his own words in any other form, once a separate reader finds a clear approval in them (The yes-reader, below); or by the approval he gave ahead with the plan before it (that plan's `then` list: a name, the largest size, the worst case and the files), when every criterion of decision 0029 holds: the ready gates check them, say so, and name any that fails. His bare no takes an approval ahead back; a plan started on one approves nothing ahead of its own and writes only inside the files approved (decision 0029 says what the gates see). The ready gates (`readyChecks` in `defaults.json`) deny writes, the command lines that write project files, and agent starts until then, with no question (`denyFromStart`), except the read-only roles (`readOnlyRoles` in `defaults.json`), which start without asking. Writes to the profile, by `setup` or `settings`, ask the human y/N.
- **The yes-reader** (decision 0047). When his answer to a plan is more than a plain yes and reads like one, the main session doesn't judge it: it runs `plan_file.py reading --file <plan file>`, starts the `yes-reader` agent (as `dovestar:yes-reader`), on the entry level, with exactly what that prints as its brief, and goes by what the hooks then say. It is no role of the team and counts as no agent run. When the script gives a reason instead, or the plan stays planned after the verdict, tell him how you understood him and ask one short question, never for a bare yes. When his message plainly asks, changes or doubts something, answer that first: a reader isn't needed to hold work back.
- **Every question for the human is asked in the plan**, before work starts.
- **Agents never commit, push or release** (card 0006). `release_guard` (shell stage) blocks it, with no y/N override; delivery follows the profile.
- **One owner per file.** Two parts needing one file are one part. A developer that finds it needs another's file stops and reports. Enforced by `one_owner_per_file` (write stage), which finds a developer's part from the `Owner: <name>` line every developer brief carries.
- **Caps** (from the profile, else the defaults below): agents running at once, the main session not counted; a fresh agent per task; a role moved to another level; agent runs. `agent_level` (agent-start stage) holds each agent to its level.
- **Budget rule:** the plan's estimate forecasts the agent runs, check runs and rounds the work should take; the top of its range caps them (Allowance), or the confirmed worst case where that is higher. Inside the range the work goes on with no question; a run past the estimate gets a note. Past the top, the guard asks the human once for the plan, showing all three counts, since it spends his usage; the message that shows its question adds what the runs so far found and what the next would cost. After his yes, which covers all three counts for the rest of the plan, later runs past the top get a note. Asking only at that line keeps each question worth reading. A read-only role's own check runs (`readOnlyRoles` in `defaults.json`) are its work: they are counted apart (`roleRuns`) and not held to the range. So is the delivery rehearsal: a line run in its fresh clone while the plan is delivering is one delivery step (`rehearsalRuns`), however many checks it runs; any doubtful line is counted. A command that takes one file per run (`{file}`) counts once per line. A check that already passed on the same working tree is not run again, and neither is a file it named (`repeat_run_reused`, denied with no question): its result stands, as a test cache reuses a result whose inputs haven't changed. Enforced by `agent_budget` (agent-start stage) and `check_run_budget` (shell stage).
- **Stall rule:** start agents in the background where the product allows, and watch their elapsed time. An agent still running past the stall time for the plan's size (Caps), or twice its estimate when that is longer, is stopped; the Sentinel reports what it finished and what's left, and decides with the human whether to restart it fresh or narrow its task.
- **Paths:** agents may not see the plugin's folder variable or the project's documents. Every brief answers 6W1H (card 0016) and carries what the agent needs: the relevant parts of the profile and rules (pasted, or as files on disk), each part's risk level, and absolute paths to this ladder, to `scripts/audit.sh` and to the practices (`practices.md`). Enforced by `brief_6w1h` (agent-start stage).
- **Self-contained projects** (card 0007). Dovestar works inside one project at a time; what it learns is shared only as a generic practice card, after the human confirms. Enforced by `projects_self_contained` (delivery stage).
- **One source for everything** (card 0009). The plan names what already covers the work before proposing anything new; `reuse_map_followed` (delivery stage) checks the diff against the plan's reuse map.

## Guards

Mechanical safeguards replace recall wherever a check can do the job (card 0017). Each card's Enforced-by lines name its checks, their stage and mode; `plugin/scripts/guards.json` (generated) lists them all, and one hook per stage runs only that stage's guards: session-start, prompt, write, agent-start, shell, after-check, tool-batch, agent-stop, delivery, compaction, config-change, turn-failed. Where no check can, the rule stays text, and its card says so.

- **Plan file and state:** one plan file and one state file per chat hold the plan, the profile's machine-read sections and the counts the guards read. Skills use them only through `plan_file.py` and `guard_state.py`.
- **Modes:** boundaries are set up front and enforced, and the human is asked rarely, as Anthropic advises against approval fatigue (decisions 0024 and 0025). Three tiers:
  - **deny:** the call is stopped with no question, and Claude fixes it itself: the checks that can't be overridden, and those in `denyFromStart` in `defaults.json` (writing a secret, starting before the plan's yes, loosening a guard, an incomplete brief, a hand-over without its review, and every other check whose card says block and that isn't among the questions below);
  - **block:** the human is asked y/N, since the answer is his (`blockFromStart`): handing work over, writing the handoff document, or calling a tool that may send something out, while a point is open (`done_gate`); the budget past the top of the plan's range, `agent_budget` and `check_run_budget`, once per plan; new work that would cost less in a fresh session (`handoff_before_new_work`); a serious vulnerability that the change adds, or the check for them turned off since his yes to the plan (`vulnerabilities_checked`); and a script that only running it could clear, where the guards' own records are concerned (`guard_data_protected_shell`, decision 0046);
  - **warn:** the guards whose card says warn; Claude gets its message and acts on it.

  At the tool-batch and config-change stages nobody can answer a question, so a guard set to block there stops the turn, or the settings' reload, with its reason. A guard does what its card's "Enforced by" mode says (a test holds the two together); an overrides line, only at the owner's request, sets it to deny, block or warn (warn for some sprints, after which the `log` skill asks the owner, gate by gate, whether to switch it).
- **The y/N question:** a blocking guard asks the human through the hook (card 0017); only his next message answers it. A bare yes lets the call through once: a word of the `yes` list in `defaults.json`, alone or with only `courtesyWords` and plain punctuation around it (no question mark); any other message, a bare no (the `no` list) included, clears the question and means no. Two yeses cover more than one call (decision 0034): one past the top covers the plan's whole budget, and one to `done_gate` covers the same tool, or the handoff document, until his next message, while no new point is open (a command, a merge or a deletion is agreed to once). One about a script counts only while its text stays as it was read. None reaches another plan or a rewrite, and the question says what a yes covers. **Ask once:** where a guard will ask, make the call and show its question exactly as written, with your reasons and everything else that waits on him in the same message; never ask in your own words first. A message that carries one of the `notificationMarkers` in `defaults.json` at the start of any of its lines is a background agent's notification, not his: it answers, clears, confirms and expires nothing (so a line of his own that starts with a marker leaves an earlier pass in force for that message). The same bare yes, or a bare go-ahead word (`goAhead`), confirms a planned plan, when no question is pending or the pending one is a ready gate's (`readyChecks`); a go-ahead word answers no y/N question. A pass expires at his next message. `release_guard` never asks.
- **Self-integrity:** the guards check themselves at session start, and again only when the plugin, its guards or Claude Code change (card 0018). The checks that stop work when a field they need is missing are those registered as fail-closed in `plugin/scripts/checks/__init__.py`; the others warn and go on.
- **Modes of a chat:** *quiet*, where the hooks run and nobody asked for Dovestar yet (decision 0051): only the guards' own records are protected, and nothing is said. The `plan`, `run` and `handoff` skills, an agent of Dovestar's or a plan being written start the guards for the rest of the chat; the user's `guards on`, sent alone, or his yes to the one question asked at the first edit or push, starts them for the project; a project with an overrides file, or `DOVESTAR_GUARDS=always` in the environment, has them on always, and a call that names that file's folder and may write starts them first; one that only reads or looks for it doesn't (decision 0053). His no is kept for the project, and each new chat there says once that they are off. *Guards on*, once they started: one line with a 🛡️ tells the user so, then and at each later start of the chat (decision 0054; the hook gives the line, you show it once, above everything else), and every message then brings the Dovestar reminder, as does the call that starts them in the middle of a chat. *Guidance only*, where the host doesn't run the plugin's hooks (a plain browser chat loads the skills alone; a cloud thread of a Project may too): no reminder comes even after Dovestar is asked for, `plan_file.py write` warns that no hook has run, and nothing is enforced. The plan's first line says which mode the chat is in; in guidance only it adds that the limits are followed by hand. There, every plan waits for a bare yes or go-ahead word in a message he sends after that plan was shown to him; nothing starts on an approval given ahead, and `confirmed` is never written into a plan file. Where the plugin's scripts can't run either, the Dovestar server's tools do their part (`size_work`, `check_plan`, `read_rules`; decision 0031). When those tools aren't in the chat, tell the human once that he can connect the server on the plugin's Connectors tab (decision 0035), and go on without it. With guards on, the scripts do this work: the server's tools may be listed there too, and are not called.
- **Hook time:** logged per stage; `hook_time_share` (after-check stage) flags it against the share in `defaults.json` (decision 12). No fixed number is in the code. A stage reads the command line once, however many of its checks ask for it, and the project's detected facts once.

## Deviations by rule

Special cases are decided by written rules, each with its source, and the decision is recorded as a done line on the open-points list: `- [x] Rule (<the rule>): <what was decided>, because <reason>`, so the human sees it and a handoff carries it (decision 0027). The human is asked only about what is his to decide: the scope, an entry in an allow-list, anything that can't be undone, and a change to a rule. Every question Dovestar asks, and who decides it:

| Case | Decided by | How |
|---|---|---|
| Whether the guards run in a project where nobody asked for Dovestar | the human | asked once, at the first edit or push (decision 0051); a no is kept for the project |
| The plan, its team and its size | the human | his bare yes or go-ahead word (`record_confirmation`), or his approval ahead within its limits (decision 0029) |
| A write that would move the plan up a size | the human (scope) | denied (`ready_gate`); the plan is rewritten at the new size for his yes |
| A write to a file outside the plan that keeps its size | rule (card 0016, one owner per file) | the file joins the writer's part, with a note |
| Work past the top of the plan's range | the human (it spends his usage) | asked once per plan, for all three counts (`agent_budget`, `check_run_budget`) |
| A run past the plan's own estimate, inside the range | rule (reference class, decision 0026) | a note |
| Handing work over, writing the handoff document, or a tool that may send something out, while a point is open | the human | asked (`done_gate`) |
| A plan whose team lacks a role the ladder calls for, or a hand-over before each role of the team has finished | rule (card 0014) | denied, with no question |
| New work that would cost less in a fresh session (card 0019, with the figures) | the human, who knows whether it needs this conversation | asked (`handoff_before_new_work`) |
| A secret, a start before the yes, a loosened guard, an incomplete brief, a plan without its housekeeping review or its assumptions | rule (cards 0005, 0014, 0002, 0016, 0020, 0022) | denied, with no question: Claude fixes it |
| A script the data guard can't clear by reading it (decision 0046) | the human | asked (`guard_data_protected_shell`) |
| A serious known vulnerability that the change itself adds, or the check turned off since the plan's yes (card 0023) | the human, who accepts the risk | asked (`vulnerabilities_checked`); one that was there before is reported |
| A commit, a push or a release | the human (can't be undone) | never done by an agent (`release_guard`) |
| A warning a check prints that the profile doesn't accept | the human (an allow-list entry) | reported; accepting it is an entry in the profile's Accepted warnings |
| A minor finding no check of the Done list needs | rule (card 0014) | set on the open-points list for later work |
| A housekeeping finding the change doesn't need | rule (card 0020) | to the backlog: the project's own, where its rules name one, else the open-points list, set aside for later work |
| An assumption that can't be checked where it must hold | the human | shown in the plan as a risk, which his yes accepts (card 0022) |
| A gap between the project's own pattern and the standard | the human (a rule change) | raised as a decision in the plan (card 0020) |
| A new or changed card, rule or guard mode | the human (a rule change) | proposed; written only after his yes |

A case no rule covers is the human's: it goes on the open-points list as a question, and the rule that answers it is proposed with it.

## Defaults

Each adjustable setting's default, written here once; a project changes it in its profile, and the `settings` skill shows both.

<!-- BEGIN generated: defaults (from plugin/scripts/defaults.json) -->

| Setting | Default | Changed in the profile's |
|---|---|---|
| Agents running at once | 3 | Caps |
| Stall time | by size: 10 minutes at XS and S, 20 at M, 45 at L; or twice the agent's estimate when that is longer | Caps |
| Agent runs | the number in the confirmed plan's Estimate, re-check runs included; with no number there, the agent runs the plan's team lists plus one re-check run for each checking role in it | Caps |
| Level of each role | as Model levels says | Caps |
| Effort of each role | `high` for an agent that checks high-risk parts, else its model's default | Caps |
| Budget, and the levels and effort allowed | read from the host and from use (`limits.py`); none until enough was seen | Caps |
| Models for each level | built in (models.json, read from the vendor's pages and refreshed with each release) | Models, only where they differ |
| A practices library of the project's own | none: every card comes with the plugin, as `practices.md` says | Practices |
| Models read again after | about a month, unless the vendor's notice period is shorter | Models |
| Vulnerability check | on: when a change touches a lock file, all its public packages are looked up at OSV.dev and npm (card 0023) | Caps |
| Pushes off in programs | on in Copilot, Gemini CLI and Grok Build's terminal tool; off in Codex and Grok Build's desktop app until it is turned on; not there in Antigravity. Claude Code has it always | Caps |
| Checks, and the checks for each path | detected from the project's own files (setup skill, layer 2) | Checks, Checks by path |
| Delivery | a patch the user applies, rehearsed in a fresh clone with the project's own hooks; the user commits and pushes | Delivery |
| Sprint log | a `Dovestar-Sprint:` trailer in the release commit, counts only (size, agent runs, check runs, rounds, minutes); the misses shown in the chat, never saved; read back with git log | (not changeable: a commit trailer) |
| Delivery tools and commands | the plugin's own list (the plugin README's Hooks row); none added | Delivery tools, Delivery commands |
| Accepted warnings, extra audit checks | none | their own sections |

Generated by scripts/records.js from plugin/scripts/defaults.json: never edit by hand.

<!-- END generated: defaults -->

### Allowance

What a change of each size may use: agent runs, check runs, re-check rounds and minutes, as a range read from the project's own past sprints of that size (decision 0026). This is reference class forecasting, the outside view: the plan is judged against what similar past work actually took, not only against its own forecast (Kahneman and Lovallo; Flyvbjerg, whose first step is a class broad enough to be statistically meaningful and narrow enough to be comparable). The class is the project's sprints of the same size, read from the `Dovestar-Sprint:` trailers of its commits; with at least `referenceClass.minimum` of them (`defaults.json`), the range is their median (P50, what such a sprint usually takes) to their 90th percentile (P90, what nine in ten stayed within), by the nearest-rank method; with fewer, the built-in row below is the top. `plan_file.py snapshot` reads the range once, when the plan is recorded; `plan_file.py score` prints it with the plan's Estimate. A high-risk part already raises the size, so size alone sets the class.

A plan's estimate may give each count as three points, best, likely and worst: `plan_file.py score` prints the PERT mean, (best + 4 × likely + worst) / 6, and the worst case is what the human confirms. A high-risk part's find, fix and re-check loop is planned in: at least one round. The range is checked before each costly action (an agent start, a check command) by `agent_budget` and `check_run_budget`: past its top, the guard asks the human once (y/N, card 0017); inside it, nothing is asked.

<!-- BEGIN generated: allowance (from plugin/scripts/defaults.json) -->

| Size | Agents | Check runs | Rounds |
|---|---|---|---|
| XS | 0 | 2 | 0 |
| S | 1 | 4 | 1 |
| M | 4 | 8 | 2 |
| L | 13 | 16 | 3 |

Generated by scripts/records.js from plugin/scripts/defaults.json: never edit by hand.

<!-- END generated: allowance -->

## Every agent

Every agent file but the yes-reader's points here (it is told nothing of the work or its rules), and every other agent:

- reads its brief first, then this ladder's "Limits that always hold" and the Core cards in `practices/` beside it; if something it needs is missing from the brief, it reports that instead of guessing;
- uses Bash for read-only commands only (searching, reading git history and diffs, running checks and the audit script) when its role writes or changes no code, writing any scratch file under `/tmp` by its full path, written out;
- flags every uncertainty and never guesses; it reports back instead of improvising outside its task;
- keeps its report short: what it did, what it found, what's open.
