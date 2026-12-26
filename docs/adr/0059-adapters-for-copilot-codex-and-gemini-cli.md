# 0059. Adapters for Copilot, Codex and Gemini CLI

- **Date:** 2026-12-26
- **Status:** Accepted
- **Topic:** plugin

## Context

Claude Code was the only host with an adapter ([0030](0030-a-host-port.md)). Copilot CLI and Codex already installed the plugin from this repository as it was, and read its calls as Claude Code's. In Codex every edit was then stopped, also after the yes, since a patch names its files another way; in Copilot the model was never told why a call was stopped, the reminder was lost, and an agent whose brief was a bare "yes" could have confirmed a plan. Gemini CLI refused the repository, which has no manifest of its kind.

The owner's rule (2026-12-25): a tool gets an adapter only where an individual can get the plugin into it. These three pass. Visual Studio doesn't: no way to install a plugin with working hooks was found there.

## Decision

- **Each host has its own wiring, and names itself in it.** Copilot reads `.plugin/plugin.json`, Codex `.codex-plugin/plugin.json`, Gemini CLI `gemini-extension.json` at the top of the repository; each names a hooks file whose commands end in the host's name. Claude Code's `hooks.json` is unchanged. A host is never guessed from a hook's input.
- **An adapter puts a call into the port's words.** What the three share is written once (`plain.py`). What a host doesn't tell is answered as "not known", and the guards then say nothing about it: the levels' models, the host's settings, its sandbox, its record of the chat.
- **A call that writes several files is judged once for each,** and the first denial stops the whole call.
- **Only the work owner's message counts as his.** A message to an agent reaches no check of the prompt stage.
- **A role goes with the brief** where the plugin's agents are not loaded (Codex, Gemini CLI): a line `Role: reviewer`, and the role's own file to read. The session is told so when the guards start.
- **What a host drops is carried.** Copilot loses what the hook of a message says, so the next hook adds it; Gemini CLI hears no note from before a call, so it waits for the next message.
- **The real tools are the test.** `node scripts/live-hosts.js <folder>` runs all three with a scripted model and no account. It is run when a release is prepared.

ChatGPT and Gemini chats run no hooks. The browser server's readme says how to connect them; there Dovestar only guides.

The owner chose the three hosts and the chats for this release, and Antigravity and Cursor for the next (12-26).

## Where

`plugin/scripts/hosts/`, `plugin/scripts/guard.sh`, `plugin/scripts/guard_engine.py`, `plugin/scripts/guard_context.py`, `plugin/scripts/checks/write.py`, `plugin/scripts/checks/after_check.py`, `plugin/scripts/checks/session_start.py`, `plugin/scripts/checks/prompt.py`, `plugin/scripts/checks/shell.py`, `plugin/scripts/checks/agent_stop.py`, `plugin/scripts/sandbox.py`, `plugin/scripts/guard_state.py`, `scripts/check-plugin.sh`, `plugin/hooks/copilot.json`, `plugin/hooks/codex.json`, `hooks/hooks.json`, `skills`, `gemini-extension.json`, `plugin/.plugin/plugin.json`, `plugin/.codex-plugin/plugin.json`, `scripts/live-hosts.js`, `tests/hosts.test.js`, `tests/host-helpers.js`, `tests/host-codex.test.js`, `tests/host-copilot.test.js`, `tests/host-gemini-cli.test.js`, `tests/live-hosts.test.js`, `server/README.md`.

## Alternatives

- **A plugin for each host:** the guards would be copied, and drift.
- **The shared Agent Plugins format alone:** it holds skills and servers, no hooks.
- **One hooks file for all:** Codex and Claude Code would be given events they don't know, and nothing in it could say which host runs it.
- **Exit code 2 for a denial in Copilot,** as its reference describes: tried, and the reason is dropped.

## Consequences

- **Not there on these hosts:** the four guards that need a hook after a batch of calls, for a changed settings file or for a turn ended by the usage limit. So a change made before the yes through a program is not reported, and a recorded yes is not compared with the chat's record. Git's own "pushes are off" setting is Claude Code's too: elsewhere a push from inside a program is seen only as far as the release guard reads it.
- **Codex doesn't say how a command ended,** so a check there never counts as already passed, and may be run again.
- **What to keep in a compaction's summary is not heard** in any of the three. It is told with the next message, and the snapshot is written as everywhere.
- **Codex's newer agent tools don't give the id of an agent they start.** It is linked to its brief while it is the only one not yet known; of two at work together, neither is held to its role, and their review isn't counted. An agent started before the guards were on, whose start was never seen, can be taken for the one that is waited for.
- **In Copilot two agents of one role at work together in the background** are not told apart either: their role is known, but neither is held to its own files.
- **Only a plain yes confirms a plan in Codex and Gemini CLI.** The agent that judges a yes in other words is one of the plugin's, which they don't load; the session is told to ask for a plain yes, and the message isn't kept.
- **Gemini CLI doesn't say which call an agent makes,** so an agent there is held to what the main session may do, not to its own role.
- **Text sent to a shell that already runs passes unseen** in Codex (`write_stdin`) and Copilot (`write_bash`).
- **In Codex nothing is guarded until the user trusts the hooks,** and again when their commands change.
- **A hook that runs out of time lets the call through** in Copilot and Codex. The guards' own limit is shorter than the host's, and the shell stage then stops the call itself.
- **An agent started by an agent** can't be followed to its chat in Copilot, so nothing counts as confirmed for it.
- **A tool started from another tool's shell** inherits that one's variables. The hooks still know their host, but a script that Claude Code runs in such a shell takes the other tool for its host.
- **Not tried:** VS Code, the Copilot app, Windows, and a real model in any of the three. VS Code's older Local sessions have tool names of their own, taken from its documentation and source.
- The link `skills` at the top of the repository needs git to keep links: on Windows without that setting, Gemini CLI finds no skills, and the guards still run.
