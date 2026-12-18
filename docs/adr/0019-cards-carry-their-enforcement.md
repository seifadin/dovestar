# 0019. Cards carry their enforcement

- **Date:** 2026-12-18
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0013](0013-the-sentinel-on-every-request.md) and [0015](0015-where-each-rule-lives.md). In 0.3.3 and 0.3.4 the cost rules (the budget, the caps, "cost before speed") were text only, and the weekly usage ran out: the full set of checks ran after every small edit, and nothing in the work noticed. Only the release guard and the delivery gate were enforced, and both held. The rules had no sense of proportion, and a rule that depends on recall fails when the work is busy.

## Decision

- **Each practice card names its own guards.** One metadata line per guard, `Enforced by: <check> (<stage>, <mode>)`, or exactly `none (judgment)` for a card no check can enforce. The card's prose stays for people; the line is for the hooks. Card [0017](../../practices/0017-mechanical-safeguards-over-remembered-rules.md) states the principle.
- **The cards are the one source.** `scripts/records.js` reads the lines, writes them into `practices/index.json`, and generates `plugin/scripts/guards.json` from every Accepted card. It fails when a card has no line, mixes `none (judgment)` with a check, names a stage `plugin/scripts/stages.json` doesn't list, or shares a check name with another card.
- **Stages.** The stages are fixed points of the work, each tied to one hook event, and listed once in `stages.json`. One thin hook per stage (`guard.sh <stage>`) runs only that stage's guards, in the order of `guards.json`, through one shared engine that holds the checks. A guard runs when its card is Core, or when the project's profile says it follows the card; nothing in the code names a card.
- **One plan file and one state file per chat** hold what every guard needs to read: the confirmed plan, its files and owners, and the counts of agents, check runs and rounds. Only the user's own message confirms a plan.
- **Values the guards read are data.** The settings' defaults and the allowance table live in `plugin/scripts/defaults.json`; the ladder's two tables are generated from it, as card [0010](../../practices/0010-generated-files-checked.md) asks.

## Alternatives

- One hook that goes through every card: it would run every check on every action, slow the work, and so spend the usage it was meant to protect.
- A separate script for each guard: the hook wiring, the failing and the logging would be written again for each one, and no test could prove that every card has its guard.
- Keep the rules as text and add reminders: that is what failed.

## Consequences

- Adding a guard is a card line and a function of that name; a test fails when either is missing.
- A guard's stage, mode and card are read from one generated file, so they can't drift from the cards.
- The older three hook wrappers are replaced by the stage hooks; their checks move into the engine.
- What no check can enforce stays text, and the card says so.
