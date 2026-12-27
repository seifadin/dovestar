# 0061. Writes to other code sites are left to the user

- **Date:** 2026-12-27
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0057](0057-writes-to-github-are-left-to-the-user.md), which leaves a change to a repository on GitHub to the user where it needs no `git push`. GitLab, Gitea and Forgejo, and Bitbucket have the same ways, and 0057 named them as not covered. Fifteen such calls were tried against 0.12.0's guard: all passed. The owner asked for them (12-27).

Each site has something of its own. A comment on GitLab can hold a command (`/merge`), and `glab mr create --fill` pushes the branch. Atlassian's connector can merge, commit and create branches on Bitbucket, and also runs a tool by its name in another tool's input. All but GitHub are often on a company's own server, whose name says nothing.

## Decision

- **The same three steps** as 0057, for every site: a read goes on; a write goes on where only talk about the work can change; any other write is left to the user, a kind nobody listed included.
- **One port, an adapter for each site** (`plugin/scripts/site_writes/`): `port.py` says what a site answers, `requests.py` reads a web request whoever it is for, and `github.py`, `gitlab.py`, `gitea.py` and `bitbucket.py` hold what each site names its own way. GitHub's rules moved there as they were: 879 answers were compared before and after, with no difference.
- **What is judged for each:** its own program (`glab`; `tea`; Atlassian's `twg`, for Bitbucket alone), its web interface, and its connector's tools. Gitea and Forgejo share one adapter, since their interface is one.
- **A server of one's own is known by the form of its address** (`/api/v4/projects/`, `/api/v1/repos/`, `/rest/api/…/projects/…/repos/`, and `/api/v3/repos/` for GitHub Enterprise), or by its host's name. This machine's own address never counts: a server someone tries things on.
- **A text sent to GitLab is read for its commands** where GitLab reads them, at a line's start: merge, rebase, run_pipeline, create_merge_request and tag. A here-document put into an option (`-m "$(cat <<'EOF' …)"`) is read too. A call to a site's own coding agent, which writes code, isn't talk: `@copilot` in a comment, `@duo-developer` in one or as the assignee.
- **A connector of any name** is known as GitHub's or GitLab's by a tool's name that no other service has (`merge_pull_request`), or by one that comes with a repository or a project, and a branch (`push_files`). Under another name `create_repository` isn't taken for GitHub's: container registries have one.
- **A request that code on the line makes** (`python3 -c`, `node -e`, a here-document) is judged like `curl`'s: with `requests`, `httpx`, `urllib`, `http.client`, `fetch`, `axios`, `got`, `ky`, `https.request` and `octokit` (its methods too: `octokit.rest.pulls.merge`), and with an address that the program puts together from its own texts. One in a script file isn't: a project's own tests and tools hold many that this run never makes.

## Where

`plugin/scripts/site_writes/`, `plugin/scripts/program_code.py`, `plugin/scripts/release_guard.py`, `plugin/scripts/powershell.py`, `plugin/scripts/delivery_gate.py`, `plugin/scripts/checks/delivery.py`, `scripts/github-writes.js`, `scripts/site-writes.js`, `tests/site-writes.test.js`, `tests/github-writes.test.js`.

## Alternatives

- One list of dangerous commands for all sites: 0057 says why a list of what is dangerous misses the next one.
- Ask for the names of a company's servers in the settings: nobody would set it before the first change went through.
- Judge every POST to an unknown address: it would stop ordinary work with any service.

## Consequences

- **Not tried against the sites themselves:** the lists come from `glab`'s own source and GitLab's documentation, Gitea's published interface, `twg`'s own help and Atlassian's documentation. No call was sent. `tea` was read in its version 0.9.2: a verb that a later one adds counts as a write until it is listed.
- `node scripts/site-writes.js` compares the list with what Gitea publishes, when a release is prepared. GitLab and Bitbucket publish nothing of that kind that says what a request changes.
- Atlassian doesn't say in which field its connector's general tools name the one they run, so the name is looked for in the whole input. A text that names such a tool word for word is taken for it.
- **Not covered:** a request in a script file or by another library, an address or a method that a function of the line's own is given, that an object holds (`self.base`) or that comes from elsewhere, an option of `curl` kept in an array or a function of the shell's, a command in a file that is sent (`--description-file`), GitLab's agent assigned by its number, other sites (Azure DevOps, AWS CodeCommit, SourceHut), and a command disguised on purpose ([0056](0056-a-push-named-in-an-unusual-line.md)). The strongest protection stays an access token that may only read code.
- PowerShell's lines are read whole, not word by word, so a read of one of these sites beside a write to another service is stopped, and so is a GraphQL read.
- Harmless lines that 0057 named and that go on now: `curl -X GET … -d q=x` and `gh issue transfer`.
- `glab stack save --no-verify` is stopped as skipping the project's own hooks, like `git commit --no-verify`.
