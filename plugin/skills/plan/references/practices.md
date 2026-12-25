# Practices

A practice is a short card: one way of working that has proven itself, why it holds, and how to check that a project follows it. Cards have one of three priorities:

| Priority | Meaning | Where it lives |
|---|---|---|
| **Core** | Every project should follow it | Bundled with the plugin, in `practices/` next to this file, and in the library |
| **Recommended** | Most projects gain from it | The library only |
| **Situational** | Helps when its Applies fields match the work | The library only |

The plugin carries no list of the library's cards. It knows the library exists, reads the library's index when it needs to, and reports what it found.

## The library

- **Index:** `https://raw.githubusercontent.com/seifadin/dovestar/main/practices/index.json`, a list of cards, each with its `number`, `title` and `file`, and the card format's fields (below) in camelCase; `enforcedBy` lists a card's guards as `check`, `stage` and `mode`, and is empty for a card that says `none (judgment)`.
- **A card:** the same address with `index.json` replaced by the card's `file`.
- A project may name another library in its profile (a fork, a company's own); use that address instead.

## Using it

1. **Core first.** Read the bundled cards in `practices/` next to this file. If that folder is missing, read the Core cards from the library.
2. **Search.** Fetch the index; keep the cards whose `status` is `Accepted`, then pick by `category`, and by whether `appliesTo`, `appliesWhen` and `appliesWhere` match the project, the people or agents and the work at hand. Read only the cards you pick.
3. **Report.** For each card that applies: its number and title, whether the project already follows it (and the evidence), and, if not, what adopting it would take. Never adopt a practice on your own: the human decides, and the decision is recorded in the profile.

If the library can't be reached, say so in one line and work from the bundled Core cards alone.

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
