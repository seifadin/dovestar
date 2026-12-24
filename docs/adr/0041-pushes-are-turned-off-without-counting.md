# 0041. Pushes are turned off without counting the session's own settings

- **Date:** 2026-12-23
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0039](0039-what-a-command-does-not-only-what-it-says.md). Its second layer turns pushes off by git settings in numbered variables (`GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_n`), numbered on from those the session has. In a Claude cloud chat the hook sees five such settings and the shell commands get three. The numbers between were missing, and git then refuses every command. The tests gave the hook and the commands the same settings, so they could not show it.

## Decision

- Where the hook sees numbered settings, the pushes are turned off through `GIT_CONFIG_PARAMETERS`, the variable git passes its own `-c` settings on in. It has no numbers, and the session's settings stay, those in that variable too.
- Where the hook sees none, the numbered variables stay as they were: every shell the host starts can read such plain lines. Commands that do have numbered settings there would lose them; no host is known to do that.
- Lines an earlier version left in a running session's file are taken out first, also where the user's own switch leaves pushes on.

## Alternatives

- Write out the settings the hook sees, so that no number is missing: they can hold a token, and the file would keep it on disk.
- A git config file of our own (`GIT_CONFIG_GLOBAL`, `GIT_CONFIG_SYSTEM`): it takes the place of the user's, and what git writes would land in it.
- Leave pushes on in such sessions: the layer would be missing exactly where most programs run unwatched.

## Consequences

- git describes `GIT_CONFIG_PARAMETERS` in its source, not in its manual. The source of 2.0, 2.17, 2.30, 2.39 and 2.50 reads this form, and a test runs git with it. The numbered variables came with git 2.31: an older git ignores them, and only the release guard stops a push there.
- The lines that caused the fault are taken out when a session starts, on a resume too. That an installed plugin repairs a running cloud chat this way has not been tried yet.
- What a hook sees is not what a command sees. A test that relies on the session's environment gives the two different ones.
