# Dovestar

![The Dovestar logo: a dove rising towards an eight-pointed star](docs/logo.svg)

A plugin for Claude, GitHub Copilot, OpenAI Codex, Gemini CLI, Grok Build and Antigravity: scalable AI agent team orchestration, guards, standards-based practices, vulnerability checks.

Small work runs in one session wearing every role; large work spreads the roles across agents. It is quiet until you ask for it. Once its guards are on, nothing starts without your confirmation, whoever writes a change never reviews it, a script audits every change for shortcuts, and only you commit, push and release: on GitHub, GitLab, Gitea and Bitbucket alike.

## What's here

| Folder | What it holds |
|---|---|
| [`plugin/`](plugin/README.md) | The plugin: its skills, agents, hooks and scripts. How to use it is in its own readme |
| [`practices/`](practices/README.md) | The library of practices: short cards of proven ways of working, which come with the plugin; each card names the guards that enforce it |
| [`docs/`](docs/ARCHITECTURE.md) | How Dovestar is built ([ARCHITECTURE.md](docs/ARCHITECTURE.md)), how to work on it ([CONTRIBUTING.md](docs/CONTRIBUTING.md)), and why it is the way it is ([decision records](docs/adr/README.md)) |
| `tests/` | The tests for the plugin's guards and hooks, its shell reading and audit script, the records, the plugin's files and the repository's scripts |
| `gemini-extension.json`, `hooks/`, `skills` | What Gemini CLI looks for at the top of a repository; they point into `plugin/` |
| `plugin.json`, `hooks.json` | What Antigravity looks for there, in the open Agent Plugins format; they point into `plugin/` too |
| `scripts/` | The repository's git hooks, the names, plugin and style checks, the generator of the indexes, the guards file and the ladder's tables, and the packaging script |

## Install

See [the plugin's readme](plugin/README.md#setup): from this repository, in Claude Code, Copilot, Codex, Gemini CLI, Grok Build or Antigravity, or as the packaged `dovestar.plugin` built with `npm run package` ([CONTRIBUTING.md](docs/CONTRIBUTING.md#setting-up)). Nothing to set up first; to change a setting, say "set up Dovestar" in a project.

## License

[MIT](LICENSE)
