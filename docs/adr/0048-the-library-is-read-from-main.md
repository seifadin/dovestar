# 0048. The library is read from main

- **Date:** 2026-12-25
- **Status:** Superseded by [0052](0052-every-card-comes-with-the-plugin.md)
- **Topic:** practices

## Context

Refines [0007](0007-a-library-of-practices.md) and [0008](0008-library-on-github.md), under which the library was served from a `stable` branch that the owner moved after each release. Work reaches `main` only as a finished release, so moving `stable` was one more step after every push, and the owner sees no use in it.

## Decision

- The index and the cards are read from `main`, and so is the privacy page the manifest links to.
- Each release has a tag, `vX.Y.Z`, which names its commit.
- The `stable` branch is deleted once 0.10.0 is installed: a plugin before it reads its cards from there.

## Where

`plugin/skills/plan/references/practices.md`, `plugin/.claude-plugin/plugin.json`, `tests/plugin.test.js`, `docs/ARCHITECTURE.md`, `docs/CONTRIBUTING.md`.

## Alternatives

- Keep `stable`: a second branch to move by hand, for the same commit.
- Read the cards at the installed version's tag: a new card would need a plugin release to reach anyone, which 0007 set out to avoid.

## Consequences

- A card reaches users with the push that makes it `Accepted`. One still being written stays `Proposed`, which the search leaves out.
- A plugin older than 0.10.0 can't reach the library once `stable` is gone, and works from its bundled Core cards.
