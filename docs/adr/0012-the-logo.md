# 0012. The logo

- **Date:** 2026-12-12
- **Status:** Accepted
- **Topic:** repo

## Context

The plugin directory shows an icon for each plugin, and takes it only once: the first time the plugin is saved or submitted. The logo had to be settled before Dovestar is ever submitted.

## Decision

A dove facing up, its wings raised in crescent sweeps like the ancient Egyptian winged hawk, rising towards an interlaced eight-pointed star: peace and guidance, the two halves of the name. It is drawn as outlines only, in blue `#0010CF`, with no wordmark and no background, and every line has a thin white edge so the blue stays readable on dark screens.

The design is the maintainer's own image, traced into a vector and recoloured; the star's edges were straightened to true lines at their traced positions. The source is [`docs/logo.svg`](../logo.svg); the plugin's icon is `plugin/.claude-plugin/icon.png`, a 1024 px square PNG made from it with a transparent background and heavier lines.

## Alternatives

- A dove in side view flying towards a star: simple, but less distinctive.
- Nine stars joined into a dove: tells the team story, but faint at small sizes.
- The same figure redrawn by hand from coordinates: far from the image's refinement.
- The star rebuilt geometrically: correct crossings, but a variation of the image's knot rather than the knot itself.
- A licensed stock dove: stock licences don't allow use as a logo, and the mark wouldn't be Dovestar's own.

## Consequences

- At 32 px the star's knot reads as a woven star rather than in detail; accepted to keep one mark at every size.
- A changed logo is a new record, and the listing icon may not follow it once the plugin is submitted.
