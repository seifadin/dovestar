# 0010. Projects stay self-contained

- **Date:** 2026-12-12
- **Status:** Accepted
- **Topic:** repo

## Context

Dovestar was first built while working on another project, and could easily absorb that project's names, files and rules, or have that project depend on its files.

## Decision

Each project stays self-contained. Dovestar's repository names no other project; projects that use Dovestar keep their own rules in full and use it only as a tool. Lessons cross over only as generic practice cards. A commit check flags the names in each maintainer's local, uncommitted list of other projects.

## Alternatives

- Shared rules between projects: they break together and leak private details.
- A committed list of names to block: it would itself name the projects.

## Consequences

- Each repository can be read, changed and released alone.
- The same rule is practice card 0007.
