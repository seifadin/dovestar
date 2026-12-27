# The Dovestar server

Sizes work, checks a plan and reads Dovestar's rules for chats where the plugin's hooks and scripts don't run, such as a plain claude.ai chat. It guides only: it enforces nothing, stores nothing, and never confirms a plan. Cloudflare counts the calls and their time; the log of each request is turned off. Why it is built this way: [decision 0031](../docs/adr/0031-browser-chats-through-a-remote-server.md).

| File | What |
|---|---|
| `tools.py` | The three tools, over the plugin's own scripts and texts |
| `protocol.py` | The Model Context Protocol: one JSON answer per request, no session |
| `worker.py` | The Cloudflare Worker's entry |
| `build.sh` | Gathers these and the plugin's files into `dist/`; `wrangler` runs it before each deployment |
| `wrangler.jsonc` | The Worker's name, limits and settings |

## Use it in a chat

The plugin brings it ([decision 0035](../docs/adr/0035-the-server-comes-with-the-plugin.md)). In a claude.ai chat or in Cowork, open the plugin's **Connectors** tab and connect it there; it asks for no sign-in. Claude Code connects it by itself, and doesn't need it: the plugin's scripts do the same work there. To turn it off, use `/mcp`.

Without the plugin, add a custom connector with the address `https://mcp.dovestar.workers.dev/mcp`.

### In a ChatGPT or Gemini chat

A trial: neither has been tried with this server yet, and a call may fail (What it may use, below). The address is the same, and there is no sign-in.

- **ChatGPT**, on the web, with a paid plan: open Plugins, choose **+**, then **Add custom MCP server**, and enter the address with no authentication. OpenAI's own pages disagree on whether Plus is included, and Free isn't.
- **Gemini**, on the web, with a personal account in the United States, in English and with Keep Activity on: open Settings, Connected Apps, **Add a custom app**, and enter the address.

Then ask, for example, "Size this work with Dovestar: …". It only advises there: no hook runs, so nothing is held or stopped. If the chat is also connected to GitHub, give that connection read access only, since Dovestar can't stop what it writes.

### In a tool whose hooks can't guard

Visual Studio, JetBrains' Junie, Zed and Atlassian's Rovo CLI have no way for a plugin's hooks to stop a call, or none that one person can install. Dovestar can only advise there, through this server. The forms below are from each maker's documentation; none was tried with this server.

| Tool | File | What to add |
|---|---|---|
| Visual Studio 2026, or 2022 from 17.14 ([docs](https://learn.microsoft.com/visualstudio/ide/mcp-servers)) | `.mcp.json` in the solution's folder or your user folder | `{"servers": {"dovestar": {"url": "https://mcp.dovestar.workers.dev/mcp"}}}` |
| Junie ([docs](https://junie.jetbrains.com/docs/junie-cli-mcp-configuration.html)) | `~/.junie/mcp/mcp.json`, or `.junie/mcp/mcp.json` in the project | `{"mcpServers": {"dovestar": {"url": "https://mcp.dovestar.workers.dev/mcp"}}}` |
| Zed ([docs](https://zed.dev/docs/ai/mcp)) | its settings file (`zed: open settings file`) | `"context_servers": {"dovestar": {"url": "https://mcp.dovestar.workers.dev/mcp"}}` |
| Rovo Dev CLI ([docs](https://support.atlassian.com/rovo/docs/connect-to-an-mcp-server-in-rovo-dev-cli/)) | `~/.rovodev/mcp.json`; `~/.rovo/mcp.json` in Rovo CLI, which follows it | `{"mcpServers": {"dovestar": {"url": "https://mcp.dovestar.workers.dev/mcp", "transport": "http"}}}` |

Where such a file is there already, add only the `dovestar` part to it. Then ask, for example, "Size this work with Dovestar: …".

Nothing is held or stopped there, so let the tool itself refuse a push:

- **Rovo CLI:** its [permission settings](https://support.atlassian.com/rovo/docs/use-tools-in-rovo-dev-cli/) take `deny` for a shell command. Under `toolPermissions`, `bash`, `commands`, add `- command: git push.*` with `permission: deny`. Its page doesn't say whether that holds in YOLO mode, so don't count on it there. It has hooks too, but [one that answers with an error is switched off](https://github.com/atlassian-labs/roving-office), not obeyed.
- **Every tool:** the strongest protection is an access token that may only read the repository.

## Deploy it (the maintainer)

From this folder, on Node 22 or later:

```sh
npx wrangler@latest login --device
npx wrangler@latest whoami
npx wrangler@latest deploy
```

Deploy from a clean copy of a reviewed commit: `deploy` sends the files as they are in the folder.

`login --device` prints an address and a code to approve in the browser. Approve it for Dovestar's own Cloudflare account only, and check with `whoami` that it is the one shown before deploying. The account's workers.dev subdomain must be `dovestar`; the address `deploy` prints must be `https://mcp.dovestar.workers.dev`, since the plugin's `.mcp.json` names it.

## What it may use

The free plan gives a request 10 ms of processing time, and the account 100,000 requests a day. In Pyodide, the Python engine Cloudflare uses, run under Node on a developer's machine, a plan of 53 files took about 1 ms to check once started, and the other tools less. The limits in `tools.py` and `protocol.py` bound what one request can ask for: its size, a plan's files and findings, and the number and length of its wildcards and the steps they may take. The heaviest requests they allow took up to about 10 ms there, close to the free plan's limit.

On the deployed server, on 2026-12-23, 39 calls, about half of them the heaviest, all succeeded, but over the limit: read from the dashboard, a median of about 28 ms of CPU time, 376 ms at the 90th percentile and 572 ms at most. About 15 of the calls had to start the server first, which alone took up to 392 ms. Cloudflare lets a Worker go over its limit now and then and stops one that does so steadily, with error `1102`, so on the free plan this server is a trial: a call may fail, and the plugin's skills work without it. The paid plan's limit is far above these times.

Cloudflare also refuses to deploy a Worker that takes over a second to start (error `10021`). This one took 878 ms in 0.8.0 and 323 ms in 0.9.0, one deployment each, so what runs when it starts must stay small.

In Pyodide under Node on a developer's machine, on 2026-12-23, loading this server's own files took 58 ms in 0.8.0 and 38 ms in 0.9.0, which no longer loads the parts that read a project's settings; Python's own start took about 1,540 ms there, and sizing a piece of work about 0.1 ms once started. Cloudflare starts Python its own way, from a snapshot taken at the deployment, so these shares don't carry over. The CPU times above are 0.8.0's; 0.9.0's have not been read from the dashboard yet.
