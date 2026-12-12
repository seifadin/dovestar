# 0005. Agents never commit, push or release

- **Date:** 2026-12-12
- **Status:** Accepted
- **Topic:** plugin

## Context

A release reaches users and can't be quietly taken back. Instructions alone don't stop an agent from running a push.

## Decision

A hook in the plugin blocks pushing and skipping a project's own hooks for everyone, and history-changing git commands, publishing and deploying for agents. Commands are parsed, so words inside messages, quotes and here-documents that are only data never trigger it. A project that wants agents to push sets `DOVESTAR_ALLOW_PUSH=1`.

## Alternatives

- Rely on instructions: a single mistake ships.
- Block by matching text: blocks harmless commands and misses wrapped ones.

## Consequences

- Delivery follows the project's profile: a patch, a branch, or changes left in place; the human commits and pushes.
- The hook needs `python3`; without it, a coarse check still blocks pushes.
