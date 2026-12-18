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

## Find the profile

Look as the `setup` skill's "Find an existing profile first" says. With none, offer `setup` and stop.

## View

Show two short tables.

1. **Settings:** one row per adjustable setting in the ladder's Defaults table (`${CLAUDE_PLUGIN_ROOT}/skills/plan/references/ladder.md`): the setting, its value in this project, its default, and the profile section it lives in. A setting the profile doesn't change shows "default".
2. **Records:** what the work produced, with where each is kept:
   - the profile's Models rows, with the date they were read;
   - the profile's Checks by path, User interface, Other projects, Shared paths, Practices, Guard modes (each guard's mode and sprints left), Accepted warnings and Sprint log (the last few rows, from the log its section names when kept elsewhere);
   - this chat's plan file (the file the Dovestar reminder names): its state, size and estimate;
   - this chat's open-points list (the file the Dovestar reminder names): its open points in full;
   - a handoff beside the profile, if there is one;
   - draft practice cards not yet sent to the library, if the user keeps any;
   - the hooks' error log (`errors.log`, beside that list's `open-points` folder): only whether it has entries, and their dates.

Ask what the user wants to look at more closely; never print a whole file unasked.

## Change

The user names a change, in any profile section, the new ones included (Checks by path, User interface, Other projects, Shared paths, Practices as `- NNNN: followed|not followed` lines, Guard modes). Show the profile's section before and after, and write it only after their yes. A change to a guard's mode is a line in Guard modes, never an edit to a card. A change to a rule the plugin owns (a card, the ladder) is not a setting: say so, and offer to draft it as a proposal for the plugin's repository instead.

## Export

Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/settings_bundle.py export --profile <profile path> --points <this chat's open-points list> --out <file>`, where the user wants the file (default: `dovestar-settings-<date>.json` in the working folder). When the profile is a project document rather than a file, write its text to a file in the working folder first and pass that, with the handoff document, if any, written beside it as `handoff.md`. Tell the user what the file holds, as the script reports it (a sprint log kept outside the profile is not in it): no keys of the plugin's own, but the profile, this chat's open points and the handoff as written, so they read it before sharing it; and send it to them where the product allows.

## Import

1. Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/settings_bundle.py import <file> --profile <profile path> --points <this chat's open-points list>`: it changes nothing and prints, section by section, what would change.
2. Show that to the user and ask which sections to take: `profile`, `open-points`, `handoff`.
3. Run the same command with `--apply <the sections they chose>`. When the profile is a project document, work on the copies as Export says, then write the new texts back to the documents, after their yes.

The preview names anything in the bundle this plugin version doesn't know, and a bundle from another plugin version: point these out and leave them for the user to decide.
