# 0043. Pushes are turned off by one variable everywhere

- **Date:** 2026-12-24
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0041](0041-pushes-are-turned-off-without-counting.md), which kept git's numbered settings (`GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_n`, `GIT_CONFIG_VALUE_n`) where the hook sees none of the session's own. Two faults were left:

- Shell commands that do have numbered settings there lost them.
- Claude Code's hooks reference says that PowerShell on Windows is given no variable whose value holds a slash. The keys and most values hold one, the count does not. Git would then find a number with no setting and refuse every command. The git error was reproduced; Windows was not tried.

The same page says that PowerShell is given no variable at all when any line of the file is more than a plain assignment.

A start hook can also be left out: in a cloud chat, 2 starts were recorded for 3 session folders, and the resume with no lines was the one with no recorded start. Why the host did so is not known, and a plugin can't make it run a hook.

## Decision

- `GIT_CONFIG_PARAMETERS` is the only form, in one plain assignment. A shell gets all of it or none, so nothing we write can stop git. Only where the hook sees settings in that variable does the line add ours after the shell's own.
- The start hook keeps which run of Claude Code it wrote for (its process number with its start). At the first shell command of another run, the `release_guard` check says once that no finished run of the hook is recorded for it, so git's own setting may be missing there.

## Alternatives

- The shell counts its own settings when each command starts: that line is no plain assignment, so PowerShell would lose every variable of every hook.
- Add the setting to each command from the shell stage (`updatedInput`): it changes every command, so what runs is no longer what was written.
- Say it in the reminder at each message: seen in a cloud chat, the message's hook ended 28 ms before the start hook wrote its lines, so the note would be false.
- Say it from the session's ID: it stays the same across resumes.

## Consequences

- A shell that has settings in that variable which the hook does not see loses them; no host is known to do that.
- In PowerShell on Windows git should work, and only the release guard stops a push: by the same page, not tried.
- Where the hook does see settings in that variable, its line is no plain assignment, so by the same page PowerShell gets no hook's variables there.
- Nothing is said where the process can't be told (Windows, or a host that gives its hooks no `CLAUDE_PID`, which was seen in one cloud chat), or where the last recorded start wrote no lines: none was ever recorded, pushes are on, or the host gave no file.
- The note goes to whoever runs the first command, so a subagent can be the only one told. With two processes open on one chat, each is told again when the other has run.
- A git before 2.31 reads this variable too, unlike the numbered ones.
