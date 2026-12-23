# Privacy

What Dovestar does with your data. It covers the plugin and the Dovestar server the plugin brings.

## The plugin

It runs on your computer, or in the cloud session Claude Code runs in. It keeps its own records there, in the plugin's data folder: the plan, counts, open points, the numbers it learns from use, and an error log. Nothing in them is sent to Dovestar's maintainer, and there is no usage tracking.

It reads public pages when asked to plan or to set up: the practices library on GitHub and AI vendors' documentation. Those sites see an ordinary request.

## The server

`https://mcp.dovestar.workers.dev/mcp` sizes work, checks a plan and reads Dovestar's rules in chats where the plugin's scripts can't run.

- **What reaches it:** Claude Code connects to it when a session starts, and asks what tools it has. Beyond that, only what Claude sends when it calls one of its tools: sizing facts, a plan (its file names included), or the name of a rule.
- **What it keeps:** nothing. It has no storage, no sign-in and no log of requests. An error may leave a technical entry in Cloudflare's log, without the request's content.
- **Who runs it:** it runs in the maintainer's account at Cloudflare, which handles the traffic and counts the calls and their time ([Cloudflare's privacy policy](https://www.cloudflare.com/privacypolicy/)).
- **Turning it off:** in Claude Code, use `/mcp`. In a claude.ai chat it isn't connected until you connect it.

## Questions

Open an issue at <https://github.com/seifadin/dovestar/issues>.
