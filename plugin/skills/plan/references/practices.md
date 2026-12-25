# Practices

A practice is a short card: one way of working that has proven itself, why it holds, and how to check that a project follows it. Cards have one of three priorities:

| Priority | Meaning |
|---|---|
| **Core** | Every project should follow it |
| **Recommended** | Most projects gain from it |
| **Situational** | Helps when its Applies fields match the work |

Every card comes with the plugin, in `practices/` next to this file. Nothing is read from the internet for them.

## A project's own library

A project may keep a library of its own (a company's, say). Only when its profile's Practices section gives one's address, read that library's cards too, since the project's owner chose it; where the two disagree, the owner's stands, but for the limits no project can loosen (ladder, Limits that always hold).

- **Index:** the address given, an `index.json`: a list of cards, each with its `number`, `title` and `file`, and the card format's fields (below) in camelCase; `enforcedBy` lists a card's guards as `check`, `stage` and `mode`, and is empty for a card that says `none (judgment)`.
- **A card:** the same address with `index.json` replaced by the card's `file`.

## Using it

1. **Core first.** Read the cards in `practices/` whose Priority is Core.
2. **The others.** Read the header of each card that is Recommended or Situational, and keep those whose Applies to, when and where match the project, the people or agents and the work at hand. In a project's own library, pick the same way from its index, among the cards whose `status` is `Accepted`.
3. **Report.** For each card that applies: its number and title, whether the project already follows it (and the evidence), and, if not, what adopting it would take. Never adopt a practice on your own: the human decides, and the decision is recorded in the profile.

If a project's own library can't be reached, say so in one line and work from the cards that came with the plugin.

## Sources beyond the cards

The catalogue of standards, guides and bodies of knowledge comes with the plugin (`scripts/sources/catalogue.json`), shelved by the cards' labels, SWEBOK's knowledge areas and the scale of the work; the `plan` skill says how to ask it.

## Proposing a new card

A lesson becomes a card only when it is generic: true for projects in general, with no project's names, files or rules in it. Draft it in the card format (below), show it to the human, and deliver it to the library's repository the way that repository's contributing guide says. Never send it unconfirmed.

## Card format

A card answers 6W1H (card 0016), in these fields and sections:

```markdown
# NNNN. Title in a few words

- **Priority:** Core | Recommended | Situational
- **Category:** process | review | testing | security | docs | release | tooling
- **Source:** a named standard or method, or "Learned in project work"
- **Applies to:** …
- **Applies when:** …
- **Applies where:** …
- **Status:** Proposed | Accepted | Retired
- **Enforced by:** <check> (<stage>, block | warn)   (one line for each guard; a stage is one in `scripts/stages.json`)
- **Enforced by:** none (judgment)   (instead, when no check can enforce the card)

## Practice

- **<name>:** <the condition, with its exceptions> *(checked by `<check>`, `<check>`; judgment: <what no check can tell>)*

## Why

…

## How to check

…
```

The Practice section holds the rule once, as conditions: one list line for each, with a name of its own in the card and a mark that names its checks, or says why it is judgment, or both. Every condition is required; an exception is written in it, or there is none. A check on an Enforced-by line stands on at least one condition. (Decision 0045.)
