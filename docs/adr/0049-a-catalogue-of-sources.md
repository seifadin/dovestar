# 0049. A catalogue of sources

- **Date:** 2026-12-25
- **Status:** Accepted
- **Topic:** plugin

## Context

Design choices are meant to rest on recognised standards, and a plan named them from the assistant's memory. Memory is a poor library: an edition goes out of date, and a licence is guessed.

## Decision

- **A catalogue, as data** (`catalogue.json`): one entry for each standard, guide or body of knowledge, with its link, its licence in a sentence, and when both were last looked at.
- **Labels, not a search:** the practice cards' own (category, applies to, when, where), the 18 knowledge areas of SWEBOK Guide 4.0 as shelves, and the scale of the work (one person, a small team, an organisation).
- **A module that gives the few that fit,** three unless more are asked for. The assistant reads those and names them in the plan.
- **A licence is obeyed, not only shown:** an entry whose publisher allows no use with an AI tool (ISO) or no use beyond reading on its site (SAFe) is a link for the user alone.
- **No adapter yet.** An entry names an MCP server where one exists. An adapter is written when reading a source through its server is shown to pay off.

## Where

`plugin/scripts/sources/`, `plugin/skills/plan/SKILL.md`, `plugin/skills/plan/references/practices.md`, `plugin/.claude-plugin/plugin.json`, `tests/sources.test.js`.

## Alternatives

- The sources as practice cards: a card is a rule with a way to check it, and a book is neither.
- The catalogue online, like the cards: one more request for a small list, and nothing where there is no network.
- Text of the sources in the plugin: SWEBOK's and ISO's licences don't allow it.

## Consequences

- A new source comes with a release. Links and licences are looked at again then, and the entry carries the date.
- Which entry fits stays judgment: the labels narrow the choice and don't make it.
