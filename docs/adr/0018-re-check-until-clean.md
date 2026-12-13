# 0018. Fixes are re-checked until clean, each by its own role

- **Date:** 2026-12-13
- **Status:** Accepted
- **Topic:** plugin

## Context

Decision [0017](0017-agent-runs-and-check-rounds-are-budgeted.md) allowed one re-check, then asked the human before any further round. The maintainer wants work re-checked after every fix until it is clean. What ran the usage out in 0.3.3 was not the number of rounds but that each round sent a fresh tester and reviewer over the whole change again.

## Decision

- After each set of fixes, the fixes are re-checked, until a round finds nothing blocking.
- Each re-check goes to the role whose finding the fix answers (a broken input to the `tester`, a rule out of place to the `reviewer`), started fresh, with only the fixes, what they touch and the findings they answer.
- A fix to a high-risk part also gets card 0015's attempts to get past it and its comparison of old and new behaviour, in the medium the part lives in: by the `tester` where the part can be run or exercised (code, hooks, configuration, settings), read for loopholes by the `reviewer` where it is text agents follow, both where it is both. An attempt only means something where the part can be broken that way.
- The plan's Estimate gives the agent runs as a whole number, re-check runs included; with no number, the cap is the agent runs the plan's team lists plus one re-check run for each checking role in it. Past the cap, the human is asked (the ladder's Budget rule).
- The separate limit on rounds is gone. A minor finding may still be set aside (decision 0017).

## Alternatives

- Keep the limit of one re-check: cheaper, but work can reach the human with a fix nobody independent checked, as the last round of 0.3.3 did.
- Re-check everything with both roles after each fix: thorough, but that is what ran the usage out.

## Consequences

- Every fix is checked independently before hand-over.
- Each re-check is small, so many rounds cost about what one full round did.
