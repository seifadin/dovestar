# Dovestar

Right-sizes a team of AI agents to the work: from a single agent doing everything, up to nine roles working in parallel, with nothing reaching you that hasn't been reviewed and audited.

**DOVESTAR** is made of the nine roles' initials, each letter once (R stands for both Researcher and Reviewer): **S**entinel, **O**rchestrator, **E**xplorer, **R**esearcher and **R**eviewer, **D**eveloper, **T**ester, **V**isual checker, **A**uditor. The dove stands for peace, the star for guidance.

## How it works

- **Every role is always covered.** Small work has one agent wearing every hat; large work spreads the roles across agents, repeating some (a developer per independent group of files, a researcher per open question).
- **You decide.** The plan, including the team, waits for your confirmation; every question is asked before work starts.
- **Independent checks.** Whoever writes the code never reviews or audits it; a script runs the mechanical checks every time.
- **Releases stay yours.** A hook stops agents from committing, pushing or releasing.

The roles, the size ladder (XS, S, M, L) and the rules are in `skills/plan/references/ladder.md`.

Source, the practices library and how Dovestar is built: <https://github.com/seifadin/dovestar>.

## Components

| Component | What it does |
|---|---|
| Skill `setup` | Shows the settings the layers give (built-in, detected from the project's files); writes `.dovestar/profile.md` only when you ask for a change, after your yes; checks the project against the practices on request |
| Skill `plan` | Explores, sizes the team, lists every question; waits for your confirmation |
| Skill `run` | Runs the confirmed team, applies the stall rule, forces the final audit, delivers as the settings say |
| Skill `handoff` | Writes or resumes from a short handoff so a fresh session continues where the last one stopped |
| Skill `settings` | Shows every adjustable setting with its default, and the records the work keeps (models, sprint log, open points, handoff); changes a setting after your yes; exports and imports them as one file |
| Skill `log` | Records each sprint's counts as a `Dovestar-Sprint` trailer in the release commit, and shows the rest in the chat; proposes tuning; turns a generic lesson into a proposed practice card |
| Agents | `orchestrator`, `explorer`, `researcher`, `developer`, `tester`, `visual-checker`, `reviewer`, `auditor` (the main session is always the Sentinel, and the Orchestrator below size L) |
| Practices | Short cards of proven ways of working. The Core cards come with the plugin; the rest live in the online library, which the plugin searches when planning and setting up (`skills/plan/references/practices.md`) |
| Hooks | One entry point, `scripts/guard.sh <stage>` (needs `python3`), with one hook per stage of the work: session start, each message, before a write, before an agent starts, before a shell command, after a check, before delivery, when an agent stops, and before compaction. Each runs only the guards of its stage, which `scripts/guards.json` lists (generated from the practice cards' `Enforced by` lines); the checks themselves are in `scripts/checks/`, run by `scripts/guard_engine.py`. A guard that blocks stops the action and asks the user first, answering no unless the user says yes; the release guard has no override. Every other guard warns, so Claude acts on its message without asking you; the hand-over gate (`done_gate`) is the one question, and what can't be overridden is denied with no question (an overrides line, at your request, can make a guard ask). The delivery stage blocks handing work over while the chat's open-points list has open points: sending files, publishing artifacts, writing to GitHub, and shell commands that do the same (every `gh` command except reads, `gh api graphql` only when the query may be a mutation, uploads with `curl` or `wget`, `scp` or `rsync` to another machine, and releases as `scripts/releases.py` lists them); a project adds its own under "## Delivery tools" and "## Delivery commands" in its profile. Handing work over in a final reply, with no tool, fires no delivery stage. Hooks read shell commands through `scripts/shell_commands.py`, which lists what it can and can't read; a hook that fails keeps the details in `errors.log` in the plugin's data folder. The variable `DOVESTAR_GUARDS_FILE` names another guard list, for the plugin's own tests only; the guards that can't be overridden run whatever it names. If the shell stage fails or runs too long, the command is blocked (from Claude Code 2.1.295 through the hook's `onFailure` setting, and by its own script too). Which stage runs which check, and what each blocks or warns about, is in the cards ([practices](../practices/README.md)) and [ARCHITECTURE.md](../docs/ARCHITECTURE.md) |
| Scripts | `scripts/audit.sh`: the mechanical half of the final audit. `scripts/model_levels.py`: which of a vendor's models is its top, middle, entry and lite model, from two readings of the vendor's pages (`scripts/vendors.json` lists them). `scripts/settings_bundle.py`: the settings export and import. `scripts/plan_file.py`, `scripts/guard_state.py` and `scripts/check_selector.py`: the chat's plan file, its counts, and the checks a change calls for. Each one's usage is in its header |

## Setup

1. Install the plugin. In Claude Code (2.1.275 or later):

   ```text
   /plugin install dovestar --marketplace seifadin/dovestar
   ```

   Or install the packaged `dovestar.plugin` file, built as the repository's contributing guide says.
2. Nothing to set up, and no Dovestar file in your project: Dovestar reads the project's own files (its packages' scripts, its interface and shared folders, its rules) and ships the model levels. Say "set up Dovestar" to see what it found; ask for a change and, after your yes, it writes `.dovestar/profile.md` holding only that.
3. Bring work with "plan this with Dovestar"; confirm the plan with a bare yes (the ladder's Limits name the words that count), and the team runs.

To let agents push in a project that wants it, set `DOVESTAR_ALLOW_PUSH=1` in the environment.

## Version

- 0.5.1: no Dovestar files in a project: Dovestar reads what it needs from the project itself (every package's scripts, run for the files nearest each package, plus markdownlint and `bash -n`; where the interface and the shared code are; which practices the project already follows; where its rules are written), as the `setup` skill lists. The overrides file is written only at the owner's request. The sprint's counts go in the release commit as a `Dovestar-Sprint` trailer; the misses stay in the chat. A Project document write is no longer a hand-over, and each plan's hook timings start fresh (decision 0025).
- 0.5.0: no file needed to start: the settings come in layers, built-in values (the model levels included), the project's own check scripts and hooks, then one committed overrides file holding only what differs, never a project document (decision 0023); the sprint log in its own file. The main session's model is matched to the work (a note when it runs above or below what the plan calls for); stall time per size; agent runs past the estimate only noted, asked past the size's row; a warning when the chat runs no Dovestar hook; a polite yes counts; read-only roles may write scratch files only under /tmp by their full path (links resolved), and tar, curl, wget, perl -i, awk inplace, rsync, scp and find -exec are judged by what they write; one question waits at a time; the handoff guard judges only commands that write a plan (decision 0024).
- 0.4.0: sizing before any work: the ladder's rows carry numbers (files, lines, surfaces, risk, visible change, unknowns); each plan records its scores and a turns estimate, and its size must be the smallest row that holds them; delivery ends a plan, so any follow-up gets its own; a file added mid-work extends the plan if the size holds, else the work owner is asked. A guard on writing a new plan compares a handoff with going on (card 0019), using the session's own token usage, the vendor's cache prices and context window, and the work's turns; the Models step now reads those prices and the window. A bare yes counts even with a note the app attaches to the message.
- 0.3.6: fixes found in use: a background agent's report no longer counts as the user's answer to a y/N question, wherever its marker sits; a line that only sets a variable to a data-folder path for the plugin's own tool (`F=…; python3 …/plan_file.py … --file "$F"`) is no longer refused; a plan_file.py or guard_state.py run from another folder (an old path after a reinstall) is named as such, with the folder expected.
- 0.3.5: the practice cards carry their own enforcement: one hook per stage of the work runs only that stage's guards, read from the cards; a plan file and the allowance table keep agents, check runs and rounds in proportion to the work; only the checks a change calls for run while building, and the whole set once at delivery; a blocking guard asks first (y/N) and new ones warn for two sprints; guards check themselves at session start; the scope line is three lines; two new Core cards (0017, 0018).
- 0.3.4: fixes are re-checked until clean, by the role that found the problem, on the fixes alone; the limit of one re-check is gone, and agent runs past the plan's estimate still need the human's yes.
- 0.3.3: agents run on levels (top, middle, entry, lite), never on named models, and on the top level only with the human's yes; each level's model is read from the vendor's own pages by two readers on different models and kept in the profile; checks grouped one agent per role and level per round, with fixes batched before one re-check; every adjustable setting's default written once in the ladder, and card 0009 covering values that can change; a `settings` skill to view, change, export and import settings and records; the plugin validation check fails on any note it doesn't know, whatever sign marks it; a budget rule: agent runs beyond the plan's estimate, and check rounds beyond one re-check, need the human's yes, and the human may set a minor finding aside for later work; the release guard lets a read of core.hooksPath through.
- 0.3.2: checks scaled to risk (card 0015), with high-risk parts checked by the tester and reviewer on the strongest model available, any high-risk part making the work at least M; one source for everything (card 0009, now Core and covering code too), each rule whole in one place and pointed to from everywhere else; card 0012 made Core; Definition of Ready and Definition of Done (card 0014), kept in each profile; describe with 6W1H (card 0016), with the card fields to match; the Core cards now ship in every install, the marketplace one included.
- 0.3.1: the delivery gate also covers shell hand-overs (listed under Hooks above), with a "## Delivery commands" profile section; one shell reader for both hooks, which reads script files and has a work budget instead of a depth limit; releases listed once, held by the gate while points are open, and more release and hook-skip routes closed in the guard; an error log for the hooks' safety nets; the scope line and Ready and Done cards are Core.
- 0.3.0: the working rules on every request: a scope line, Ready and Done with an open-points list that gates handing work over, whole output for every check, and a handoff only when the next work doesn't need the session's context; a reminder hook and a delivery gate; a Misses column in the sprint log.
- 0.2.1: declares the one host the plugin reaches (raw.githubusercontent.com, for the practices library) and names its icon.
- 0.2.0: the Orchestrator agent at size L; the Explorer proposes approaches; the Reviewer reviews design and interfaces; practices (Core cards bundled, the library searched online); a readiness check in `setup`; proposed cards from `log`; the ladder's fourth rule, cost before speed.
- 0.1.0: first version.
