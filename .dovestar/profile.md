# Dovestar profile — Dovestar

## Rules

[docs/CONTRIBUTING.md](../docs/CONTRIBUTING.md): read before any work.

## Checks

`npm test` and `npm run lint:docs` must pass before delivery; `claude plugin validate plugin` and `npm run package` when the plugin changed.

## Delivery

A patch, applied to a fresh clone of `main` with the hooks installed and checked there; the exact commit command rehearsed against the commit hook. The maintainer commits, pushes, and moves `stable`.

## User interface

None.

## Extra audit checks

```text
lint rule turned off | :[[:space:]]*false | .markdownlint-cli2.jsonc
```

## Practices

All Core cards: followed (this repository is where they come from).

## Caps

3 agents at once; models as in each agent's file; stall time 10 minutes.

## Sprint log

| Date | Work | Size | Team | Estimate → actual | Note |
|---|---|---|---|---|---|
| 2026-12-12 | Repository set-up and plugin 0.2.0; then the docs tools' security pins, the logo and 0.2.1 | M | main (Opus) builds; tester (Haiku); reviewer (Sonnet) ×2 | 45–60 min → about 25 min for 0.2.0 | First sized L with four developers, cut to M by cost. The release guard needed a second review. Two misses: a deprecated version pinned, and validator warnings not read in full (now a push check and proposed card 0012). The logo took many rounds before tracing the maintainer's image |
