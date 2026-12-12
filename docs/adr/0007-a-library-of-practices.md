# 0007. A library of practices

- **Date:** 2026-12-12
- **Status:** Accepted
- **Topic:** practices

## Context

Each project relearns the same lessons. Dovestar should bring proven ways of working to a project the way an experienced engineer would, and keep learning.

## Decision

Practices are short cards, in the shape of decision records, kept in `practices/`. Each has a priority (Core, Recommended, Situational), a category and an "Applies when" line. Core cards are bundled into the packaged plugin; the others live only in the library. The plugin carries no list of the library's cards: it reads the library's generated `index.json` when planning or setting up, searches it by category, priority and "Applies when", and reports what it found. When the library can't be reached, it works from the Core cards alone and says so.

## Alternatives

- Every card bundled with the plugin: the plugin grows with every card, and a new card needs a new release.
- A list of all cards in the plugin: two places to keep in step.
- Rules only, no library: nothing to search when a project needs more.

## Consequences

- A new card reaches every user once it is on `stable`, with no plugin release.
- `setup` checks a project against the cards; `log` proposes new cards from generic lessons, sent only after the human confirms.
