# 0006. The human releases

- **Priority:** Core
- **Category:** release
- **Source:** Learned in project work
- **Applies to:** agents and automation; the human, who releases
- **Applies when:** a change is ready to be committed, pushed, published or released
- **Applies where:** version control and release tools
- **Status:** Accepted
- **Enforced by:** release_guard (shell, block)
- **Enforced by:** pushes_turned_off (session-start, warn)

## Practice

Agents may build, test and prepare a change, but committing, pushing, publishing and releasing stay with the human, enforced by a hook rather than by trust.

## Why

A release reaches users and can't be taken back quietly; the decision needs someone who answers for it.

## How to check

A hook blocks agents from commit, push, publish and deploy commands; the project's docs say who releases. The release guard blocks those commands for agents, and has no override: the human releases. Where the host lets a session set variables for its commands, pushes are also turned off by git's own setting, so one started inside a program stops too.
