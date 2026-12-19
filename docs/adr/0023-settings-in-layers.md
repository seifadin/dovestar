# 0023. Settings in layers

- **Date:** 2026-12-18
- **Status:** Accepted
- **Topic:** plugin

## Context

Supersedes [0001](0001-generic-plugin-with-a-project-profile.md). Every project needed a profile before Dovestar could start, and a profile kept as a project document loaded into every chat of that project, Dovestar work or not. The plugin's data folder can't take its place: in a cloud chat it starts empty every time. Claude Code's own settings come in layers (user, shared project file, local file), and in a cloud session only the committed project file is read.

## Decision

- **Three layers, each key from the highest that sets it:** the plugin's built-in values; the facts the project's own files declare (its check scripts in `package.json`, `pyproject.toml` or a `Makefile`, and its git hooks; `project_facts.py`); and one committed overrides file, `.dovestar/profile.md`, in the profile's format, holding only the sections that differ. A section the file has is the file's, however short.
- **No file needed to start.** A project with none runs on the built-in and detected layers; `setup` shows what was detected and asks once whether it is right.
- **The model levels are built in** (`models.json`), read from the vendor's pages by the Models step and refreshed with each release; a project records its own rows only for another vendor, or where the pages say otherwise, and each row replaces only the level it names.
- **Never a project document.** The overrides file is read when a skill or hook needs it, so it costs no chat context. An older project document is moved into the file, after the user's yes.
- **The sprint log has its own file**, `.dovestar/sprint-log.md`, so the overrides file stays small.
- One seam reads the layers (`profile_snapshot.layered`, through `guard_context.profile` and the plan's snapshot), so no guard changes how it reads its settings.

## Alternatives

- Keep the profile required: every project pays a setup round, and a document profile costs every chat context.
- Keep the settings in the plugin's data folder: lost at every new cloud chat.
- A settings format of its own (JSON): every existing profile would have to be rewritten.

## Consequences

- A fresh machine or a cloud chat reads the same settings as the developer's own, as long as the overrides file is committed.
- Detection can guess wrong; the user confirms it once, and a section in the overrides file wins.
- A public repository keeps private things out of the file: other project names stay in `.git/info/dovestar-blocked-names`; a private sprint log needs a private repository or a gitignored file, which cloud chats don't have.
- [0025](0025-no-files-in-a-project.md) changes two points: a project needs no file at all (more is detected, and the overrides file is written only at the owner's request), and the sprint log is a commit trailer, not a file.
