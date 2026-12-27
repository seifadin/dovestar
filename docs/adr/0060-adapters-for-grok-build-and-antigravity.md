# 0060. Adapters for Grok Build and Antigravity

- **Date:** 2026-12-27
- **Status:** Accepted
- **Topic:** plugin

## Context

Continues [0059](0059-adapters-for-copilot-codex-and-gemini-cli.md). The owner chose Antigravity and Cursor for this release (12-26). Cursor was renamed Grok Build on 2026-11-30 and is two tools with hooks of their own: the desktop app, which keeps Cursor's names, and the terminal tool `grok`.

An individual can get the plugin into each, as the owner's rule asks: the terminal tool installs from this repository, Antigravity from a GitHub address, the desktop app from a local folder.

The desktop app's reference says that it runs the hooks of plugins. Its maker's staff said on 2026-12-02 that only the editor window does: the new Agents Window reads hooks files alone ([forum](https://forum.cursor.com/t/hooks-service-never-runs-plugin-declared-sessionstart-hooks-plugin-manifests-ignored/179754)). What its hooks are given was recorded by others in 3.18.25 ([agent-bundle](https://github.com/ScriptedAlchemy/agent-bundle/blob/main/docs/audits/2026-09-03-host-lineage-matrix.md)) and 3.33.38 ([agento11y](https://github.com/grafana/agento11y)): an agent's calls carry an id of their own that no other hook names. The owner chose (12-27) to ship it all the same, with as much done for the user as the app allows, and its limits told.

The terminal tool already took 0.11.0. It read Claude Code's wiring but gave its own tool names, so edits were stopped, while a push and a file written by a command went through, and the reminder never reached the model.

## Decision

- **An adapter each,** with the port and `plain.py` as they are. The terminal tool was run with a scripted model. Its 2.0 can't be fetched by the maintainer's tools: others' recordings of 2.0.25 ([pixtuoid](https://github.com/pixtuoid/pixtuoid)) show the same events and ids, and [agent-hooks-bridge](https://github.com/spa77k/agent-hooks-bridge) found that it also gives Cursor's tool names, so the adapter knows both. The other two can't be run here either, so they are written from their documentation and from what others saw, and the plugin's readme says so.
- **What a hook can't say is kept for the next one that is heard.** Copilot's way (0059) is now shared. Both forms of Grok Build tell it with the result of the next call.
- **An agent is followed to its chat by its start.** In Grok's terminal tool an agent's calls carry only its own id. The hook of its start names both, so that is kept, and an agent of an agent is followed up as well.
- **In the desktop app an agent is known by who waits for one.** A chat of the owner's is known by his message, which an agent doesn't have. So a call by an unknown id, while exactly one chat in that folder waits for agents, is by one of those; its role is known only when all that wait have the same. In any other case the id is judged as a chat of its own, and the guards run for it wherever they run in a chat of that folder that was heard from in the last 12 hours: an agent nobody can place may not push for a guarded chat. A chat of the owner's that was taken for an agent is his again with his next message.
- **The desktop app's hooks go into the user's own hooks file,** by one install command, which both windows run. The command moves them there out of the copied plugin, so that no window runs them twice; the plugin's own files stay ready for an app that runs them.
- **A message the tool wrote itself is not the owner's.** Grok's terminal tool sends such messages (a task has finished, a timer fired) to the same hook; their ids say so.
- **Antigravity gets the open format,** Agent Plugins 1.1.0, not its native hooks: only the open one has a hook for the owner's message. That format can't choose tools, so one script, `guard-call.sh`, asks the stages a call needs. There every stop is JSON with exit 0, also when the guard itself fails.
- **The desktop app's manifest stands in `plugin/`.** At the top of the repository it would stand beside Antigravity's `plugin.json`, which the app reads too, without hooks.
- **An adapter of more than one file has a folder of its own** in `hosts/`, imported by the same name; one of a single file stays a file. The hooks files and manifests stay where the hosts look for them.

## Where

`plugin/scripts/hosts/`, `plugin/scripts/hosts/antigravity/guard-call.sh`, `plugin/scripts/guard.sh`, `plugin/scripts/asked-for.sh`, `plugin/scripts/guard_engine.py`, `plugin/scripts/awake.py`, `plugin/hooks/grok.json`, `plugin/hooks/grok-desktop.json`, `plugin/.grok-plugin/plugin.json`, `plugin/.cursor-plugin/plugin.json`, `plugin/scripts/hosts/grok_desktop/setup.py`, `plugin.json`, `hooks.json`, `scripts/live-hosts.js`, `tests/hosts.test.js`, `tests/host-helpers.js`, `tests/host-grok.test.js`, `tests/host-grok-desktop.test.js`, `tests/host-antigravity.test.js`, `tests/live-hosts.test.js`.

## Alternatives

- **Leaving Grok's terminal tool on Claude Code's wiring** and teaching that adapter its names: the hooks of its start and of the message would still say nothing, and Claude Code's adapter would hold another host's names.
- **Antigravity's native hooks:** they choose their tools and run in its editor too, but have no hook for the message; reading it from the hook before each model call would mean guessing which message is new.
- **Leaving the desktop app out until its Agents Window runs the hooks of plugins:** advised first, by the rule that a plugin must be installable by an individual. The owner preferred what works today, with the limits told.
- **Asking the user to copy the hooks file by hand:** it would write over the hooks he has.
- **Waiting until the two could be tried:** the owner chose to ship them, marked.

## Consequences

- **Not tried:** the desktop app and Antigravity as a whole, and Grok's terminal tool on Windows or with a real model. The fields of the desktop app's file tools aren't in its reference; they are those others have seen. Its hooks file was run in Grok's terminal tool, which can take one (its switch `cursor_hook_entries`, off unless the user sets it): a push and a file written by a command were stopped, and the reminder arrived.
- **The desktop app's agents are followed by a guess that can fail to answer:** a reviewer started beside a developer isn't held to reading only. One installation was seen to send no hook at all for an agent's start and end: there an agent's edits are stopped as if there were no plan, and its review never counts.
- **The reminder may come twice there,** with the message and with the next result: the reference names no way to say it with the message, but the Agents Window takes it there, and which window runs isn't told in a way to rely on.
- **When the Agents Window runs the hooks of plugins,** the install command can go: the plugin's manifest names them already.
- **Not there on these hosts:** the guards that 0059 names for the others, for the same reasons.
- **Antigravity lets a call through when a hook fails or runs out of time.** The script answers for a guard that fails, but nothing answers for the script. Its editor isn't named as running this format.
- **Antigravity tells neither how a command ended nor when an agent did,** and not which call an agent makes. So no check counts as already passed, an agent's role counts as done from its start, a reviewer isn't held to reading, and only a plain yes confirms a plan.
- **Before a call the desktop app's model hears a hook only when it stops the call;** the reminder comes with the first result. A reply without any call has none. The same holds in Grok's terminal tool.
- **Installing this whole repository in Grok's terminal tool guards nothing:** it then reads Gemini CLI's wiring, whose events it doesn't know. The marketplace way is the one the readme gives.
- **Of a stop, Grok's terminal tool shows the model 256 characters.** A longer reason is written to a file in Dovestar's folder, the latest twenty, and the stop names it; a model that doesn't read it knows only how the reason starts.
- **An input over 128 KB comes to Grok's hooks cut off.** What is there is read: the file is judged, a secret after that point is not seen, and a command that long is stopped.
- **Text sent to a shell that already runs, and agents that a `workflow` starts,** pass unseen in Grok Build.
