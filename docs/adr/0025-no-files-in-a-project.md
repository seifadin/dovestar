# 0025. No Dovestar files in a project

- **Date:** 2026-12-19
- **Status:** Accepted
- **Topic:** plugin

## Context

Changes [0023](0023-settings-in-layers.md) and [0013](0013-the-sentinel-on-every-request.md). Under 0023 a project still needed an overrides file for anything its check scripts didn't say: the checks for each path, its interface and shared paths, its audit checks. Once the plugin is published, nobody will write those files for it, and a project's settings written into its repository go stale as the project changes. Anthropic's documentation says a cloud session starts from a fresh clone of the repository, and that the plugin's data folder (`~/.claude/plugins/data/<id>/`) and auto memory (`~/.claude/projects/<project>/memory/`) live on one machine; so only what is in the repository, its files or its history, reaches every chat.

## Decision

- **Dovestar detects what it used to read from a profile** (`project_facts.py`):
  - **Checks:** every `package.json`, at the root or in a folder, gives its `test`, `lint`, `lint:*` and `typecheck` scripts for a change, and `build` in the full set only (`npm --prefix <folder> …` for a folder's). A changed file runs the scripts of the nearest package above it, as Nx's and Turborepo's package-level "affected" does; a file in no package runs the root's. The full set uses a package's `check` alone where it has one. `pyproject.toml` and a `Makefile` as before; a markdownlint config runs markdownlint on changed `.md` files, and `bash -n` checks changed `.sh` files.
  - **Interface:** files of interface types (html, css, jsx, tsx, vue, svelte…), and `src/`, `public/` and `index.html` of a package that depends on a UI framework.
  - **Shared paths:** folders named `components`, `lib`, `theme`, `shared`, `common`, `utils` or `ui`, and `src/hooks`.
  - **Practices:** 0008 where decision records exist, 0011 where the project has an interface.
- **Read by convention, not detected:** the project's rules are read where they are (`CLAUDE.md`, `AGENTS.md`, `docs/CONTRIBUTING.md`, `docs/ARCHITECTURE.md`, documents already in the chat, as the `setup` skill says). Ready and Done are card 0014's plus what those rules add. Delivery defaults to a rehearsed patch the user commits.
- **The overrides file is written only at the owner's request:** Claude, running Dovestar, shows the exact lines and writes them after the owner's yes, holding only what can't be detected. `setup` shows what was detected and asks nothing else.
- **The sprint log is a git trailer** in the release commit, counts only: `Dovestar-Sprint: size=L runs=4 checks=12 rounds=2 minutes=96` (`guard_state.py trailer`). Trailers are git's own format for structured lines at the end of a message (`git interpret-trailers`); Claude Code adds `Co-authored-by` and, in cloud sessions, `Claude-Session` the same way. The `log` skill reads earlier rows with `git log`. The misses and notes are shown in the chat and never saved.
- **Guards enforce boundaries and ask rarely, with no file to tune them:** following Anthropic's advice against approval fatigue (set the boundaries up front and enforce them, as sandboxing does, which cut its permission prompts by 84%), with no Guard modes line a guard runs in one of three tiers. **Deny**, with no question, for the checks that can't be overridden and those in `denyFromStart`: writing a secret (`secrets_in_write`), starting before the plan's yes (`ready_gate`, `ready_gate_agents`), loosening a guard (`guards_not_loosened`), an incomplete brief (`brief_6w1h`). **Block**, a y/N question, only for the hand-over gate (`done_gate`). **Warn** for every other guard, the budgets included. Dovestar's own repository drops its Guard modes lines and runs on the same defaults; an owner who wants a guard otherwise asks for its line.
- **The handoff goes where the next chat can read it, never in the repository:** a Project document in a claude.ai Project, else the plugin's data folder, else (a cloud chat outside a Project) shown in the chat.
- **A Project document write is not a hand-over** for any delivery guard (`delivery_gate`): it is a record kept beside the work, and a handoff lists its open points on purpose. Work is handed over by sending files, publishing artifacts or documents, or writing to GitHub.

## Alternatives

- Keep the overrides file for what detection misses: a published plugin's users wouldn't write it, and it goes stale.
- The sprint log in a file of the project: one more Dovestar file in every repository.
- The sprint log in the plugin's data folder or in auto memory: per machine, so a cloud chat starts without it.
- The sprint log in git notes (`refs/notes/dovestar`): git doesn't push or fetch notes by default, so a fresh clone lacks them, and GitHub doesn't show them.
- Ask the owner each setting once: a round of questions every project pays, and answers kept where?

## Consequences

- A project needs no Dovestar file; one with unusual needs can still have an overrides file, at its owner's request.
- Detection can guess wrong (a script with side effects named `build`, a folder named `lib` that isn't shared); the plan shows the detected facts once a chat, and an overrides section wins.
- The sprint counts are public in a public repository and can't be edited; a correction goes in the next row. A squash merge keeps the line where the squash message keeps the commit messages (GitHub's default), though not as the message's last paragraph, so the `log` skill searches the history for the line rather than reading git's trailers.
- A change's dependents (a package that imports the changed one) are not run while building; the full set at delivery runs every package's checks.
