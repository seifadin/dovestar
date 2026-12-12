# 0009. One repository with local guards

- **Date:** 2026-12-12
- **Status:** Accepted
- **Topic:** repo

## Context

The plugin, the practices and the docs change together, and each needs checks before it is shared.

## Decision

One public repository holds `plugin/`, `practices/`, `docs/` and `tests/`, under the MIT license. Guards run from the repository's own git hooks, installed per clone: commit messages, Markdown lint and links, generated indexes, record and card fields, plugin files, names of other projects, and the tests. The packaged plugin is built by `scripts/package-plugin.sh`, which adds the Core cards from `practices/`, so each card lives in one place.

## Alternatives

- Separate repositories for the plugin and the library: changes that belong together split across two histories.
- Checks in a hosted pipeline only: failures arrive after the push.

## Consequences

- A change and its docs and checks land in one commit.
- The plugin folder alone lacks the Core cards; the packaged file has them.
