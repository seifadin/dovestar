# 0052. Every card comes with the plugin

- **Date:** 2026-12-25
- **Status:** Accepted
- **Topic:** practices

## Context

Changes [0007](0007-a-library-of-practices.md), [0008](0008-library-on-github.md) and [0048](0048-the-library-is-read-from-main.md). Only the Core cards came with the plugin; the plan and setup skills read the others from this repository's `main`. A card tells Claude how to work, so a push to `main` changed what every install does at once, with no release, and so would anyone who got into the repository. [The policy of Anthropic's plugin directory](https://support.claude.com/en/articles/13145358-anthropic-software-directory-policy) bars skills from having Claude pull instructions from outside sources. Three of the 23 cards were not bundled.

## Decision

- Every Accepted card, whatever its priority, is generated into the plugin. The priorities keep their meaning: a Recommended or Situational card is used where it fits, and its guards run only where the project follows it.
- The plugin reads no card from the internet, and declares no host for it.
- From 0048 stays: `main` holds only finished releases, each with a tag `vX.Y.Z`, and the manifest links to the privacy page on it.
- A project may still name a library of its own in its overrides file: that address is its owner's choice.

## Where

`scripts/records.js`, `scripts/package-plugin.sh`, `plugin/skills/plan/references/practices.md`, `plugin/skills/setup/SKILL.md`, `plugin/agents/explorer.md`, `plugin/.claude-plugin/plugin.json`, `docs/CONTRIBUTING.md`.

## Alternatives

- Read the cards at the installed version's tag: it still needs the network for three short files, and a tag can be moved.
- Keep reading `main`: a card reaches users sooner, without the review a release gets.

## Consequences

- A new card needs a release to reach users.
- A version works the same offline, and always by the cards it was tested with.
- `index.json` stays, as the form a project's own library has.
- The browser server carries the three cards too.
