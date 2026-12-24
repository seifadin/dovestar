# 0012. A check's whole output is read

- **Priority:** Core
- **Category:** tooling
- **Source:** Learned in project work
- **Applies to:** whoever runs or judges a check, people and agents
- **Applies when:** a project runs checks (tests, linters, validators, audits) whose output can hold warnings or notes beside the verdict
- **Applies where:** wherever checks run: locally, in hooks, in pipelines
- **Status:** Accepted
- **Enforced by:** pipes_hide_output (shell, block)
- **Enforced by:** accepted_warnings_listed (after-check, warn)

## Practice

- **whole-output:** Every check is judged on its whole output, never on its last line or its exit status alone. Output is never shortened before it is judged. *(checked by `pipes_hide_output`; judgment: whether the whole output was really read)*
- **warnings-reported:** Every warning and note is reported with its line. The warnings a project accepts are listed in its profile or docs, each with its reason, and anything not on that list is a finding. Where a script can judge it, a hook fails on any warning that isn't accepted. *(checked by `accepted_warnings_listed`; judgment: whether an accepted warning is still acceptable)*

## Why

Tools often print "passed" while warning above it. Reading only the end of the output, or showing only its last lines, hides those warnings until someone finds them later, usually after release.

## How to check

The project lists its accepted warnings with reasons; its hooks or pipeline judge each check's full output and fail on anything unlisted; reports show warnings, not only pass or fail. A shell check blocks a check's output being cut short by a pipe, and a check after each run flags a warning missing from the accepted list. Whether an accepted warning is still acceptable stays judgment.
