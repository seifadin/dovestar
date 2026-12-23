# 0031. Browser chats: the skills, and a small remote server

- **Date:** 2026-12-22
- **Status:** Accepted
- **Topic:** plugin

## Context

Claude's platform-support page says what a plugin brings to a plain claude.ai chat: its skills. Hooks, agents and local MCP servers are ignored there; a remote MCP server works once the person connects it. So in a browser chat no guard can run, and where the chat can run no script either, the sizes and plan checks were left to the model's reading of the ladder.

## Decision

- **Two modes, and the chat says which** (the ladder's Modes of a chat): guards on, or guidance only.
- **A remote MCP server with three read-only tools**, `size_work`, `check_plan` and `read_rules`. It runs the plugin's own scripts and reads the plugin's own texts, gathered by `server/build.sh` at deployment, so there is no second version of a rule (card 0009). It never confirms a plan, records nothing, and says in each answer that it enforces nothing.
- **On Cloudflare Workers, in an account of its own** (the maintainer's choice). Python runs there, so the code is shared, not rewritten. The free plan's daily requests are counted for the whole account, so an account of its own can't use up another project's; with no payment card it can't cost anything. No storage is bound, and the log of each request is off.
- **Not bundled in the plugin.** A server named in the plugin's `.mcp.json` is connected by every Claude Code session, where the hooks and scripts already do this work, and in a plain chat the person has to connect it by hand either way. So the person adds it by its address, and only chats that need it call it.
- **No sign-in.** It holds nothing about anyone, and an account system would be more to protect than what it guards. Limits stand in its place: a request's size, a plan's size, and calls a minute, counted for all callers together, since Claude's own servers call on behalf of all its users.
- **Both kinds of MCP client:** the current revision (2026-07-28, no session), and 2025-11-25 and 2025-06-18, which open with `initialize`. Older ones are offered the newest of these.

## Where

`server/`, `plugin/skills/plan/references/ladder.md`, `plugin/skills/plan/SKILL.md`, `plugin/skills/setup/SKILL.md`, `tests/server.test.js`.

## Alternatives

- Skills only: nothing to host, and no calculated size or plan check in a browser chat.
- The MCP Python SDK: more code to load on every start, for one request and one answer.
- Rewrite the checks in JavaScript for the Worker: faster there, and a second copy of every rule.

## Consequences

- A release that changes `server/`, the plan scripts, the ladder or a Core card needs a deployment, by the maintainer.
- The limit per minute is applied after the Worker has started, so it slows a flood but doesn't save the day's requests. When they run out, browser chats go on with the skills alone until midnight UTC.
- A plan past the server's limits is checked by hand, or where the scripts run.
- The limit per minute is one count for everyone, so one caller can use it up for the others near the same Cloudflare location for that minute.
- A request that doesn't say its size is read whole before it is measured; Cloudflare's own limit on a request, and the processing time, bound it.
- On the free plan the server is a trial. In its first 39 calls the median CPU time was about 28 ms, over the plan's 10 ms, since Python had to start for about 15 of them. None failed, but Cloudflare may stop a call (`server/README.md` has the figures). The ways out are the paid plan or a lighter start.
