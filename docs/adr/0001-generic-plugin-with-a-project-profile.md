# 0001. A generic plugin with a project profile

- **Date:** 2026-12-12
- **Status:** Superseded by [0023](0023-settings-in-layers.md)
- **Topic:** plugin

## Context

Teams of agents need the same roles and limits in every project, but each project has its own rules, checks and way of delivering work.

## Decision

Dovestar is one generic plugin. Everything specific to a project lives in that project's profile (`dovestar-profile.md` in its documents, or `.dovestar/profile.md`), written by the `setup` skill. The profile points to the project's own rules instead of copying them.

## Alternatives

- A plugin per project: the same roles written again for each.
- Project rules inside the plugin: the plugin stops being generic, and a project's private rules would ship with it.

## Consequences

- The plugin's files never name a project.
- A new project needs only `setup` to start.
