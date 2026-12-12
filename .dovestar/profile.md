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

## Accepted warnings

- `claude plugin validate`: "Hosts not read for: hooks, skills". The validator can't read hosts from scripts and skill text; the one host the plugin reaches is declared in `plugin.json`, and a test keeps it in step with `practices.md`.

## Delivery tools

None beyond the plugin's defaults.

## Caps

3 agents at once; models as in each agent's file; stall time 10 minutes.

## Sprint log

| Date | Work | Size | Team | Estimate → actual | Misses | Note |
|---|---|---|---|---|---|---|
| 2026-12-12 | Repository set-up and plugin 0.2.0; then the docs tools' security pins, the logo and 0.2.1 | M | main (Opus) builds; tester (Haiku); reviewer (Sonnet) ×2 | 45–60 min → about 25 min for 0.2.0 | A deprecated version pinned; validator warnings read from the last lines only; work delivered from a reply to one point while others were open; "all" read narrowly without saying so | First sized L with four developers, cut to M by cost. The release guard needed a second review. The logo took many rounds before tracing the maintainer's image. The misses led to 0.3.0 |
