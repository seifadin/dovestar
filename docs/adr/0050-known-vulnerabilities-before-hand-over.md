# 0050. Known vulnerabilities are looked up before hand-over

- **Date:** 2026-12-25
- **Status:** Accepted
- **Topic:** plugin

## Context

Nothing in Dovestar looked at the packages a change brings in. Many services know of published vulnerabilities, and each project has other ones at hand, so the pattern of [0028](0028-test-selection-as-ports-and-adapters.md) and [0030](0030-a-host-port.md) applies: one place that asks, and an adapter for each.

## Decision

- **One module, three adapters** (`plugin/scripts/vulnerabilities/`): OSV.dev for every kind of package, with no key; npm's list, for npm's packages with a scope, and for its others where OSV.dev can't be reached; and Dependabot's alerts, read with the user's own `gh`.
- **The work stops only for what the change adds and what is serious:** High or Critical on FIRST's scale for CVSS, or malware. The owner then decides, since accepting a risk is his; his yes covers what the question named, for that plan, and nothing found later. What was there before, and what has a lower or no level, is reported.
- **Before the change** is the commit where the work left the remote's default branch, so a change stays one after it is committed, and after its own branch is pushed. Where no remote's default branch is known, it is the last commit before the plan's first yes; with no plan, where the work left its upstream branch, else the last commit. A new version of a package with the same old fault adds nothing.
- **The command asks, the guard only reads.** `guard_state.py vulnerabilities` keeps its result in the chat's state, tied to the text of the lock files. A hand-over with other lock files than those is stopped with no question, and Claude runs it again. No hook waits for a service.
- **No answer is never a clean answer.** A service that can't be reached, a package not looked up and a lock file not read are each said. They don't stop the work: some places have no way out to OSV.dev, and a stop there would be answered yes without reading.
- **Only public names leave the computer:** a package is sent when its lock file shows that it comes from the public registry. A `requirements` file doesn't show it: pip takes its index from that file, from the ones it includes and from settings on any computer, and three rounds of checks each found another way for a private name to get out past a reader of it. So its packages are named as not looked up. npm reads the public address in a lock file as whichever registry is set, so npm itself is asked for its settings (`npm config get`), since a reader of its files missed some in two rounds; where it can't tell, its packages are held back. On npm's registry a private package always has a scope ([npm, About scopes](https://docs.npmjs.com/about-scopes)) and the lock file doesn't say that it is private, so packages with a scope are asked about at npm only, which holds their names already. npm's list is asked directly, since `npm audit` sends every name. On by default, with a notice in each run and a line that turns it off.
- **A service's own words are not repeated.** The output is read by an assistant, so only identifiers and levels in a known form go into it, never a title that a stranger wrote. An identifier in another form is shown as a digest.
- **Dependabot is turned on by the user.** Where its alerts are off, the page and the command are shown. A login that may not see them, as a Codespace's own may not, is said to be that, never "off".

## Where

`plugin/scripts/vulnerabilities/`, `plugin/scripts/guard_state.py`, `plugin/scripts/checks/delivery.py`, `plugin/scripts/profile_snapshot.py`, `plugin/scripts/defaults.json`, `practices/0023-known-vulnerabilities-checked-before-hand-over.md`, `plugin/skills/run/SKILL.md`, `docs/PRIVACY.md`, `tests/vulnerabilities.test.js`.

## Alternatives

- OSV-Scanner or another tool: a program to install, for each system.
- Stop for every vulnerability in the project: each change would wait for a fault it didn't cause.
- Ask first whether names may be sent: one more question in every project; the notice and the line that turns it off are there instead.
- Ask from the hook: a stage has nine seconds, and a slow service would stop the work.

## Consequences

- Lock files read: npm's, `poetry.lock`, `uv.lock` and `Cargo.lock` (the last three with Python 3.11 or later). Others are named as not read; each is a reader to add. Go's is left out, since it doesn't show which module is private.
- A record with only a CVSS 4 score and no level of its database's own counts as unknown, and is reported.
- GitLab's scanning has no adapter: it is in its Ultimate tier only.
- The check turned off while a plan confirmed with it on is under way: where lock files changed and were not looked up since, the hand-over asks once, because the plan's yes counted on it.
- A copy that an npm package carries inside itself is looked up only when its carrier is public, has no scope and says that it carries copies.
- A Python project with only `requirements` files is not looked up, and the result says so.
- A private registry set where Dovestar doesn't look (on another computer that wrote the lock file, above all) isn't seen, and a private name can then be sent. PRIVACY says so.
- A lock file git ignores is not looked at. Neither is work that is already on the remote's default branch: it was handed over. A folder with no git repository has nothing before the change to compare with: the command looks its packages up, and the hand-over's check says nothing.
