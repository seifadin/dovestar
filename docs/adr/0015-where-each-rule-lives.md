# 0015. Where each rule lives

- **Date:** 2026-12-13
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0002](0002-nine-roles-that-scale.md) (the ladder holds the roles and their rules) and [0013](0013-the-sentinel-on-every-request.md) (the Sentinel's rules are kept in the ladder's limits). The same rules had come to be written in several places: the ladder's rule 1 repeated practice card 0004, its limits repeated cards 0006, 0007, 0012, 0013 and 0014, eight agent files carried the same block of rules, and skills restated the ladder. Moving text to pointers also showed a second harm: a rule split into parts across files lost a part on the way. Copies drift, and a long list of near-repeated rules gets skimmed.

## Decision

Each rule is whole in one place, and everywhere else points to it ([card 0009](../../practices/0009-one-source-for-everything.md)):

- The Core practice cards hold the principles. `scripts/records.js` writes them into the plugin's `skills/plan/references/practices/`, so every install carries them ([0007](0007-a-library-of-practices.md)), and they apply to every project.
- The ladder holds Dovestar's own rules: its roles, sizes, staffing and hooks. Where a card holds the principle, the ladder names the card and adds nothing to it. What every agent must do is in its "Every agent" section.
- The skills and the agent files point to the ladder and the cards rather than restating them.

A test fails when a run of words from an Accepted card or the ladder appears in another Markdown file of the plugin, or when two of them share one; each case has a planted copy it must catch. The reminder hook's text is the one exception (below), so the plugin's scripts are not compared.

## Alternatives

- Keep each rule where it is used: easier to read in one file, but the copies had already drifted.
- One file for every rule, cards included: the cards must stand alone, since projects adopt them without Dovestar.

## Consequences

- A rule is changed in one place; everything else follows it.
- An agent reads its brief, then the ladder's "Every agent" section, which sends it to the Limits and the Core cards, before acting; the release guard still enforces "never commit" whatever an agent reads.
- The reminder hook is the one place that repeats rules, one bullet each naming its card, because its output must carry them into every turn; it names no rule that isn't in a card or the ladder.
