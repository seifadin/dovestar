# 0013. The Sentinel on every request

- **Date:** 2026-12-12
- **Status:** Accepted
- **Topic:** plugin

## Context

Three slips reached the maintainer while Dovestar was installed: work was finished and delivered from a reply to one point while others were still open; a validator's warning was missed because only the end of its output was read; and an ambiguous "all" was read the narrow way without saying so. Each happened outside the `plan` and `run` skills, in ordinary conversation, where none of Dovestar's rules were active.

## Decision

The Sentinel's rules apply to every request, not only inside a plan, and they are kept in the ladder's limits: a scope line before acting (Scope · Not · Stop, with the reading of ambiguous words); Ready and Done, with an open-points list for the chat on which every raised point stays until it is done, decided or set aside by the human; the whole output of every check; and a handoff proposed only when the next work doesn't need the session's context.

Two hooks carry them into every turn. A reminder on each message repeats the rules and names the chat's open-points file. A delivery gate, before every tool, blocks the tools that hand work over (sending files, publishing artifacts, writing project documents, writing to GitHub, and any a project adds) while the list has open points. The list is one file per chat in the plugin's own data folder, never in a project or repository. The gate lets a tool through when it can't read its input, because a gate on every tool that failed closed would stop all work; the release guard stays the hard stop for releases.

## Alternatives

- Rules inside the skills only: they don't apply in ordinary conversation, where the slips happened.
- A reminder without a gate: easier to ignore.
- The list in the repository or a server: a chat may have no repository, and a server would hold users' data.
- A handoff at every version boundary: one more chat to track each time, and context lost when the next work depends on this one.

## Consequences

- Every acting reply starts with a scope line; every hand-over waits for the list to be empty.
- A point forgotten unticked blocks a hand-over until it is settled, which is the point.
- The reminder adds a few lines of context to each message.
- Since 0.3.1, shell commands that hand work over are gated too (the plugin README, Hooks, lists them), and a project adds its own under "## Delivery commands". Publishing and deploying count as handing over too, for the main session as well as agents (`plugin/scripts/releases.py` lists them). They are read as [0014](0014-one-shell-reader-for-both-hooks.md) describes; the release guard stays the hard stop for pushes, publishing and deploying.
- [0025](0025-no-files-in-a-project.md): writing a Project document is no longer a hand-over.
