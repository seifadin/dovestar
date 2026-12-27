# 0006. The human releases

- **Priority:** Core
- **Category:** release
- **Source:** Learned in project work
- **Applies to:** agents and automation; the human, who releases
- **Applies when:** a change is ready to be committed, pushed, published or released
- **Applies where:** version control and release tools
- **Status:** Accepted
- **Enforced by:** release_guard (shell, block)
- **Enforced by:** connector_writes (delivery, block)
- **Enforced by:** pushes_turned_off (session-start, warn)

## Practice

- **human-releases:** Agents may build, test and prepare a change, but committing, pushing, publishing and releasing stay with the human, enforced by a hook rather than by trust. No answer opens it. *(checked by `release_guard`, `connector_writes`, `pushes_turned_off`)*

## Why

A release reaches users and can't be taken back quietly; the decision needs someone who answers for it.

## How to check

The project's docs say who releases. The release guard blocks agents' commit, push, publish and deploy commands, and has no override. A change made on the site that keeps the repository (a file, a branch or a merge, by its web interface, its own program or a connector) is a push by another name, and is the human's too; talk about the work, such as issues, comments and reviews, is not, unless the comment itself is a command or calls the site's coding agent. Handing files over, or writing the handoff document, is no release: card 0014's gate asks about those. Where the host lets a session set variables for its commands, or a hook change a command, pushes are also turned off by git's own setting, so one started inside a program stops too.
