# 0021. A guard ships without a known gap or false alarm

- **Priority:** Core
- **Category:** testing
- **Source:** The Joint Commission, Sentinel Event Alert 50, "Medical device alarm safety in hospitals" (2013): alarm fatigue, staff desensitised by frequent alarms that need no action; Google, Site Reliability Engineering (O'Reilly, 2016), chapter 6, "Monitoring Distributed Systems": every page should be actionable; learned in project work
- **Applies to:** whoever builds or changes a project's guards, checks and audit rules
- **Applies when:** a guard, check or audit rule is written, changed, or found to miss a case or flag a harmless one
- **Applies where:** the guards, checks and audit rules, and their tests
- **Status:** Accepted
- **Enforced by:** none (judgment)

## Practice

A gap is a case the guard should stop and lets through; a false alarm is a harmless case it stops or flags.

- **closed-before-shipping:** A guard ships with no known gap and no false alarm; a gap found is closed, never accepted. Either one, once known, is closed before the guard ships, with a planted case (card 0003) that shows it closed. *(judgment: no script knows a gap nobody has found)*
- **narrowed-and-said:** Where closing a gap would make the guard flag harmless work, the guard is narrowed to what it can judge, and what it doesn't judge is written in its own description, so nobody takes its silence for a pass. *(judgment: whether a description names every limit is for the reviewer)*

## Why

A guard with a known gap teaches people to trust a check that doesn't hold; a guard with a known false alarm teaches them to answer yes without reading. Both wear down the reason guards exist. "Known, accepted for now" lists grow, and every entry is a case where the guard is wrong on purpose.

## How to check

Each guard's tests hold a planted case for each gap and false alarm found so far. No backlog entry, release note or decision record accepts a known gap or false alarm in a shipped guard. Whether a guard has gaps nobody has found yet stays judgment, which is why each one found is closed with its case.
