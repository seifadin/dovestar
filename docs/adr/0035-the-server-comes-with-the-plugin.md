# 0035. The server comes with the plugin

- **Date:** 2026-12-23
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0031](0031-browser-chats-through-a-remote-server.md), which left the browser server as a connector each person adds by hand. Few would find it, and a chat without hooks is exactly where Dovestar only guides.

## Decision

The plugin names the server in `plugin/.mcp.json`, so a host that offers a plugin's connectors shows it on the plugin's Connectors tab, where the person connects it. The server's own instructions, which a host loads into each session, are short and say first when not to call it: where Dovestar's hooks run, its own scripts give the same answers. The manifest declares the host and a privacy policy ([PRIVACY.md](../PRIVACY.md)).

## Alternatives

- Leave it a connector added by hand: no text in any session, and nearly nobody uses it.
- Name it only in the skills' text: the person still has to type an address.

## Consequences

- Each session of a host that connects it carries the server's instructions and its three tools' names.
- The server is a trial on a free plan (`server/README.md`): a call may fail, and nothing in the plugin depends on it.
- Whoever moves the server changes one address in `.mcp.json`, `plugin.json` and the docs; `scripts/check-plugin.sh` and a test compare them.
