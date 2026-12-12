# 0006. The human releases

- **Priority:** Core
- **Category:** release
- **Applies when:** agents or automation work on a project
- **Status:** Accepted

## Practice

Agents may build, test and prepare a change, but committing, pushing, publishing and releasing stay with the human, enforced by a hook rather than by trust.

## Why

A release reaches users and can't be taken back quietly; the decision needs someone who answers for it.

## How to check

A hook blocks agents from commit, push, publish and deploy commands; the project's docs say who releases.
