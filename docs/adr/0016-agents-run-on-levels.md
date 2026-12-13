# 0016. Agents run on levels, read from the vendor's pages

- **Date:** 2026-12-13
- **Status:** Accepted
- **Topic:** plugin

## Context

Each agent file named a model, and the ladder said high-risk checks run on "the strongest model available" while the Tester's file named a light one. Nothing kept the two in step, and model names change with every release, so a name written into the plugin goes stale. The maintainer's OCR tool already solved the same problem for itself: it places each model in a level (top, middle, entry, lite) from the vendor's own pages, and a level counts only when two different models, both reading the pages, agree and say the pages state it.

## Decision

- Every role asks for a level, never a model (the ladder's Model levels). No role uses the top level by default: it costs the most usage, so an agent runs on it only with the human's yes. Agent files name no model; the `run` skill passes the model when it starts each agent, since a model given at start comes first in Claude Code.
- The project profile's Models section maps each level to the vendor's current model. The `setup` skill fills it: the main session and a fresh `researcher` on another model each read the vendor's pages and answer the same question, and `scripts/model_levels.py` merges the two answers by the OCR tool's rules (both readers, both "stated"; deprecated only when both say the pages mark it). The vendors' pages, and notes the readers are given about them, are data in `scripts/vendors.json` (each vendor's model-list API is kept there for reference only: it needs a key); the method is the same for every vendor.
- Only the method came from the OCR tool, as a generic lesson; the tool keeps its own code (decision 0010).

## Alternatives

- Keep a model name in each agent file: simple, but it goes stale and contradicts the ladder's levels.
- Read each vendor's model list through its API: it needs a key in the plugin, and the lists don't say which model is the strongest.

## Consequences

- A new model needs no plugin release: the next Models reading places it.
- A level can stay open when the readers disagree; the human decides it.
- The plugin now declares the vendors' page hosts it reads.
