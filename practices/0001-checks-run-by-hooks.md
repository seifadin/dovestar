# 0001. Checks run by hooks

- **Priority:** Core
- **Category:** tooling
- **Source:** Common engineering practice (git hooks, continuous integration)
- **Applies to:** the team and its tools
- **Applies when:** a project has checks that must pass before work is shared
- **Applies where:** the repository, on commit and push
- **Status:** Accepted
- **Enforced by:** hooks_wired (session-start, warn)

## Practice

- **hooks:** Every check that must pass (lint, tests, generated files, docs) runs automatically from the repository's own hooks: on commit for fast checks, on push for slower ones. A failure stops the commit or push. *(checked by `hooks_wired`; judgment: whether the checks are the right ones, and whether each runs at the right step)*
- **one-command:** Hooks live in the repository and are installed per clone with one documented command. *(checked by `hooks_wired`; judgment: whether the command is documented)*

## Why

Checks run by hand are forgotten under pressure, and checks run only in a remote pipeline report too late, after the change has left the machine.

## How to check

The repository holds its hook scripts and documents how to install them; making a change that breaks a check and committing it is stopped. A hook warns, at the start of a session, when the repository has no hooks installed. That the checks themselves are the right ones stays judgment.
