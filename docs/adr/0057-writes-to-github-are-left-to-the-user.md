# 0057. Writes to GitHub are left to the user

- **Date:** 2026-12-26
- **Status:** Accepted
- **Topic:** plugin

## Context

"Pushes are left to you" held for `git push` and a few programs like it. A file, a branch or a merge on GitHub can be changed with no push: `gh api -X PUT …/contents/…`, `gh pr merge`, a `curl` to the same address, or a connector's `push_files`. In the main session the first three went on; the connector was held only until the work was done. Nothing about such a command is odd, and git's own setting doesn't stop it.

## Decision

Three steps, for `gh`, `hub`, `curl`, `wget`, httpie's programs, PowerShell's web requests and the GitHub connector:

1. **It reads:** it goes on. A web request says so by its method (GET, HEAD), GraphQL by having no mutation, `gh` and the connector by the command's name.
2. **It writes, and only talk about the work can change:** it goes on. The list is short and by place: issues, labels, milestones, and a pull request's own text, comments and reviews, with opening one; outside a repository, projects, discussions, gists, stars, notifications and subscriptions. It goes on only when its whole form is known: an option, an address or a GraphQL query that can't be read plainly counts as any other write. Assigning an issue to GitHub's coding agent isn't talk: it writes code.
3. **Any other write to GitHub:** stopped, for agents and the main session, with no question. `DOVESTAR_ALLOW_PUSH=1` lets it go on, as it does a push.

**The list is offline and nearly keeps itself.** What GitHub adds under issues, labels and milestones goes on at once; under pull requests only what is known does, since `update-branch` needs no more than the permission to edit one, and changes a branch. A kind of write nobody listed is stopped. `node scripts/github-writes.js` compares the list with the permissions GitHub publishes, when a release is prepared; it doesn't cover `gh`'s commands, GraphQL and the connector's tools, which are listed by name.

A quiet chat asks its one question ([0051](0051-the-guards-start-when-asked.md)) at such a call too, by a connector as by a command.

The owner chose the three steps, and a list that needs no manual update (12-26).

## Where

`plugin/scripts/github_writes.py`, `plugin/scripts/release_guard.py`, `plugin/scripts/powershell.py`, `plugin/scripts/checks/delivery.py` (`connector_writes`), `scripts/github-writes.js`, `tests/github-writes.test.js`, `practices/0006-the-human-releases.md`.

## Alternatives

- List what is dangerous: a new way to push is missed until the list has it.
- Look for the word push: of 48 published requests that need write access to a repository's contents, one has it, and it is no push.
- Read GitHub's list while working: slower, nothing offline, and GitHub is told each time.

## Consequences

- Starting a workflow, a release, a fork, a secret or a repository's settings by `gh` or the connector is the user's too; the main session could do these before.
- **Not covered:** other sites (GitLab and the like; a `git push` there is stopped as before); a request that a program makes itself (Python's `requests`); an address in a variable the line doesn't set or in curl's config file; what `http` reads from its input; the coding agent called by a mention (`@copilot`) in a comment, by its id in GraphQL, or by a file's content; a connector whose name doesn't say GitHub; and a command disguised on purpose ([0056](0056-a-push-named-in-an-unusual-line.md) says why). An access token that only reads code stops, on GitHub's side, each of these that would change code with that token.
- A few reads and other harmless lines are stopped, because their form is a write's: `curl -X GET … -d q=x` (`curl -G` goes on), `gh issue transfer`, `wget -e …`.
