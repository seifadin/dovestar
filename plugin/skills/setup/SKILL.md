---
name: setup
description: >
  This skill should be used when the user asks to "set up Dovestar", "what did Dovestar find", "change a
  Dovestar setting for this project", "configure the team for this project", or "is this project ready". It
  shows what Dovestar detected and writes an overrides file only when the user asks for a change.
---

A project needs no Dovestar file (decisions 0023 and 0025): someone who installs the plugin writes nothing. The guards read the settings in layers, each key from the highest layer that sets it:

1. **Built in:** the plugin's own values, including the model levels read from the vendor's pages (`scripts/models.json`, refreshed with each release).
2. **Detected** from the project's own files (`scripts/project_facts.py`): its packages' check scripts and which files each package's checks cover (the nearest `package.json` above a file, the root's for the rest), `pyproject.toml`, a `Makefile`, a markdownlint config and shell scripts; its interface files (by type, and a UI framework's `src/`, `public/` and `index.html`); its shared folders (by name); the decision-records and interface practices, where the project has decision records or an interface; its git hooks.
3. **An overrides file**, `.dovestar/profile.md` in the repository: only when the user asked for a setting the layers below can't give, and holding only that.

The project's working rules are where it keeps them: `CLAUDE.md`, `AGENTS.md`, `docs/CONTRIBUTING.md`, `docs/ARCHITECTURE.md`, and any documents already in the chat (a claude.ai Project's). Ready and Done are card 0014's, plus what those rules add. Work is delivered as the Delivery row of the Defaults says (ladder, Defaults), unless the overrides file's Delivery section says otherwise. Never write Dovestar's settings into a project document: those load into every chat of the project.

## Show what is there

Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/profile_snapshot.py" --layers <the project's folder>` and show the user, in a few lines, what each key holds and where it comes from (its `from`, and `factSources` for each detected command). Say which mode the chat is in, too (ladder, Modes of a chat). Ask nothing else. If a project document named `dovestar-profile.md` exists (an older install), say which of its settings the layers now give, and offer to delete it; keep in an overrides file only what the user asks to keep after seeing that.

## Change a setting

When the user asks for a setting the layers can't give (a check to add or to drop, a cap, an extra audit check, an accepted warning, a delivery tool or command, a shared path, a guard mode, other models), show the exact lines you would write in `.dovestar/profile.md`, in the shape below, and write only them after the user's yes. A section the file leaves out comes from the layers below; a section the file has wins for its key. A public repository keeps private things out of it: other project names go in `.git/info/dovestar-blocked-names`, which is never committed.

The sections the file can hold (each optional):

```markdown
# Dovestar profile — <project>

## Checks
<commands; which must pass before delivery>

## Checks by path
<one "- `glob`: `command`, `command`" line per group of paths, `*` for every file; each command wholly in backticks, with `{files}` where the command takes the changed files that match, or `{file}` where it takes one file per run>

## Delivery
<how work reaches the user; who commits and pushes; commit rehearsal yes/no and how>

## User interface
<"None", or: how to compare before and after; locales and text directions to check; and one "- `glob`" line per interface path>

## Shared paths
<one "- `glob`" line per shared path, or "none">

## Extra audit checks
<a fenced block of `label | regex | glob` lines, or "none">

## Practices
<one "- NNNN: followed" or "- NNNN: not followed" line per card, with a line on why; another library's address, if any>

## Guard modes
<one line per guard whose mode the owner asked to set: "- check_name: deny", "- check_name: block" or "- check_name: warn, N sprints left">

## Accepted warnings
<warnings the project's checks print that are accepted, each with its reason; or "none">

## Delivery tools
<tools beyond the plugin's defaults that hand work over in this project, one per "- " line; or "none">

## Delivery commands
<shell commands beyond the plugin's defaults that hand work over in this project, one per "- " line; or "none">

## Models
<only when the host runs another vendor's models, or the pages say otherwise than the built-in levels: the rows `model_levels.py table` printed (references/model-levels.md); or "none" for no levels at all>

## Caps
<changes from the ladder's Defaults (its Caps rows), one "- Setting: value" line each, as the `settings` skill's Advanced settings lists them>
```

## Turn the guards on

In a chat where nobody asked for Dovestar yet its guards are quiet (ladder, Modes of a chat). When the user wants them on in this project, tell him to send `guards on` as a message of its own: only his own message does it, and it holds for the project from then on.

## The sandbox

When the user asks about the sandbox, or a session's start says it is off or not set up for Dovestar's tools, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sandbox.py" show --project <the project's folder>` and show the user what it prints: how the sandbox is set, what is not installed, and the exact lines to add. Say what it does in a line: Claude Code then limits what every command, and every program a command starts, can write and which hosts it can reach, so it holds where reading a command's text can't; a command that needs more asks first. Write the lines to the project's `.claude/settings.local.json` only after the user's yes to them, joining each list with what the file already holds. Never turn it on, change it or turn it off without that yes. With it on, run `plan_file.py` and `guard_state.py` each as a command of its own (after `cd` or `&&` they stay inside and can't write), and keep the open-points list with the Edit and Write tools: the sandbox lets no other command write that folder. A plugin update moves its scripts, so the lines are shown again after one.

## Readiness check

When the user asks "is this project ready", check the project against the practices (`${CLAUDE_PLUGIN_ROOT}/skills/plan/references/practices.md`, Using it):

1. Every Core card: does the project follow it? Look for the evidence each card's "How to check" names.
2. The Recommended and Situational cards that match this project (`practices.md`, Using it).

Report a short table: card, followed or not, evidence or what adopting it would take. Suggest; adopt nothing. Record a decision in the overrides file's Practices section only when the user asks for it to be kept (a `- NNNN: followed` or `- NNNN: not followed` line), as "Change a setting" says.
