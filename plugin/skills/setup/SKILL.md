---
name: setup
description: >
  This skill should be used when the user asks to "set up Dovestar", "create a Dovestar profile",
  "configure the team for this project", or when another Dovestar skill finds no project profile.
  It writes the short project profile every other Dovestar skill reads first.
---

Create the project's Dovestar profile: the only place that holds what is specific to this project. The plugin itself stays generic.

## Find an existing profile first

Look in this order and stop at the first found:

1. The project's own docs, if the session has project documents (for example a claude.ai Project): a doc named `dovestar-profile.md`.
2. In the repository: `.dovestar/profile.md`.

If one exists, read it, show a short summary, and ask only what the user wants to change.

## Ask, then write

Ask these questions in one round (use the question tool where available). Skip any the project's own docs already answer, and point to those docs instead of copying them.

1. **Rules:** where does the project keep its working rules (a document and section, or "none")?
2. **Checks:** which commands build and test it, and which must pass before work is delivered? Then which of them cover which paths (Checks by path), so that building runs only the commands for what changed and the full set runs once at delivery.
3. **Delivery:** how does finished work reach the user (a patch file, a branch, changes left in the working copy) and who commits and pushes? Should the exact commit command be rehearsed against the project's own commit hook first?
4. **User interface:** does the project have one? If yes, how is a before/after comparison done (a script, screenshots), which locales and text directions must be checked, and which paths hold the interface (they trigger the comparison at delivery)?
5. **Extra audit checks:** anything a script should always flag in a diff (for example new allow-list entries, edits to generated files, loosened tests)? Collect them as `label | regular expression | file glob` lines.
6. **Caps:** any change from the ladder's Defaults (the rows changed in Caps).
7. **Log:** where the sprint log lives, if not the ladder's Defaults.
8. **Accepted warnings, delivery tools and commands:** which warnings from the project's checks are accepted, and why; which tools beyond the defaults (sending files, publishing artifacts, writing project documents, writing to GitHub) and which shell commands beyond the defaults (listed in the plugin README, Hooks) hand work over in this project. The guards read them from the plan file's profile snapshot, or from `.dovestar/profile.md` on disk when there is no snapshot.
9. **Ready and Done:** what must hold before work starts (DoR) and before it is handed over (DoD), beyond what card 0014 asks of every project.
10. **Models:** run the Models step (`references/model-levels.md`): which vendor's models the host runs agents on, read from the vendor's pages by two readers, and confirmed by the user row by row.
11. **Other projects:** the names of any other projects the user works on, so that their names never enter this one (card 0007). A public repository keeps them out of the profile, in `.git/info/dovestar-blocked-names` (one per line).
12. **Shared paths:** which files and folders other work builds on, so that a copy of one is flagged (card 0009): globs, one per line.
13. **Guard modes:** none to ask; a guard with no line warns first (ladder, Guards), and the `log` skill records each switch.

## Write the profile

Write it where it was looked for: a project doc named `dovestar-profile.md` when the session has project documents, otherwise `.dovestar/profile.md` in the repository (and suggest adding `.dovestar/` to `.gitignore` if the profile is private).

Use this shape, pointing to the project's own docs wherever they already hold the answer:

```markdown
# Dovestar profile — <project>

## Rules
<where the working rules live; "read before any work">

## Ready
<the Definition of Ready: what holds before work starts, beyond card 0014's minimum; or where the project's rules hold it>

## Done
<the Definition of Done: what holds before work is handed over, beyond card 0014's minimum; or where the project's rules hold it>

## Checks
<commands; which must pass before delivery>

## Checks by path
<one "- `glob`: `command`, `command`" line per group of paths, `*` for every file; each command wholly in backticks, with `{files}` where the command takes the changed files that match>

## Delivery
<how work reaches the user; who commits and pushes; commit rehearsal yes/no and how>

## User interface
<"None", or: how to compare before and after; locales and text directions to check; and one "- `glob`" line per interface path>

## Other projects
<names of other projects, one per "- " line, or "none"; leave the section out where the names go in `.git/info/dovestar-blocked-names`>

## Shared paths
<one "- `glob`" line per shared path, or "none">

## Extra audit checks
<label | regex | glob, one per line, or "none">

## Practices
<one "- NNNN: followed" or "- NNNN: not followed" line per card, with a line on why; another library's address, if any>

## Guard modes
<optional; one line per guard whose mode the project sets: "- check_name: block" or "- check_name: warn, N sprints left">

## Accepted warnings
<warnings the project's checks print that are accepted, each with its reason; or "none">

## Delivery tools
<tools beyond the plugin's defaults that hand work over in this project, one per "- " line (a tool name or regular expression); or "none">

## Delivery commands
<shell commands beyond the plugin's defaults that hand work over in this project, one per "- " line (a regular expression searched in the command line); or "none">

## Models
<vendor; pages read and date; the rows `model_levels.py table` printed, with each level's start value; open rows the user decided>

## Caps
<changes from the ladder's Defaults (its Caps rows); or "defaults">

## Sprint log
<the table below; or, where the project keeps the log elsewhere, one line naming where>

| Date | Work | Size | Team | Estimate → actual | Checks | Misses | Note |
|---|---|---|---|---|---|---|---|
```

Show the profile to the user before saving it. Save only after they confirm.

## Readiness check

After the profile is saved (and whenever the user asks "is this project ready"), check the project against the practices (`${CLAUDE_PLUGIN_ROOT}/skills/plan/references/practices.md`, Using it):

1. Every Core card: does the project follow it? Look for the evidence each card's "How to check" names.
2. The library's Recommended and Situational cards that match this project (`practices.md`, Using it).

Report a short table: card, followed or not, evidence or what adopting it would take. Suggest; adopt nothing. Record the user's decisions in the profile's Practices section, one `- NNNN: followed` or `- NNNN: not followed` line per card.
