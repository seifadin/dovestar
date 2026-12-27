# Architecture

How Dovestar works and how its parts fit. Why each part is the way it is: the [decision records](adr/README.md).

## The parts

| Part | Where | What it does |
|---|---|---|
| Project overrides | None by default; `.dovestar/profile.md`, committed, only when the owner asks for a setting Dovestar can't detect | The checks, the checks for each path, the interface and shared paths and two practices are detected from the project's own files; the file holds only what the owner asked for ([0023](adr/0023-settings-in-layers.md), [0025](adr/0025-no-files-in-a-project.md)) |
| Ladder | `plugin/skills/plan/references/ladder.md` | Dovestar's own mechanics: the nine roles, the sizes XS to L, model levels, checks by risk, the four rules, the limits, the defaults of every adjustable setting and what every agent does. It points to the Core cards for the principles, and every skill and agent points to it ([0002](adr/0002-nine-roles-that-scale.md), [0015](adr/0015-where-each-rule-lives.md)) |
| Skills | `plugin/skills/` | `setup` shows what the layers give and writes the overrides file only when the owner asks for a change (its `references/model-levels.md` reads each level's model from the vendor's pages), and checks the project against the practices; `settings` shows, changes, exports and imports the settings and records; `plan` explores, sizes and asks; `run` runs the confirmed team; `handoff` passes work to a fresh session; `log` records the sprint and proposes tuning and new cards |
| Agents | `plugin/agents/` | One file per role that can be given to an agent. The main session is always the Sentinel ([0003](adr/0003-the-main-session-is-the-sentinel.md)) |
| Guards | `plugin/hooks/hooks.json` → `plugin/scripts/guard.sh <stage>` → `guard_engine.py` → `checks/` | One hook per stage of the work (`plugin/scripts/stages.json`), each running only that stage's guards, in the order `plugin/scripts/guards.json` gives, through one shared engine. A check is a function of the same name in `checks/`. The gates run the conditions the cards hold (`conditions.py`, [0045](adr/0045-the-gates-run-the-cards-conditions.md)), and each guard does what its card says: deny, ask where the answer is the human's (a default of no), or warn; a yes in the human's own words is judged by a separate reader (`reading.py`, [0047](adr/0047-a-yes-in-his-own-words.md)). The release guard, which stops pushing and publishing for agents, has no override ([0005](adr/0005-agents-never-release.md), [0019](adr/0019-cards-carry-their-enforcement.md), [0020](adr/0020-guards-check-themselves-and-warn-first.md)) |
| On or quiet | `plugin/scripts/awake.py` | Whether the guards run in a chat: quiet until Dovestar is asked for, with one question at the first edit or push; the user's choice for a project is kept in the data folder's `choices.json` ([0051](adr/0051-the-guards-start-when-asked.md), [0053](adr/0053-reading-starts-no-guards.md), [0054](adr/0054-a-line-says-when-the-guards-are-on.md)) |
| Host | `plugin/scripts/hosts/` | The one place that knows the host: `port.py` says what the guards read (a hook call as an event, the session's transcript, the host's version) and how they answer; `claude_code.py`, `copilot.py`, `codex.py`, `gemini_cli.py`, `grok.py`, `grok_desktop/` and `antigravity/` are the adapters (a folder where one needs more than one file), each with its host's field and tool names, and `plain.py` is what all but the first share. `grok_desktop/setup.py` puts the plugin and its hooks where Grok Build's desktop app runs them. Each host's own hooks file wires its events to the stages of `stages.json` and names the host ([0030](adr/0030-a-host-port.md), [0059](adr/0059-adapters-for-copilot-codex-and-gemini-cli.md), [0060](adr/0060-adapters-for-grok-build-and-antigravity.md)) |
| PowerShell | `plugin/scripts/powershell.py` | What a PowerShell command may not do, judged on what its text holds ([0030](adr/0030-a-host-port.md)) |
| Browser server | `server/` | The Dovestar server for chats that run no hooks: three read-only tools over the plugin's own scripts and texts, on a Cloudflare Worker; `server/README.md` says how it is deployed; `plugin/.mcp.json` names it, so the plugin offers it ([0031](adr/0031-browser-chats-through-a-remote-server.md), [0035](adr/0035-the-server-comes-with-the-plugin.md)) |
| Where guards come from | `practices/*.md` → `scripts/records.js` → `plugin/scripts/guards.json` | Each card's `Enforced by` lines name its checks, stages and modes; the generator writes the list the hooks read, and fails when a card has none, names an unknown stage, or shares a check with another card |
| Plan and state | `plugin/scripts/plan_file.py`, `guard_state.py`, `check_selector.py`, `profile_snapshot.py` | The chat's plan file and counts, which every guard reads, and the checks a change calls for, from the profile's map of paths to checks |
| Settings layers | `plugin/scripts/profile_snapshot.py`, `project_facts.py`, `models.json` | The settings every guard reads, in layers: built-in values, the project's detected facts, its committed overrides file ([0023](adr/0023-settings-in-layers.md)) |
| Context cost | `plugin/scripts/context_cost.py` | Whether a handoff costs less than going on, before new work starts, from the session's usage, the model's prices and window and the plan's turns ([0022](adr/0022-hand-off-when-it-costs-less.md)) |
| Defaults and allowance | `plugin/scripts/defaults.json` | The settings' defaults, the allowance table and the other values the guards read; the ladder's three tables are generated from it |
| Test selection | `plugin/scripts/selection/` | Which checks a change needs: one port and its providers (the project's package scripts, Python, make, markdownlint, shell scripts, and its own affected-tests tool where it tracks what a change affects: pytest-testmon, Bazel, Nx, Turborepo; Jest's and Vitest's related tests run first), whose rules the detected facts collect ([0028](adr/0028-test-selection-as-ports-and-adapters.md), [0037](adr/0037-nx-and-turborepo-select-their-own-tasks.md), [0038](adr/0038-related-tests-and-reused-results.md)) |
| Approval | `plugin/scripts/approval.py` | How a plan is confirmed: the owner's bare yes or go-ahead word, or his approval ahead, which the ready gates check against its limits ([0029](adr/0029-approval-ahead-and-go-ahead-words.md)) |
| Estimates | `plugin/scripts/estimates.py` | The plan's range for its size: P50 to P90 of the project's past sprints of that size, read from the `Dovestar-Sprint` trailers, else the built-in row; and the PERT mean of a three-point estimate ([0026](adr/0026-estimates-from-the-projects-own-history.md)) |
| Shell reading | `plugin/scripts/shell_commands.py` | What a shell command line will run, read once for every shell guard; each guard keeps its own rules and its own way of failing ([0014](adr/0014-one-shell-reader-for-both-hooks.md)) |
| Shell writes and pipes | `plugin/scripts/shell_writes.py`, `plugin/scripts/shell_pipelines.py` | From that reading: the files a command line writes, for the ready gate and the read-only roles, and its pipelines, for the check that finds hidden output |
| Git reading | `plugin/scripts/git_reading.py` | Whether a git command only reads, from a list of reads, and which project files one changes ([0036](adr/0036-a-doubtful-write-is-a-project-write.md)) |
| Program code | `plugin/scripts/program_code.py` | The commands that a program's own code starts, inline or in a script file, for the release and data folder guards ([0039](adr/0039-what-a-command-does-not-only-what-it-says.md)) |
| After the calls | `plugin/scripts/checks/tool_batch.py`, `checks/config_change.py` | What a batch of calls changed in the project, a recorded yes against the chat's own record, and a settings file that loosens the guards ([0039](adr/0039-what-a-command-does-not-only-what-it-says.md)) |
| Sandbox | `plugin/scripts/sandbox.py` | How the host's own sandbox is set and the lines Dovestar's tools need in it, shown by the `setup` skill ([0039](adr/0039-what-a-command-does-not-only-what-it-says.md)) |
| Data folder guard | `plugin/scripts/data_guard.py` | Whether a shell command touches the plugin's data folder, where the guards keep their own records: allowed only for the plugin's own plan and state tools, a read-only command, or a named open-points or `errors.log` path ([0020](adr/0020-guards-check-themselves-and-warn-first.md)) |
| Releases | `plugin/scripts/releases.py` | What counts as publishing or deploying, in one place: the release guard stops agents from it, and the delivery stage holds it while points are open |
| Second barrier for pushes | `plugin/scripts/push_barrier.py` | Whether a line the shell reader let through is written in a way it can be wrong about, and gives git a push all the same ([0056](adr/0056-a-push-named-in-an-unusual-line.md)) |
| Writes to GitHub | `plugin/scripts/github_writes.py`, `scripts/github-writes.js` | Which changes to a GitHub repository by `gh`, a web request or a connector are left to the user, for the release guard and the delivery stage; the script compares the list with GitHub's published permissions ([0057](adr/0057-writes-to-github-are-left-to-the-user.md)) |
| Hook support | `plugin/scripts/hook_support.py` | The plugin's data folder, and `errors.log`, where the hooks' safety nets keep the full report of any failure (capped by `LOG_LIMIT` there) |
| Levels and efforts | `plugin/scripts/levels.py` | The level of a model at an effort, the effort each role runs at, and what a request costs ([0032](adr/0032-levels-for-a-model-and-an-effort.md)) |
| Team sizing | `plugin/scripts/team_sizing.py` | The team a piece of work needs, and the best one within a budget, in levels only ([0033](adr/0033-a-budget-learned-from-use.md)) |
| Learned limits | `plugin/scripts/limits.py` | What a run takes and what the plan allows, learned from use and silent until enough was seen ([0033](adr/0033-a-budget-learned-from-use.md)) |
| Model levels | `plugin/scripts/model_levels.py`, `plugin/scripts/vendors.json` | Which of a vendor's models is its top, middle, entry and lite model, merged from two readings of the vendor's pages; the vendors' pages are data ([0016](adr/0016-agents-run-on-levels.md)) |
| Sources | `plugin/scripts/sources/` | Which standards and guides fit a piece of work: a catalogue as data, its labels (`port.py`), and the few entries that match ([0049](adr/0049-a-catalogue-of-sources.md)) |
| Vulnerabilities | `plugin/scripts/vulnerabilities/` | Whether the project's packages have known vulnerabilities: the lock files' readers, one place that asks, and an adapter for each service (OSV.dev, npm, Dependabot). `guard_state.py vulnerabilities` runs it and keeps the result, which the delivery stage reads ([0050](adr/0050-known-vulnerabilities-before-hand-over.md)) |
| Settings bundle | `plugin/scripts/settings_bundle.py` | The profile, this chat's open points and the handoff as one file to export, and an import that shows each change before writing it |
| Audit script | `plugin/scripts/audit.sh` | The mechanical half of the final audit, run on every change ([0006](adr/0006-forced-final-audit.md)) |
| Practices | `practices/`, generated `index.json` | The cards; every Accepted one is generated into `plugin/skills/plan/references/practices/`, so every install carries them ([0007](adr/0007-a-library-of-practices.md)) |

## A piece of work, start to finish

1. **Plan** (`plan`): read the settings and the project's rules, the ladder and the practices; explore (what's touched, approaches, reuse, the cards that apply) and review what the change touches for housekeeping (card 0020); check the assumptions it makes where they must hold (card 0022); size the team by the ladder, with its range from the project's past sprints; present the plan with every question; stop.
2. **Run** (`run`), after the human confirms: agreed tidying first, in its own commit; build (the main session, or developer agents where rule 4 allows); test and review in parallel; fix confirmed findings; run the audit script and resolve every finding. Special cases are decided by written rules and recorded; the human is asked only what is his ([0027](adr/0027-deviations-decided-by-rule.md)).
3. **Deliver** as the settings say (by default a rehearsed patch); the human commits and pushes.
4. **Log** (`log`): the sprint's counts as a `Dovestar-Sprint` trailer in the release commit; tuning and new cards proposed, never applied unconfirmed.

At size L the `orchestrator` agent plans the waves and merges reports; the main session starts and stops every agent, since only it can.

## The cards

Every Accepted card comes with the plugin, so a version always works by the same cards and reads none from the internet ([0052](adr/0052-every-card-comes-with-the-plugin.md)). A project may name a library of its own, in the same format, in its overrides file. Each release has a tag.

## This repository

| Path | What |
|---|---|
| `plugin/` | The plugin's source. The packaged file adds the license (`scripts/package-plugin.sh`) |
| `server/` | The browser server's source; `build.sh` gathers it with the plugin's files into `server/dist/` when it is deployed |
| `practices/` | The cards; `README.md` and `index.json` are generated by `scripts/records.js`, which also writes `plugin/scripts/guards.json` and the three tables in the ladder |
| `docs/adr/` | The decision records; `README.md` is generated by `scripts/records.js` |
| `tests/` | `node --test`: the guards' and hooks' cases, the shared shell reading (both hooks alike), the audit script's planted cases, the records and indexes, the plugin's files, the repository's scripts |
| `scripts/` | The git hooks, the names check, the plugin check, the style check (ruff and shellcheck, pinned in `requirements-dev.txt`), their shared helpers (`common.sh`), the generator, the packaging |
| `.claude-plugin/marketplace.json` | Lets Claude Code, Copilot, Codex and Grok's terminal tool install the plugin straight from this repository. |
| `gemini-extension.json`, `hooks/`, `skills` | What Gemini CLI reads at the top of a repository: its manifest, its wiring of the hooks, and a link to the plugin's skills |
| `plugin.json`, `hooks.json` | What Antigravity reads there: the manifest and the hooks of the open Agent Plugins format, 1.1.0 |
| `.dovestar/profile.md` | Dovestar's own profile, for working on this repository with Dovestar |

The guards run from the repository's own git hooks ([0009](adr/0009-one-repository-with-local-guards.md)); what each hook runs is in [CONTRIBUTING.md](CONTRIBUTING.md#checks).
