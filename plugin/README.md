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
| Skill `setup` | Writes the project profile (where the project's rules live, its checks, how work is delivered, extra audit checks, caps), then checks the project against the practices |
| Skill `plan` | Explores, sizes the team, lists every question; waits for your confirmation |
| Skill `run` | Runs the confirmed team, applies the stall rule, forces the final audit, delivers as the profile says |
| Skill `handoff` | Writes or resumes from a short handoff so a fresh session continues where the last one stopped |
| Skill `log` | Records each sprint's size, team, time and usage; proposes tuning; turns a generic lesson into a proposed practice card |
| Agents | `orchestrator`, `explorer`, `researcher`, `developer`, `tester`, `visual-checker`, `reviewer`, `auditor` (the main session is always the Sentinel, and the Orchestrator below size L) |
| Practices | Short cards of proven ways of working. The Core cards come with the plugin; the rest live in the online library, which the plugin searches when planning and setting up (`skills/plan/references/practices.md`) |
| Hooks | `scripts/release-guard.sh` (needs `python3`): stops pushes and skipped project hooks for everyone, and history, publish and deploy commands for agents. `scripts/prompt-reminder.sh`: adds the working reminder (scope line, Ready and Done, whole output) to each message. `scripts/delivery-gate.sh`: while the chat's open-points list has open points, blocks handing work over: sending files, publishing artifacts, writing project documents or to GitHub, and shell commands that do the same (every `gh` command except reads, `gh api graphql` only when the query may be a mutation, uploads with `curl` or `wget`, `scp` or `rsync` to another machine, and releases as `scripts/releases.py` lists them). Both shell hooks read commands through `scripts/shell_commands.py`, which lists what it can and can't read; a hook that fails keeps the details in `errors.log` in the plugin's data folder. If the release guard fails or runs too long, the command is blocked (from Claude Code 2.1.295 through the hook's `onFailure` setting, and by its own script too) |
| Script | `scripts/audit.sh`: the mechanical half of the final audit; its checks and usage are in its header |

## Setup

1. Install the plugin. In Claude Code (2.1.275 or later):

   ```text
   /plugin install dovestar --marketplace seifadin/dovestar
   ```

   Or install the packaged `dovestar.plugin` file, built as the repository's contributing guide says.
2. In a project, say "set up Dovestar". It asks a few questions and writes the project profile (`dovestar-profile.md` in the project's documents, or `.dovestar/profile.md` in the repository).
3. Bring work with "plan this with Dovestar"; after you confirm, "proceed".

To let agents push in a project that wants it, set `DOVESTAR_ALLOW_PUSH=1` in the environment.

## Version

- 0.3.2: checks scaled to risk (card 0015), with high-risk parts checked by the tester and reviewer on the strongest model available, any high-risk part making the work at least M; one source for everything (card 0009, now Core and covering code too), each rule whole in one place and pointed to from everywhere else; card 0012 made Core; Definition of Ready and Definition of Done (card 0014), kept in each profile; describe with 6W1H (card 0016), with the card fields to match; the Core cards now ship in every install, the marketplace one included.
- 0.3.1: the delivery gate also covers shell hand-overs (listed under Hooks above), with a "## Delivery commands" profile section; one shell reader for both hooks, which reads script files and has a work budget instead of a depth limit; releases listed once, held by the gate while points are open, and more release and hook-skip routes closed in the guard; an error log for the hooks' safety nets; the scope line and Ready and Done cards are Core.
- 0.3.0: the working rules on every request: a scope line, Ready and Done with an open-points list that gates handing work over, whole output for every check, and a handoff only when the next work doesn't need the session's context; a reminder hook and a delivery gate; a Misses column in the sprint log.
- 0.2.1: declares the one host the plugin reaches (raw.githubusercontent.com, for the practices library) and names its icon.
- 0.2.0: the Orchestrator agent at size L; the Explorer proposes approaches; the Reviewer reviews design and interfaces; practices (Core cards bundled, the library searched online); a readiness check in `setup`; proposed cards from `log`; the ladder's fourth rule, cost before speed.
- 0.1.0: first version.
