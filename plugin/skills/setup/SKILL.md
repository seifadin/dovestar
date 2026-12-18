---
name: setup
description: >
  This skill should be used when the user asks to "set up Dovestar", "create a Dovestar profile",
  "configure the team for this project", or when another Dovestar skill needs a project fact that neither the
  built-in values nor the project's own files give. It writes the project's overrides file, only for what differs.
---

Dovestar needs no file to start (decision 0023). The guards read the settings in layers, each key from the highest layer that sets it:

1. **Built in:** the plugin's own values, including the model levels read from the vendor's pages (`scripts/models.json`, refreshed with each release).
2. **Detected:** what the project's own files declare: its check scripts in `package.json`, `pyproject.toml` or a `Makefile`, and its git hooks (`scripts/project_facts.py`).
3. **The overrides file:** `.dovestar/profile.md` in the repository, committed, holding only what differs from the layers below. It is the only place that reaches cloud chats and other computers; it is read when a skill or hook needs it, so it costs no chat context.

Never write the settings into a project document (for example a claude.ai Project's documents): those load into every chat of the project.

## Show what is there first

Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/profile_snapshot.py" --layers <the project's folder>` and show the user, in a few lines, what each key holds and where it comes from (its `from`): the detected check commands with the file each came from, and any overrides. Ask once whether the detected facts are right. If a project document named `dovestar-profile.md` exists (an older install), offer to move what differs from the layers into `.dovestar/profile.md` and to delete the document; move nothing until the user says yes.

## Ask only what the layers can't tell

Ask these in one round (use the question tool where available), skipping any the detected facts or the project's own docs already answer, and pointing to those docs instead of copying them:

1. **Rules:** where does the project keep its working rules (a document and section, or "none")?
2. **Checks:** which commands build and test it, and which must pass before work is delivered? Then which of them cover which paths (Checks by path), so that building runs only the commands for what changed and the full set runs once at delivery.
3. **Delivery:** how does finished work reach the user (a patch file, a branch, changes left in the working copy) and who commits and pushes? Should the exact commit command be rehearsed against the project's own commit hook first?
4. **User interface:** does the project have one? If yes, how is a before/after comparison done (a script, screenshots), which locales and text directions must be checked, and which paths hold the interface (they trigger the comparison at delivery)?
5. **Extra audit checks:** anything a script should always flag in a diff (for example new allow-list entries, edits to generated files, loosened tests)? Collect them as `label | regular expression | file glob` lines.
6. **Caps:** any change from the ladder's Defaults (the rows changed in Caps).
7. **Log:** the sprint log lives in `.dovestar/sprint-log.md` beside the overrides file; ask only if the project keeps it elsewhere.
8. **Accepted warnings, delivery tools and commands:** which warnings from the project's checks are accepted, and why; which tools beyond the defaults (sending files, publishing artifacts, writing project documents, writing to GitHub) and which shell commands beyond the defaults (listed in the plugin README, Hooks) hand work over in this project. The guards read them from the plan file's snapshot of the layers, or from the layers on disk when there is no snapshot.
9. **Ready and Done:** what must hold before work starts (DoR) and before it is handed over (DoD), beyond what card 0014 asks of every project.
10. **Models:** none to ask when the host runs Anthropic's models: they are built in. The Models step (`references/model-levels.md`) says when a project runs it.
11. **Other projects:** the names of any other projects the user works on, so that their names never enter this one (card 0007); where they go is under "Write the overrides file".
12. **Shared paths:** which files and folders other work builds on, so that a copy of one is flagged (card 0009): globs, one per line.
13. **Guard modes:** none to ask; a guard with no line warns first (ladder, Guards), and the `log` skill records each switch.

## Write the overrides file

Write `.dovestar/profile.md` in the repository, with only the sections whose answers differ from the layers below; a section the file leaves out comes from them. Point to the project's own docs wherever they already hold the answer. A public repository keeps private things out of it: other project names go in `.git/info/dovestar-blocked-names`, and a sprint log the user wants private needs a private repository or a gitignored file (which cloud chats don't have). The full shape, from which the file keeps only what it needs:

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
<only when the host runs another vendor's models, or the pages say otherwise than the built-in levels: vendor; pages read and date; the rows `model_levels.py table` printed, with each level's start value; or "none" for no levels at all>

## Caps
<changes from the ladder's Defaults (its Caps rows); or "defaults">

## Sprint log
<one line naming where the log is: `.dovestar/sprint-log.md`, a file holding the table below>
```

The sprint log's table:

```markdown
| Date | Work | Size | Team | Estimate → actual | Checks | Misses | Note |
|---|---|---|---|---|---|---|---|
```

Show the file to the user before saving it. Save only after they confirm.

## Readiness check

After the overrides file is saved (and whenever the user asks "is this project ready"), check the project against the practices (`${CLAUDE_PLUGIN_ROOT}/skills/plan/references/practices.md`, Using it):

1. Every Core card: does the project follow it? Look for the evidence each card's "How to check" names.
2. The library's Recommended and Situational cards that match this project (`practices.md`, Using it).

Report a short table: card, followed or not, evidence or what adopting it would take. Suggest; adopt nothing. Record the user's decisions in the overrides file's Practices section, one `- NNNN: followed` or `- NNNN: not followed` line per card.
