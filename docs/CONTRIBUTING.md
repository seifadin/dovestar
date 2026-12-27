# Contributing

How to work on Dovestar. How it is built: [ARCHITECTURE.md](ARCHITECTURE.md).

## Setting up

Needs Node 22 or later, `python3`, `git` and `bash`.

```sh
npm ci
python3 -m pip install -r requirements-dev.txt
printf '#!/usr/bin/env bash\nexec bash "$(git rev-parse --show-toplevel)/scripts/pre-commit-hook.sh" "$@"\n' > .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit
printf '#!/usr/bin/env bash\nexec bash "$(git rev-parse --show-toplevel)/scripts/commit-msg-hook.sh" "$@"\n' > .git/hooks/commit-msg && chmod +x .git/hooks/commit-msg
printf '#!/usr/bin/env bash\nexec bash "$(git rev-parse --show-toplevel)/scripts/pre-push-hook.sh" "$@"\n' > .git/hooks/pre-push && chmod +x .git/hooks/pre-push
```

`package.json`'s `overrides` pin one package deep inside the docs tools to a version with a security fix: `katex` (inside markdownlint-cli2). Remove it once the tool depends on a fixed version itself (`npm ls katex` shows what it asks for).

If you work on other projects, list their names in `.git/info/dovestar-blocked-names`, one per line: the commit hook then stops any line naming them ([0010](adr/0010-projects-stay-self-contained.md)). The list stays inside `.git`, so it is never committed.

| Command | What it does |
|---|---|
| `npm test` | The indexes' check and every test |
| `npm run indexes` | Writes the generated indexes, the plugin's bundled cards, the guards file and the ladder's three tables (the commit hook does this too) |
| `npm run lint:docs` | markdownlint over the hand-written Markdown, with a rule of its own for links to files that are not there (`scripts/relative-links.js`) |
| `npm run lint:style` | ruff over the plugin's and the server's Python (`ruff.toml`) and shellcheck at its strictest over every shell script |
| `npm run check` | Everything the push hook runs: the tests, markdownlint, the style check, the names check over every file and the plugin's validation |
| `node scripts/github-writes.js` | Compares the guard's list of GitHub writes that go on with the permissions GitHub publishes ([0057](adr/0057-writes-to-github-are-left-to-the-user.md)); run it when a release is prepared, it needs the internet |
| `node scripts/site-writes.js` | The same for Gitea and Forgejo, with the interface Gitea publishes ([0061](adr/0061-writes-to-other-sites-are-left-to-the-user.md)) |
| `node scripts/live-hosts.js <folder>` | Runs the plugin in the real Copilot CLI, Codex, Gemini CLI and Grok's terminal tool with a scripted model, and looks whether the guards work there and git's pushes are off in what a command starts ([0059](adr/0059-adapters-for-copilot-codex-and-gemini-cli.md), [0060](adr/0060-adapters-for-grok-build-and-antigravity.md), [0063](adr/0063-pushes-are-off-in-the-other-tools.md)); the script's first lines say how to install them into the folder. Run it when a release is prepared |
| `npm run package` | Builds `dist/dovestar.plugin` |

The browser server is deployed by the maintainer, by hand, after a release that changes `server/` or the plugin files it carries: [server/README.md](../server/README.md).

## Checks

Every check runs from the git hooks; a failure prints the totals and what failed (each failing test with its whole message), keeps the whole run in `.git/dovestar-tests.log` or `.git/dovestar-check.log`, and stops the commit or the push.

| Hook | Runs |
|---|---|
| commit-msg | commitlint: `type(scope): subject`, with the types, scopes and header length in `.commitlintrc.json` |
| pre-commit | The names check; for any staged file under docs/adr, practices or the bundled cards, or the ladder or the guards' data files (deletions and moves included), the indexes, bundled cards, guards file and ladder tables (written and added; unstaged or untracked record or card edits stop the commit); a staged name with a line break stops the commit; for staged Markdown, markdownlint, which checks the links to files here too; for staged plugin, scripts or tests files, the tests |
| pre-push | `npm run check`: the tests, markdownlint, ruff and shellcheck (`scripts/check-style.sh`, tools pinned in `requirements-dev.txt`), and the names check over every file; `claude plugin validate` on the plugin and the marketplace when `claude` is installed, read in full: any warning or undeclared host stops the push (`scripts/check-plugin.sh`) |

Guards follow cards [0002](../practices/0002-guards-never-loosened.md) (never loosened to pass) and [0003](../practices/0003-planted-case-per-guard.md) (a planted case each).

## Working rules

- **Confirm first.** Every change is proposed and confirmed before it is made; a rule change is always proposed explicitly.
- **One source for everything** ([card 0009](../practices/0009-one-source-for-everything.md)); rules are layered as [decision 0015](adr/0015-where-each-rule-lives.md) says; generated files are never edited by hand ([card 0010](../practices/0010-generated-files-checked.md)).
- **Self-contained** ([card 0007](../practices/0007-projects-self-contained.md)): nothing here names or depends on another project; examples stay generic.
- **Decisions are recorded** ([card 0008](../practices/0008-decision-records.md)) in `docs/adr/`. A changed decision gets a new record that supersedes the old one; a decision that changes part of an earlier one says so in the first line of its Context ("Refines NNNN"), and the earlier record stays as it is.
- **Plain words.** Short sentences, no jargon where a plain word works.
- **Versions.** The plugin's version is set in `plugin/.claude-plugin/plugin.json`; the other hosts' manifests repeat it, and a test holds them equal. It has a line in the plugin readme's version list.
- **Delivery.** Changes arrive as a patch, applied to a fresh clone and checked there, with the commit command rehearsed against the commit hook. The maintainer commits, pushes, and tags each release (`vX.Y.Z`).
- **Co-author.** A commit made with Claude ends with a `Co-authored-by:` trailer naming the Claude model that worked on it and `noreply@anthropic.com` (for example `Co-authored-by: Claude Opus 5.5 <noreply@anthropic.com>`), so the repository lists Claude among its contributors.

## Decision records

`docs/adr/NNNN-title.md`, numbered in order:

```markdown
# NNNN. Title

- **Date:** YYYY-MM-DD
- **Status:** Proposed | Accepted | Deprecated | Superseded by [NNNN](NNNN-title.md)
- **Topic:** one of the commit scopes in .commitlintrc.json

## Context
## Decision
## Alternatives
## Consequences
```

## Practice cards

`practices/NNNN-title.md`, numbered in order, in the format given in `plugin/skills/plan/references/practices.md` (Card format), the single place it is defined. A card:

- is generic ([card 0007](../practices/0007-projects-self-contained.md));
- says how to check it, so `setup` can tell whether a project follows it;
- starts as `Proposed`; becomes `Accepted` when the maintainer confirms it; becomes `Retired`, never deleted, when it no longer holds.

### Adding a guard

A guard is a line on a card and a function:

1. Put `- **Enforced by:** <check> (<stage>, <mode>)` after the card's Status ([the card format](../plugin/skills/plan/references/practices.md#card-format) is the one place it is defined). A card no check can enforce says `none (judgment)`. Name the check on the condition of the card's Practice section that it checks.
2. Write the function of that name in the stage's module under `plugin/scripts/checks/`, with a planted case that must fail and one that must pass ([card 0003](../practices/0003-planted-case-per-guard.md)).
3. Run `npm run indexes`: it checks the lines and the conditions, and writes both to `plugin/scripts/guards.json`. A condition for a gate (`ready_gate`, `ready_gate_shell`, `ready_gate_agents`, `done_gate`) needs its evaluator in `plugin/scripts/conditions.py`. The tests fail when a line has no function, a function has no line, or a check name is on two cards.

A guard acts as its card says from the start ([0045](adr/0045-the-gates-run-the-cards-conditions.md)): one marked `block` is in `denyFromStart`, or in `blockFromStart` where the answer is the user's, in `plugin/scripts/defaults.json`. One still being tried says `warn` on its card. The principle is [card 0017](../practices/0017-mechanical-safeguards-over-remembered-rules.md).

Every `Accepted` card is bundled into the plugin: `npm run indexes` (and the commit hook) writes them into `plugin/skills/plan/references/practices/`, which is never edited by hand. A card reaches users with the release that carries it ([0052](adr/0052-every-card-comes-with-the-plugin.md)).
