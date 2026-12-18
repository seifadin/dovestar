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

## Caps

Defaults (the ladder's Defaults table).

## Sprint log

In [sprint-log.md](sprint-log.md).
