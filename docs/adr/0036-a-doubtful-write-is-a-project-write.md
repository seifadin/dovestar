# 0036. A doubtful write is a project write, and a git read is on a list

- **Date:** 2026-12-23
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0029](0029-approval-ahead-and-go-ahead-words.md) and [0014](0014-one-shell-reader-for-both-hooks.md). The ready gate judged the files a command line names. A folder change on the same line, a link made on it, `xargs` or a command inside `bash -c` left it unsure where a write lands, and it let those through. The read-only roles' guard listed the git verbs that write, and git has far more of them than anyone lists.

## Decision

- **Doubt counts as a write to the project.** Where a line writes a file and its place can't be told, the ready gate treats it as the project's. The message names the target and the way out: the full path, written out.
- **A list of git reads.** For a role that only reads, a git command must be on the list of reads (`gitReadVerbs` in `defaults.json`), or read by its words (`git_reading.py`: `branch --list`, `tag -l`, `config --get`, `stash list`). Anything else is a write, a verb git adds next year included.
- `git pull` and `git clone` don't wait for the plan: they bring in others' work and write none of the plan's.

## Alternatives

- Run the line's folder changes in the reader to find the place: a conditional `cd` or one that fails has no single answer.
- Keep the list of verbs that write, longer: the next verb is missed again.

## Consequences

- A harmless line that writes a relative path after a `cd` to a scratch folder is stopped before the yes; the full path passes.
- What a program's own code writes is not on the line; [0039](0039-what-a-command-does-not-only-what-it-says.md) covers it.
