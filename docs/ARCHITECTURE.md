# Architecture

How Dovestar works and how its parts fit. Why each part is the way it is: the [decision records](adr/README.md).

## The parts

| Part | Where | What it does |
|---|---|---|
| Project profile | In each project: `dovestar-profile.md` in its documents, or `.dovestar/profile.md` | Everything specific to a project: where its rules live, its checks, how work is delivered, extra audit checks, caps, practices adopted, sprint log ([0001](adr/0001-generic-plugin-with-a-project-profile.md)) |
| Ladder | `plugin/skills/plan/references/ladder.md` | Dovestar's own mechanics: the nine roles, the sizes XS to L, model levels, checks by risk, the four rules, the limits, the defaults of every adjustable setting and what every agent does. It points to the Core cards for the principles, and every skill and agent points to it ([0002](adr/0002-nine-roles-that-scale.md), [0015](adr/0015-where-each-rule-lives.md)) |
| Skills | `plugin/skills/` | `setup` writes the profile (its Models step reads each level's model from the vendor's pages) and checks the project against the practices; `settings` shows, changes, exports and imports the settings and records; `plan` explores, sizes and asks; `run` runs the confirmed team; `handoff` passes work to a fresh session; `log` records the sprint and proposes tuning and new cards |
| Agents | `plugin/agents/` | One file per role that can be given to an agent. The main session is always the Sentinel ([0003](adr/0003-the-main-session-is-the-sentinel.md)) |
| Release guard | `plugin/hooks/hooks.json` → `plugin/scripts/release-guard.sh` → `release_guard.py` | Before every shell command: blocks pushing and skipping a project's hooks for everyone, and history, publish and deploy commands for agents ([0005](adr/0005-agents-never-release.md)) |
| Working hooks | `plugin/hooks/hooks.json` → `plugin/scripts/prompt-reminder.sh` and `plugin/scripts/delivery-gate.sh`, sharing `open_points.py` | On each message, the reminder of the working rules and the chat's open-points file; before each tool, the gate that blocks handing work over while points are open ([0013](adr/0013-the-sentinel-on-every-request.md)) |
| Shell reading | `plugin/scripts/shell_commands.py` | What a shell command line will run, read once for both the release guard and the delivery gate; each hook keeps its own rules and its own way of failing ([0014](adr/0014-one-shell-reader-for-both-hooks.md)) |
| Releases | `plugin/scripts/releases.py` | What counts as publishing or deploying, in one place: the release guard stops agents from it, and the delivery gate holds it while points are open |
| Hook support | `plugin/scripts/hook_support.py` | The plugin's data folder, and `errors.log`, where the hooks' safety nets keep the full report of any failure (capped by `LOG_LIMIT` there) |
| Model levels | `plugin/scripts/model_levels.py`, `plugin/scripts/vendors.json` | Which of a vendor's models is its top, middle, entry and lite model, merged from two readings of the vendor's pages; the vendors' pages are data ([0016](adr/0016-agents-run-on-levels.md)) |
| Settings bundle | `plugin/scripts/settings_bundle.py` | The profile, this chat's open points and the handoff as one file to export, and an import that shows each change before writing it |
| Audit script | `plugin/scripts/audit.sh` | The mechanical half of the final audit, run on every change ([0006](adr/0006-forced-final-audit.md)) |
| Practices | `practices/`, generated `index.json` | The library the plugin searches; the Accepted Core cards are generated into `plugin/skills/plan/references/practices/`, so every install carries them ([0007](adr/0007-a-library-of-practices.md)) |

## A piece of work, start to finish

1. **Plan** (`plan`): read the profile and the project's rules, the ladder and the practices; explore (what's touched, approaches, reuse, the cards that apply); size the team by the ladder; present the plan with every question; stop.
2. **Run** (`run`), after the human confirms: build (the main session, or developer agents where rule 4 allows); test and review in parallel; fix confirmed findings; run the audit script and resolve every finding.
3. **Deliver** as the profile says; the human commits and pushes.
4. **Log** (`log`): one row in the profile's sprint log; tuning and new cards proposed, never applied unconfirmed.

At size L the `orchestrator` agent plans the waves and merges reports; the main session starts and stops every agent, since only it can.

## The library online

The plugin reads `https://raw.githubusercontent.com/seifadin/dovestar/stable/practices/index.json` and the cards it lists ([0008](adr/0008-library-on-github.md)). Work lands on `main`; the maintainer moves `stable` to publish it. A project may point its profile at another library with the same format.

## This repository

| Path | What |
|---|---|
| `plugin/` | The plugin's source. The packaged file adds the Core cards and the license (`scripts/package-plugin.sh`) |
| `practices/` | The cards; `README.md` and `index.json` are generated by `scripts/records.js` |
| `docs/adr/` | The decision records; `README.md` is generated by `scripts/records.js` |
| `tests/` | `node --test`: the release guard's cases, the reminder and delivery gate, the shared shell reading (both hooks alike), the audit script's planted cases, the records and indexes, the plugin's files, the repository's scripts |
| `scripts/` | The git hooks, the names check, the plugin check, the style check (ruff and shellcheck, pinned in `requirements-dev.txt`), their shared helpers (`common.sh`), the index generator, the packaging |
| `.claude-plugin/marketplace.json` | Lets Claude Code install the plugin straight from this repository. Installed that way, the plugin has no bundled Core cards and reads them from the library |
| `.dovestar/profile.md` | Dovestar's own profile, for working on this repository with Dovestar |

The guards run from the repository's own git hooks ([0009](adr/0009-one-repository-with-local-guards.md)); what each hook runs is in [CONTRIBUTING.md](CONTRIBUTING.md#checks).
