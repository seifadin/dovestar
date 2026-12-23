# 0037. Nx and Turborepo select their own tasks

- **Date:** 2026-12-23
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0028](0028-test-selection-as-ports-and-adapters.md), which left these two providers for later. Until now a change ran the scripts of the nearest package, and the packages that depend on it only at delivery.

## Decision

`selection/monorepo.py` holds both providers. Where the root has the tool's config and declares the tool, a change runs one command of the tool's own:

- Nx: `NX_HEAD= npx nx affected -t <tasks> --base=HEAD --output-style=static`. With a base and no head, Nx reads staged, unstaged and untracked files. `NX_HEAD` is emptied, since a CI job that sets it makes Nx compare commits only.
- Turborepo: `npx turbo run <tasks> --filter='...[HEAD]'`, which needs no main branch, unlike `--affected`.

Without a commit to compare with, the command runs every package. A script the tool runs itself is dropped from the nearest-package rules (`replaces` in a rule); any other keeps its rule. The whole set at delivery stays whole, with the Nx tasks no package script holds added.

## Alternatives

- `nx affected --uncommitted --untracked`: Nx takes only the first of the two.
- `turbo --affected`: it compares with the main branch, which a shallow checkout or another branch name breaks.

## Consequences

- What each provider can't do is written in the module: Turborepo 1 misses files with non-ASCII names, and Nx targets are read for Nx's own plugins only. A package the reading is unsure of keeps its own scripts beside the tool.
- Run for real while built: turbo 1.13.4 and 2.11.17, nx 24.1.1. Lists of pnpm, Yarn and Lerna workspaces are covered by tests of the reading, not by real installs.
- This part and the progress line were each built twice, by a middle and an entry model from one brief, and judged by tests neither saw. The result is in the release's commit message and the sprint's record, not a rule: one pair of parts is too little to change a level.
