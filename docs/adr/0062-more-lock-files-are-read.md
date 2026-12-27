# 0062. More lock files are read

- **Date:** 2026-12-27
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0050](0050-known-vulnerabilities-before-hand-over.md), whose vulnerability check read the lock files of npm, Poetry, uv and Cargo and named the others as not read. Its rule stands: a package's name leaves the computer only when its lock file shows that it comes from a public registry.

## Decision

- **Read now:** Yarn (1, and 2 and later), pnpm (its lock file from version 6), Bun's text file, Composer, Bundler, Pipenv, `pylock.toml` (PEP 751), Hex and Dart's pub.
- **What shows that a package is public differs:**

| File | What shows it |
|---|---|
| `composer.lock` | Packagist's own address for installations (`notification-url`) |
| `Gemfile.lock` | a `GEM` section whose only remote is RubyGems; with two remotes the file doesn't say which one |
| `Pipfile.lock` | every source is PyPI, or the one the package names is |
| `pylock*.toml` | the index and every file's address are PyPI's |
| `mix.lock` | the repository `hexpm`; `hexpm:<organisation>` is private |
| `pubspec.lock` | hosted at `pub.dev` |
| `yarn.lock` (1) | the package's address, and no other registry set for npm or Yarn |
| `yarn.lock` (2 and later), `pnpm-lock.yaml`, `bun.lock` | nothing: only a package from elsewhere has an address, so it depends on the registry that is set |

- **pnpm is asked for its registries,** told not to fetch the pnpm a project names and not to run its `.pnpmfile`: without the two, a trial ran code of the project's. That code can set a registry itself, and in a trial it did, so where a `.pnpmfile` or a configuration dependency is there all packages are held back. So they are after any warning of pnpm's: where an `.npmrc` names a variable that isn't set (`${NPM_TOKEN}`), pnpm leaves the whole file out, its registry too, and says so only there. Its whole list is read, since `pnpm config get` left out the registries set in `pnpm-workspace.yaml`.
- **Yarn and Bun are not asked.** A project can bring a Yarn and plugins of its own, which would run. Yarn's packages count as public only where no file and no variable it reads says a word of another registry, a scope or a plugin; Bun's only where it has no settings file and no variable of that kind; otherwise all are held back. For Bun and Yarn 1 npm is asked too, since they read its settings.
- **A mirror** set for Bundler, Hex or Pipenv can serve private packages under the public registry's name, and the lock file then shows nothing of it: where a settings file or a variable names one, all packages of that kind are held back.
- **Where a file doesn't show what is private,** the ecosystem's own check is named: `govulncheck` for Go, `dotnet list package --vulnerable` for NuGet, OWASP's dependency-check for Gradle.

## Where

`plugin/scripts/vulnerabilities/lockfiles.py`, `plugin/scripts/vulnerabilities/npm.py`, `plugin/scripts/vulnerabilities/__init__.py`, `docs/PRIVACY.md`, `practices/0023-known-vulnerabilities-checked-before-hand-over.md`, `tests/vulnerabilities.test.js`.

## Alternatives

- A YAML library: the plugin runs on a plain Python 3. The three YAML files are written by programs in one plain form, and a line in another form holds the package back or names the file as not read.
- Read Yarn's and Bun's settings as they do: 0050 tells how a reader of npm's missed some twice.

## Consequences

- A project with Yarn 2 plugins, any setting of scopes, a `bunfig.toml` or a `.pnpmfile` has its packages named as not looked up.
- A private registry that hands out public addresses itself, set only on another computer, isn't seen, as before.
- The readers of Yarn, pnpm and Bun were tried on files those programs wrote; the others on files in the form their documentation gives, since their registries can't be reached from where they were built. OSV.dev's answers for the new kinds were not tried for the same reason: the first real run shows them.
- pnpm's lock files older than version 6 and `bun.lockb` are named as not read.
