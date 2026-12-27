# Privacy

What Dovestar does with your data. It covers the plugin and the Dovestar server the plugin brings.

## The plugin

It runs on your computer, or in the cloud session Claude Code runs in. It keeps its own records there, in the plugin's data folder: whether you want its guards on in a project, the plan, counts, open points, the last vulnerability check's result, the numbers it learns from use, and an error log. Nothing in them is sent to Dovestar's maintainer, and there is no usage tracking.

In GitHub Copilot, Codex, Gemini CLI, Grok Build and Antigravity it works the same way and reads only what the tool gives its hooks and the project's files, not the tool's record of the chat. For Copilot and Grok Build it keeps its own notes for a moment, in the same folder, until the next hook has read them; for Grok Build also which chat started an agent, by their ids, in its desktop app with the agent's role and when each chat was last heard from, and the reasons of its latest twenty stops. In Grok Build's desktop app its install command, which you run yourself, adds Dovestar's hooks to `~/.cursor/hooks.json` and keeps a copy of that file as it was.

In Claude Code, GitHub Copilot and Grok Build, while a plan waits for your yes, it keeps your last message there, so that a separate agent can judge whether it was a yes.

In a chat of Claude Code where its guards run, it also reads the record Claude Code keeps of that chat on the same computer. It looks up your own messages to check that a recorded yes is really yours, and the counts of tokens and the model names, to estimate what the work costs. It copies nothing else of the chat, and sends nothing of that record anywhere. In a chat where nobody asked for Dovestar, it reads none of it.

It reads public pages when asked to plan or to set up: AI vendors' documentation, and the standards and guides in its catalogue of sources. Those sites see an ordinary request.

### The vulnerability check

When a change touches your project's packages, Dovestar looks them up in a public list of known vulnerabilities. It is on by default.

- **What is sent:** the names and versions of the packages in your lock files, as they are and as they were before the change, to [OSV.dev](https://osv.dev), which Google runs, and to npm's registry. Not your code, not your project's name. As with any request, the service sees your internet address.
- **What is not sent:** a package that its lock file doesn't show to come from a public registry. That includes every package named only in a `requirements` file, and those of Go, NuGet and Gradle, whose files don't show it: Dovestar names their own check instead.
- **Packages on npm's own registry with a scope** (`@name/…`) may be private there, and the lock file doesn't say. Their names go to npm only, which holds them already, and never to OSV.dev.
- **Yarn, pnpm and Bun:** their lock files don't show which registry is set. pnpm is asked for it. Yarn and Bun aren't, since that could run code of the project: their packages are sent only where none of Yarn's settings files and variables names a registry, a scope or a plugin, and where Bun has no settings file at all. Where a project has a `.pnpmfile`, which can set a registry, none of its pnpm packages is sent.
- **Bundler, Hex and Pipenv:** where a mirror is set for one, none of its packages is sent.
- **A limit:** Dovestar goes by the lock file, and by the settings found on the computer it runs on. A private registry that neither shows, such as one set only on another computer that wrote the lock file, isn't seen. A private name can then be sent. Turn the check off there.
- **GitHub:** where your project is on GitHub and its `gh` command is signed in, Dovestar reads your Dependabot alerts with it. It never changes a setting there.
- **Turning it off:** the line `- Vulnerability check: off` under `## Caps` in your project's `.dovestar/profile.md`; or ask Dovestar to turn it off. If a plan confirmed with it on has changed your packages, and they were not looked up since, you are asked once whether to hand it over without the check.

## The server

`https://mcp.dovestar.workers.dev/mcp` sizes work, checks a plan and reads Dovestar's rules in chats where the plugin's scripts can't run.

- **What reaches it:** Claude Code connects to it when a session starts, and asks what tools it has. Beyond that, only what Claude sends when it calls one of its tools: sizing facts, a plan (its file names included), or the name of a rule.
- **What it keeps:** nothing. It has no storage, no sign-in and no log of requests. An error may leave a technical entry in Cloudflare's log, without the request's content.
- **Who runs it:** it runs in the maintainer's account at Cloudflare, which handles the traffic and counts the calls and their time ([Cloudflare's privacy policy](https://www.cloudflare.com/privacypolicy/)).
- **Turning it off:** in Claude Code, use `/mcp`. In a claude.ai chat it isn't connected until you connect it.

## Questions

Open an issue at <https://github.com/seifadin/dovestar/issues>.
