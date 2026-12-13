# Dovestar profile — Dovestar

## Rules

[docs/CONTRIBUTING.md](../docs/CONTRIBUTING.md): read before any work.

## Ready

Beyond card 0014: the maintainer has confirmed the plan, including each part's risk level and its checks.

## Done

Beyond card 0014: every command in Checks passes; delivered as Delivery says.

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

- `claude plugin validate`: "Hosts not read for: hooks (N), skills (N)". The validator can't read hosts from scripts and skill text; the one host the plugin reaches is declared in `plugin.json`, and a test keeps it in step with `practices.md`.
- `claude plugin validate`, its notes on what it covers: "About these checks" (the repository root taken to be this repository's top folder, and LICENSE taken from it; both right: the plugin folder has none of its own, and packaging adds the repository's), and that the plugin directory's checks are a subset and its safety scan and policy review run only there. They describe the validator, not a problem in the plugin.
- ruff BLE001 ("blind except"), ignored for these three files in `ruff.toml`: the last-resort `except Exception` in `release_guard.py`, `delivery_gate.py` and `prompt_reminder.py`. Each is a hook's safety net, which decides what happens if the hook itself fails (the guard blocks; the gate and the reminder let work go on); it writes the full report to `errors.log`, and tests fail if it fires on any normal case ([0014](../docs/adr/0014-one-shell-reader-for-both-hooks.md)).

## Delivery tools

None beyond the plugin's defaults.

## Delivery commands

None beyond the plugin's defaults.

## Caps

3 agents at once; models as in each agent's file, except where the ladder's Checks by risk sets one; stall time 10 minutes.

## Sprint log

| Date | Work | Size | Team | Estimate → actual | Misses | Note |
|---|---|---|---|---|---|---|
| 2026-12-12 | Repository set-up and plugin 0.2.0; then the docs tools' security pins, the logo and 0.2.1 | M | main (Opus) builds; tester (Haiku); reviewer (Sonnet) ×2 | 45–60 min → about 25 min for 0.2.0 | A deprecated version pinned; validator warnings read from the last lines only; work delivered from a reply to one point while others were open; "all" read narrowly without saying so | First sized L with four developers, cut to M by cost. The release guard needed a second review. The logo took many rounds before tracing the maintainer's image. The misses led to 0.3.0 |
| 2026-12-12 | Plugin 0.3.0: scope line, Ready and Done with the delivery gate and reminder, whole output, the handoff rule, the Misses column; then 0.3.1: shell hand-overs gated, cards 0013 and 0014 Core, one shell reader for both hooks, the housekeeping review's items | M, then S, then M | main (Opus) builds; tester (Haiku); reviewer (Opus) ×2, then ×4, then ×1 housekeeping and ×1 final | not estimated → about two sessions | Rehearsal output shortened with `tail` before reporting; caught and rerun in full before delivery. A second shell reader built for the gate instead of reusing the release guard's; merged into one in 0.3.1 | Three review rounds each found real gaps (GitHub writes, odd input, list styles, byte-order mark, long chat ids); all fixed with tests. In 0.3.1, four review rounds on the shell gate each found real bypasses or wrongly blocked reads; the two readers were then merged into one and the whole repository tidied |
| 2026-12-13 | Plugin 0.3.2: checks scaled to risk (card 0015); one source for everything (card 0009) with each rule whole in one place; Definition of Ready and Done (card 0014); 6W1H (card 0016) and card fields; Core cards bundled in every install; the commit hook and records script hardened | M | main (Opus) builds; tester (Opus) ×9; reviewer (Opus) ×6; one tester run lost to a usage limit | not estimated → one long session | The first layering split rules into parts and lost three (the author's review, the agents' reading list, never shortening output); the copy test only caught word-for-word copies; the marketplace install carried no Core cards; three guard tests deleted by my own edit; all caught by the high-risk checks before delivery | Rounds of rule wording with the maintainer before building; each high-risk check round found narrower gaps, mostly in the guards' own tests, until mutation testing came back clean |
