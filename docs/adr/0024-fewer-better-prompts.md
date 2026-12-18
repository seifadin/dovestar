# 0024. Fewer, better prompts

- **Date:** 2026-12-18
- **Status:** Accepted
- **Topic:** plugin

## Context

Refines [0017](0017-agent-runs-and-check-rounds-are-budgeted.md). A question asked too often stops being read: Anthropic's own guidance for Claude Code calls this approval fatigue, and answers it with boundaries set up front instead of a prompt per action. 0.4.0 still asked at every agent run past the plan's estimate, refused a polite yes, and warned on a read-only role's scratch files and on any text that named the plan tool.

## Decision

- **Ask only at a real decision.** An agent run past the plan's estimate gets a note; the work owner is asked only past the size's Allowance row, where the work has outgrown its size (as 0.4.0 already does for files).
- **A polite yes is a yes:** an entry of the `yes` list with only courtesy words (`courtesyWords` in `defaults.json`) and plain punctuation around it. Anything more, or a question mark, is still no.
- **The model fits the work** (item 1): when a new plan is written, `model_fits_work` notes a main session above or below the level the plan calls for (middle for size M or L or a high-risk part, entry otherwise; top only on the work owner's yes), from the session's transcript or the plan's `mainModel`. It says nothing when it can't tell.
- **Stall time per size,** from this repository's measured runs: 10 minutes at XS and S, 20 at M, 45 at L, or twice the agent's estimate when that is longer.
- **One question at a time:** a second call stopped while a question waits is stopped with a note, never asked in its place, so the work owner's y goes to the question he read.
- **A chat whose hooks don't run is named:** `plan_file.py write` warns when the chat's state records no hook, as in a host that loads plugins but doesn't run their hooks.
- **Fewer false alarms, without loosening:** a read-only role's scratch write through a variable or after a `cd` was flagged. Reading those was tried and dropped: the review found a way around every reading (a write before the `cd`, a `cd` in a subshell or behind `builtin`, a variable used before it is set or set by `for`, `printf -v` or an unread part of the line). Instead, every agent writes scratch files under `/tmp` by their full path, written out (ladder, Every agent), and the finding says so. Scratch places are judged with links resolved, so a link in `/tmp` to a project file is the project file. Programs whose writing depends on their options are read for them: `perl -i`, `awk -i inplace`, `tar` (extract, create), `rsync` and `scp` (the destination), `curl -o`/`-O`, `wget`; `find` may run only read-only programs through `-exec`. An interpreter's own code (`python3 -c`, `node -e`) stays unseen. The handoff guard judges only commands the shell reader sees writing a plan, and a `--from` path stops at a shell separator.
- **A plan for new work starts its own counts:** one written over a delivered plan, or over one never confirmed (as a plan handed over by an older Dovestar is), resets the agent and check-run counts when it is confirmed, so it isn't asked about runs it never made. A plan confirmed once stays work in hand (`inHand`) through rewrites and snapshots until it is delivered, so rewriting it never resets its counts; and only the delivery hook marks a plan delivered, at a hand-over it lets through, never the command line.
- **A guard loosened lists its probes first** (card 0002): the read-only change listed its probes before it was built, and the review's further probes are why it was dropped; each stays a test that must be stopped.

## Alternatives

- Keep a prompt per agent run: safe on paper, but the prompts stop being read.
- Count any message that starts with yes: "yes, but change X" would confirm the wrong plan.
- Switch the model automatically: the host decides the main session's model; a switch mid-chat re-reads the whole conversation without the cache.

## Consequences

- The work owner sees fewer questions, each at a point where the answer changes the work.
- A session's model is told only where the transcript or the plan names it.
