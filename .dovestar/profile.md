# Dovestar profile — Dovestar

Only the settings Dovestar can't detect in this repository (decision 0025): everything else comes from the plugin's built-in values and from the repository's own files.

## Checks

`npm run check` must pass before delivery; `npm run package` when the plugin changed (the full set the repository's own files don't name).

## Checks by path

- `practices/**`: `node scripts/records.js --check`, `node --test tests/records.test.js`
- `scripts/records.js`: `node scripts/records.js --check`, `node --test tests/records.test.js`
- `plugin/scripts/**`: `node --test tests/limits-of-reading.test.js tests/guards.test.js tests/hooks.test.js tests/shell.test.js tests/release-guard.test.js tests/audit.test.js tests/plan-file.test.js tests/check-selector.test.js tests/context-cost.test.js tests/project-facts.test.js tests/hook-estimates.test.js tests/hosts.test.js tests/sources.test.js tests/vulnerabilities.test.js tests/awake.test.js`, `bash scripts/check-style.sh`
- `plugin/scripts/pushes_off.py`: `node --test tests/host-copilot.test.js tests/host-codex.test.js tests/host-gemini-cli.test.js tests/host-grok.test.js tests/host-grok-desktop.test.js tests/live-hosts.test.js`
- `plugin/scripts/hosts/**`: `node --test tests/host-copilot.test.js tests/host-codex.test.js tests/host-gemini-cli.test.js tests/host-grok.test.js tests/host-grok-desktop.test.js tests/host-antigravity.test.js`
- `plugin/scripts/site_writes/**`: `node --test tests/github-writes.test.js tests/site-writes.test.js`
- `server/**`: `node --test tests/server.test.js`, `bash scripts/check-style.sh`
- `plugin/skills/**`: `node --test tests/plugin.test.js tests/model-levels.test.js`
- `plugin/agents/**`: `node --test tests/plugin.test.js tests/model-levels.test.js`
- `plugin/hooks/**`: `node --test tests/hosts.test.js tests/hook-estimates.test.js tests/limits-of-reading.test.js`, `bash scripts/check-plugin.sh`
- `plugin/.claude-plugin/**`: `node --test tests/plugin.test.js`, `bash scripts/check-plugin.sh`
- `plugin/.mcp.json`: `node --test tests/plugin.test.js`, `bash scripts/check-plugin.sh`
- `scripts/*.sh`: `node --test tests/repo-scripts.test.js`, `bash scripts/check-style.sh`
- `scripts/relative-links.js`: `node --test tests/repo-scripts.test.js`
- `scripts/github-writes.js`: `node --test tests/github-writes.test.js`
- `scripts/site-writes.js`: `node --test tests/site-writes.test.js`
- `scripts/live-hosts.js`: `node --test tests/live-hosts.test.js`
- `tests/guard-helpers.js`: `node --test tests/guards.test.js tests/hooks.test.js tests/limits-of-reading.test.js`
- `tests/hook-estimates.js`: `node --test tests/hook-estimates.test.js`
- `tests/*.test.js`: `node --test {files}`
- `**/*.md`: `npx markdownlint-cli2 {files}`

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

- `claude plugin validate`: "Hosts not read for: hooks (N), skills (N)". The validator can't read hosts from scripts and skill text; the hosts the plugin reaches are declared in `plugin.json`, and a test keeps them in step with its files.
- `claude plugin validate`, its notes on what it covers: "About these checks" (the repository root taken to be this repository's top folder, and LICENSE taken from it; both right: the plugin folder has none of its own, and packaging adds the repository's), and that the plugin directory's checks are a subset and its safety scan and policy review run only there. They describe the validator, not a problem in the plugin.
- ruff BLE001 ("blind except"), ignored only for `plugin/scripts/guard_engine.py` in `ruff.toml`: its two `except Exception` safety nets, `guarded()` around each check and the last resort around the whole stage, which decide what happens if a check or the engine itself fails (fail-closed checks and the shell stage block; the others let work go on). It writes the full report to `errors.log`, and tests fail if it fires on any normal case ([0014](../docs/adr/0014-one-shell-reader-for-both-hooks.md)).
