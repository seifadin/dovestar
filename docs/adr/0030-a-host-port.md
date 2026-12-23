# 0030. A host port, with one adapter for Claude Code

- **Date:** 2026-12-22
- **Status:** Accepted
- **Topic:** plugin

## Context

Dovestar is meant to work with other hosts than Claude Code: other tools, editors and browsers. The guards read Claude Code's hook input directly: its field names, its tool names, its exit codes, its transcript and its version were spread over seventeen scripts, so another host would have meant editing every guard. Decision [0028](0028-test-selection-as-ports-and-adapters.md) had already settled the same question for test tools.

Two gaps came to light while the couplings were mapped. The shell stage ran for the Bash tool only, while Claude Code's tools reference and its sandboxing page name two more tools that run commands, Monitor and PowerShell: a push sent through either never reached the release guard. And three of the four places that read an agent's role dropped any plugin's prefix, so another plugin's `reviewer` counted as the independent review.

## Decision

- **One port, one adapter per host** (Cockburn's hexagonal architecture): `plugin/scripts/hosts/port.py` names what the guards read, in Dovestar's own words, and `hosts/claude_code.py` is the only file that knows Claude Code's names. The guards get an `Event`, read lazily, so a malformed field fails only the check that asks for it, as before. `hosts.current()` picks the adapter; there is one.
- **Nothing the guards do changes with the move.** It was made first, on its own: the existing tests pass unedited, and the old and new guards gave the same exit code, output and saved state on 4,302 inputs, malformed ones included.
- **What stays outside the port:** `hooks.json` and `stages.json` (the wiring is a host's by nature), the data folder and the project folder (read from the environment; another host decides its own), and `guard.sh`, which the host starts.
- **Monitor is judged as Bash is:** it takes the same shell command.
- **PowerShell is judged on what its text holds** (`powershell.py`), by the release guard and the data folder guard only. Its strings run as code in many ways, and its quotes, escapes and separators join and part words, so reading it fails open somewhere, as the lessons of 0.7.0 say. Two versions that looked for whole words, first in their order and then in any order, were both walked past in testing. So it looks for text, wherever it sits: git with a push, a commit or a way past the project's hooks stops for anyone, and agents run git through Bash only. That stops harmless commands too (every `git commit`). Card 0021 asks for no false alarm; here the reason names the way through, the Bash tool, which reads the command properly and which the hooks themselves need. What it can't see (a word built or decoded at run time, a script file) is written in its description.
- **The delivery stage reads both new tools with the POSIX reader**, as it reads Bash: what it can't read passes with a note, by design. PowerShell's own ways to upload (`Invoke-WebRequest -Method Post`) and a program named with `.exe` are not on its lists.
- **A push by git's own lower commands** (`git send-pack`, `git-push` by its own name) is a push, in either shell.
- **A role is Dovestar's when it carries `dovestar:` or no prefix.** Another plugin's agent keeps its whole name, so it matches no role.

## Where

`plugin/scripts/hosts/`, `plugin/scripts/powershell.py`, `plugin/scripts/guard_engine.py`, `plugin/scripts/guard_context.py`, `plugin/scripts/checks/`, `plugin/scripts/release_guard.py`, `plugin/scripts/delivery_gate.py`, `plugin/scripts/context_cost.py`, `plugin/scripts/hook_support.py`, `plugin/scripts/stages.json`, `plugin/hooks/hooks.json`, `tests/hosts.test.js`, `tests/release-guard.test.js`, `tests/guards.test.js`.

## Alternatives

- Rename the fields only: cheap, and leaves the coupling.
- Put the data and project folders behind the port now: more risk, for a host that doesn't exist yet.
- Read PowerShell with a parser of its own: a second shell reader to keep right, for a tool where Bash is always there too.
- Stop every PowerShell command: safe, and it would push Windows users to turn the guards off.

## Consequences

- A new host is one adapter, its wiring, and its tests. A test fails when a script outside the adapter reads a host field or names a host tool.
- A project's own agent file named `reviewer`, with no prefix, still counts as Dovestar's role.
- An agent of another plugin that shares a role's name may write, as any agent of its own may, once the plan is confirmed.
