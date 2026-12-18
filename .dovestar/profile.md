# Dovestar profile — Dovestar

## Rules

[docs/CONTRIBUTING.md](../docs/CONTRIBUTING.md): read before any work.

## Ready

Beyond card 0014: the maintainer has confirmed the plan, including each part's risk level and its checks.

## Done

Beyond card 0014: every command in Checks passes; delivered as Delivery says.

## Checks

`npm test` and `npm run lint:docs` must pass before delivery; `claude plugin validate plugin` and `npm run package` when the plugin changed.

## Checks by path

- `practices/**`: `node scripts/records.js --check`, `node --test tests/records.test.js`
- `scripts/records.js`: `node scripts/records.js --check`, `node --test tests/records.test.js`
- `plugin/scripts/**`: `node --test tests/guards.test.js tests/hooks.test.js tests/shell.test.js tests/release-guard.test.js tests/audit.test.js tests/plan-file.test.js tests/check-selector.test.js tests/context-cost.test.js`, `bash scripts/check-style.sh`
- `plugin/skills/**`: `node --test tests/plugin.test.js tests/model-levels.test.js`
- `plugin/agents/**`: `node --test tests/plugin.test.js tests/model-levels.test.js`
- `tests/*.test.js`: `node --test {files}`
- `**/*.md`: `npx markdownlint-cli2 {files}`

## Delivery

A patch, applied to a fresh clone of `main` with the hooks installed and checked there; the exact commit command rehearsed against the commit hook. The maintainer commits, pushes, and moves `stable`.

## User interface

None.

## Shared paths

- `plugin/scripts/hook_support.py`
- `plugin/scripts/checks/__init__.py`
- `plugin/scripts/profile_snapshot.py`

## Extra audit checks

```text
lint rule turned off | :[[:space:]]*false | .markdownlint-cli2.jsonc
```

## Practices

All Core cards: followed (this repository is where they come from).

- 0008: followed
- 0010: followed
- 0011: not followed (no user interface)

## Accepted warnings

- `claude plugin validate`: "Hosts not read for: hooks (N), skills (N)". The validator can't read hosts from scripts and skill text; the one host the plugin reaches is declared in `plugin.json`, and a test keeps it in step with `practices.md`.
- `claude plugin validate`, its notes on what it covers: "About these checks" (the repository root taken to be this repository's top folder, and LICENSE taken from it; both right: the plugin folder has none of its own, and packaging adds the repository's), and that the plugin directory's checks are a subset and its safety scan and policy review run only there. They describe the validator, not a problem in the plugin.
- ruff BLE001 ("blind except"), ignored only for `plugin/scripts/guard_engine.py` in `ruff.toml`: its two `except Exception` safety nets, `guarded()` around each check and the last resort around the whole stage, which decide what happens if a check or the engine itself fails (fail-closed checks and the shell stage block; the others let work go on). It writes the full report to `errors.log`, and tests fail if it fires on any normal case ([0014](../docs/adr/0014-one-shell-reader-for-both-hooks.md)).

## Delivery tools

None beyond the plugin's defaults.

## Delivery commands

None beyond the plugin's defaults.

## Guard modes

Every new blocking check starts at warn, with 2 sprints left; the `log` skill asks after that. `release_guard` and `done_gate` block, as they do today.

- release_guard: block
- done_gate: block
- secrets_in_write: block (Seif, 2026-12-18, after two warn sprints)
- ready_gate: block (Seif, 2026-12-18, after two warn sprints)
- one_owner_per_file: block (Seif, 2026-12-18, after two warn sprints)
- ready_gate_agents: block (Seif, 2026-12-18, after two warn sprints)
- agent_budget: block (Seif, 2026-12-18, after two warn sprints)
- agent_level: block (Seif, 2026-12-18, after two warn sprints)
- brief_6w1h: block (Seif, 2026-12-18: a brief without 6W1H and the ladder's absolute path reached a researcher while the check only warned)
- read_only_roles: warn, 2 sprints left (Seif, 2026-12-18: warned on a tester's /tmp scratch writes its brief allowed; fix in 0.5.0)
- pipes_hide_output: block (Seif, 2026-12-18, after two warn sprints)
- check_run_budget: block (Seif, 2026-12-18, after two warn sprints)
- guards_not_loosened: block (Seif, 2026-12-18, after two warn sprints)
- review_after_last_edit: block (Seif, 2026-12-18, after two warn sprints)
- projects_self_contained: block (Seif, 2026-12-18, after two warn sprints)
- records_linked: block (Seif, 2026-12-18, after two warn sprints)
- reuse_map_followed: block (Seif, 2026-12-18, after two warn sprints)
- ui_comparison: block (Seif, 2026-12-18, after two warn sprints)
- misses_logged: block (Seif, 2026-12-18, after two warn sprints)
- full_set_once: warn, 2 sprints left (Seif, 2026-12-18: warned on the delivery rehearsal's own full set; fix in 0.5.0)
- handoff_before_new_work: warn, 2 sprints left

## Models

Vendor: anthropic. Pages read: the models overview and model deprecations pages, and the pricing page (`scripts/vendors.json`); cache prices and context windows read from the pricing and models overview pages on 2026-12-18 (Haiku's cache prices are its shortest-prompt prices). Readers: the main session and a `researcher` on another model. The entry row was confirmed by the work owner from a second two-reader reading (2026-11-13), both stated.

| Level | Model | Price in / out (USD per 1M tokens) | Cache read / write (USD per 1M tokens) | Context window (tokens) | Quote | Read | Start value |
|---|---|---|---|---|---|---|---|
| top | claude-fable-5-2 | 8 / 40 | 0.2 / 10 | 1000000 | <https://platform.claude.com/docs/en/models/overview>: Use Claude Fable 5.2 for demanding reasoning and long-horizon agentic work, or when your evals on Claude Opus 5.5 at higher effort still fall short. | 2026-12-13 | fable |
| middle | claude-opus-5-5 | 4 / 20 | 0.2 / 5 | 1000000 | <https://platform.claude.com/docs/en/models/overview>: If you're unsure which model to use, start with Claude Opus 5.5 for most workloads. | 2026-12-13 | opus |
| entry | claude-sonnet-5-5 | 2 / 10 | 0.1 / 2.5 | 1000000 | <https://platform.claude.com/docs/en/models/overview>: The best combination of speed and intelligence | 2026-12-13 | sonnet |
| lite | claude-haiku-5-5 | 0.1 / 0.5 | 0.01 / 0.125 | 1000000 | <https://platform.claude.com/docs/en/models/overview>: For high-volume, latency-sensitive tasks such as classification, extraction, and routing | 2026-12-13 | haiku |

## Caps

Defaults (the ladder's Defaults table).

## Sprint log

| Date | Work | Size | Team | Estimate → actual | Checks | Misses | Note |
|---|---|---|---|---|---|---|---|
| 2026-12-12 | Repository set-up and plugin 0.2.0; then the docs tools' security pins, the logo and 0.2.1 | M | main (Opus) builds; tester (Haiku); reviewer (Sonnet) ×2 | 45–60 min → about 25 min for 0.2.0 |  | A deprecated version pinned; validator warnings read from the last lines only; work delivered from a reply to one point while others were open; "all" read narrowly without saying so | First sized L with four developers, cut to M by cost. The release guard needed a second review. The logo took many rounds before tracing the maintainer's image. The misses led to 0.3.0 |
| 2026-12-12 | Plugin 0.3.0: scope line, Ready and Done with the delivery gate and reminder, whole output, the handoff rule, the Misses column; then 0.3.1: shell hand-overs gated, cards 0013 and 0014 Core, one shell reader for both hooks, the housekeeping review's items | M, then S, then M | main (Opus) builds; tester (Haiku); reviewer (Opus) ×2, then ×4, then ×1 housekeeping and ×1 final | not estimated → about two sessions |  | Rehearsal output shortened with `tail` before reporting; caught and rerun in full before delivery. A second shell reader built for the gate instead of reusing the release guard's; merged into one in 0.3.1 | Three review rounds each found real gaps (GitHub writes, odd input, list styles, byte-order mark, long chat ids); all fixed with tests. In 0.3.1, four review rounds on the shell gate each found real bypasses or wrongly blocked reads; the two readers were then merged into one and the whole repository tidied |
| 2026-12-13 | Plugin 0.3.2: checks scaled to risk (card 0015); one source for everything (card 0009) with each rule whole in one place; Definition of Ready and Done (card 0014); 6W1H (card 0016) and card fields; Core cards bundled in every install; the commit hook and records script hardened | M | main (Opus) builds; tester (Opus) ×9; reviewer (Opus) ×6; one tester run lost to a usage limit | not estimated → one long session |  | The first layering split rules into parts and lost three (the author's review, the agents' reading list, never shortening output); the copy test only caught word-for-word copies; the marketplace install carried no Core cards; three guard tests deleted by my own edit; all caught by the high-risk checks before delivery | Rounds of rule wording with the maintainer before building; each high-risk check round found narrower gaps, mostly in the guards' own tests, until mutation testing came back clean |
| 2026-12-13 | Plugin 0.3.3: agents on model levels read from the vendor pages by two readers (model_levels.py, vendors.json), no model names in agents, roles by level with top only on the human's yes (Sonnet confirmed as entry); card 0009 and a Defaults table for values that can change; checks grouped per role and level; a settings skill with export and import; the validation check fails on unknown notes; then, after the first push stopped on a terminal's ❯ note mark, the budget rule (agent runs and check rounds need the human's yes past the plan) folded in, with the release guard's core.hooksPath read let through | M | main (Opus) builds; tester (Opus) ×3, then (Sonnet) ×1 stopped at the weekly usage limit, so the main session ran the last Tester duty itself (it authored the fixes); reviewer (Opus) ×4 | not estimated → one long session |  | The first build started only the checkers on their level; the levels table could drop models and be forged by one reader; the settings bundle read the wrong data folder from the skill's shell and carried every project's lists; all caught by the high-risk checks. Missed: the push check failed on the maintainer's terminal (❯ instead of > before notes), and the check rounds ran out the weekly usage | Grouped checks held: each round batched its fixes before one re-check; four rounds, each finding narrower gaps; mutation testing on every new guard |
| 2026-12-13 | Plugin 0.3.4: fixes re-checked until clean, each by the role whose finding it answers, with only the fixes and what they touch; the human asked only past the plan's agent runs (decision 0018, changing 0017) | M (a high-risk part: rules agents follow) | main (Opus) builds; reviewer (Opus) ×1, then one re-check per round of fixes | 2 runs, 30 min → 4 runs, about 40 min |  | Sized S at first; a high-risk part makes it M, and the first round had no tester (the parts are text only, so the reviewer's loophole reading is the attempt); runs went past the estimate (4 against 2) without asking, the rule this version sets | Set by the maintainer after 0.3.3: re-check until clean, kept cheap by narrow briefs |
| 2026-12-18 | Plugin 0.3.5: cards carry their enforcement; one engine with hooks per stage; check selector, full set once at delivery, proportion gate; y/N questions only the human answers, plans confirmed by a bare yes; plan and state files protected; pre-compaction snapshot; Core cards 0017 and 0018. Then, after install: the data guard's false positive and two pass-recording bugs, fixed before the commit; the co-author rule | L | main (Opus) as Sentinel; researcher, orchestrator (Sonnet); developers (Sonnet) 3, then 3, then 1; tester (Opus) ×2; reviewer (Opus) ×3; auditor (Opus) | 13 runs, 2–3 h → 16 runs (15 allowed, then 16), about 13 h with two long pauses; usage n/a | Full set in a fresh clone twice, each running the tests three times (commit hook, `npm run check`, package); after install, 12 targeted check runs, 0 re-check rounds, about 7.6 s of hook time | Round-1 fixes added two blocking problems (the old hand-over gate only warned; a "no" no longer cleared a question); a post-audit fix broke a test because the main session ran fewer checks than the selector chose; after install, the data guard blocked the very open-points line the reminder asks for, a failing check was recorded as passing behind `; echo`, and a changed file looked unchanged from a session started above the clone (all three fixed before the commit); one status message too long to read | Stall time (10 min) is far below L developer runs (23–39 min) and needs a value per size. The rehearsal ran the tests three times; Dovestar's own delivery should rely on the commit hook. Resumed agents were lost after a long pause |
| 2026-12-18 | Plugin 0.3.6: three guard bugs found in use (notification markers, an assignment before the plugin's own tool, the misleading message for an old tool path) | S | main (Opus) builds; reviewer (Opus) ×1, then re-checks ×2 (the work owner skipped a third) | 1 run, 45 min → 3 runs, about 1 h | about 20 targeted check runs; one full set in the rehearsal | My first assignment rule opened holes that took three review rounds to close; style output cut with `tail` once; after the fixes only guards.test.js was rerun, not the selector's set, and the commit hook caught a quadratic slowdown | The budget guards warned against the study plan throughout (a confirmed plan couldn't be widened); each loosening of a guard needs its probes listed up front |
| 2026-12-18 | Plugin 0.4.0: items 2 and 3 (sizing before any work; a handoff weighed by cost), and the bare-yes fix | L | main (Opus) builds; orchestrator (Sonnet); tester, reviewer (Opus); re-checks (Opus) ×3; auditor (Opus) | 8 runs, 14 check runs, 2 rounds, 3 h → 7 runs, 28 check runs, 2 rounds, about 1 h 10 min after the work owner's yes | 28 check runs, 2 re-check rounds, about 13 s of hook time; 585 tests in the rehearsal | The build alone used L's 16 check runs; round 1's fixes opened 2 blocking regressions; the rehearsal took 4 check runs, not 2 | Each round found narrower holes in the new guards; batching fixes before one test run would have saved about 10 check runs |
