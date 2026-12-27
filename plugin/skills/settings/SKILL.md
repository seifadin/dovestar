---
name: settings
description: >
  This skill should be used when the user asks to "show the Dovestar settings", "change a Dovestar
  setting", "what can I adjust", "export the Dovestar settings", "import the settings", "back up
  Dovestar", or wants to see the open points, sprint log or models recorded for this project. It
  shows every adjustable setting and record, changes one after the user's yes, and moves them in and
  out as one file.
---

Show and change what a project can adjust in Dovestar, and what the work has recorded, without opening files by hand. The plugin's own rules are not settings: they change only in a new plugin version.

## Find the settings

Read them the way `setup` does, under "Show what is there": every key, and in `from` the layer it comes from (decisions 0023 and 0025). No overrides file is needed: a project without one runs on the other two layers.

## View

Show two short tables.

1. **Settings:** one row per adjustable setting in the ladder's Defaults table (`${CLAUDE_PLUGIN_ROOT}/skills/plan/references/ladder.md`), and per detected fact: the setting, its value in this project, where it comes from, and the overrides-file section that would change it.
2. **Records:** what the work produced, with where each is kept:
   - the model levels, built in or overridden, with the date they were read;
   - Checks by path, User interface, Other projects, Shared paths, Practices, Guard modes (each guard's mode and sprints left) and Accepted warnings, from whichever layer gives them;
   - the sprint log's last few rows: the latest `Dovestar-Sprint` lines in the commit history (the `log` skill says how to read them);
   - in a quiet chat (ladder, Modes of a chat) no reminder comes, so it has no plan, list or count: say so and leave those out;
   - this chat's plan file (the file the Dovestar reminder names): its state, size and estimate;
   - this chat's open-points list (the file the Dovestar reminder names): its open points in full;
   - a handoff in the plugin's data folder, if there is one;
   - draft practice cards not yet sent to the library, if the user keeps any;
   - the hooks' error log (`errors.log`, beside that list's `open-points` folder): only whether it has entries, and their dates.
   - what was learned from use: `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/guard_state.py limits --file <the reminder's state file> --project <the project's folder>`, in a line or two: how many runs and limits were seen (`seen`), what they gave, and that nothing is concluded from fewer than five.

Ask what the user wants to look at more closely; never print a whole file unasked.

## Advanced settings

Nothing here needs setting: Dovestar reads what it needs from the host and from use. A user who wants to decide it himself has these lines in the overrides file's Caps section, each "- Setting: value"; show them when he asks what can be adjusted.

| Line | Value | What it changes |
|---|---|---|
| `Level of <role>` | lite, entry, middle or top | The level that role's agent gets when the team is made (`team need`, `team best`) |
| `Effort of <role>` | low, medium, high, xhigh or max | The effort that role's agent runs at |
| `Levels allowed` | levels, with commas | The levels a team may use |
| `Highest effort` | an effort | No agent of the plan's team is started above it |
| `Agent runs`, `Budget in tokens`, `Budget in USD` | a number (`2M` and `$5` are read too) | What one plan's agents may use; USD at list price |
| `Learned limits` | on or off | Off: nothing is recorded or read of past use |
| `Vulnerability check` | on or off | Off: no package name leaves the computer, and nothing is looked up (card 0023). Turned off after a plan was confirmed with it on, a hand-over of changed packages asks the user once |
| `Pushes off in programs` | on or off | Whether git itself refuses a push that is hidden in what a command runs, in the hosts beside Claude Code (decision 0063). The plugin's readme, under Other tools, says where it is on already and what `on` means for Codex and the desktop app of Grok Build: tell the user that before writing it |
| `Agents running at once`, `Stall time` | as the ladder's Defaults | Read by the skills |

A line written another way is named when a session starts. Moving a role to top, or an independent review below middle, is the user's to decide: say what it costs or weakens before writing it.

## Change

The user names a change, in any section of the overrides file, the new ones included (Checks by path, User interface, Other projects, Shared paths, Practices as `- NNNN: followed|not followed` lines, Guard modes). Show the section before and after, and write it to `.dovestar/profile.md` only after their yes (creating the file with that section alone when there is none). A value the same as the layer below is left out of the file. A change to a guard's mode is a line in Guard modes, never an edit to a card. A change to a rule the plugin owns (a card, the ladder) is not a setting: say so, and offer to draft it as a proposal for the plugin's repository instead.

## Export

With an overrides file (export has nothing of the project's settings to carry without one), run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/settings_bundle.py export --profile <the overrides file> --points <this chat's open-points list> --out <file>`, where the user wants the file (default: `dovestar-settings-<date>.json` in the working folder). Tell the user what the file holds, as the script reports it (the sprint log is never in it): no keys of the plugin's own, but the profile, this chat's open points and the handoff as written, so they read it before sharing it; and send it to them where the product allows.

## Import

1. Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/settings_bundle.py import <file> --profile <the overrides file> --points <this chat's open-points list>`: it changes nothing and prints, section by section, what would change.
2. Show that to the user and ask which sections to take: `profile`, `open-points`, `handoff`.
3. Run the same command with `--apply <the sections they chose>`.

The preview names anything in the bundle this plugin version doesn't know, and a bundle from another plugin version: point these out and leave them for the user to decide.
