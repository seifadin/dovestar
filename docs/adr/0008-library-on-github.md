# 0008. The library is served from GitHub

- **Date:** 2026-12-12
- **Status:** Accepted
- **Topic:** practices

## Context

The plugin needs to fetch the library's index and cards from anywhere, cheaply and reliably.

## Decision

The library is served from this repository's `stable` branch through GitHub's raw file addresses. `main` is where work lands; `stable` moves only when the maintainer moves it, so a half-finished card never reaches users.

## Alternatives

- A Cloudflare Worker: a second system to build, deploy and secure for what static files already do.
- Reading from `main`: every commit would reach users at once.

## Consequences

- No server to run; history and review come from git.
- A Worker stays possible later, behind the same index format.
