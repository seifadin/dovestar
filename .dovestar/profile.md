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
