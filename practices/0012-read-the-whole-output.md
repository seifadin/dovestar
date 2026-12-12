# 0012. A check's whole output is read

- **Priority:** Recommended
- **Category:** tooling
- **Applies when:** a project runs validators, linters or audits whose output holds warnings or advice beside the verdict
- **Status:** Proposed

## Practice

A check passes only when its whole output is clean, not when its last line says it passed. Read every line, or better, have a script fail on any warning that isn't recorded as accepted, so a new one can't go unseen.

## Why

Tools often print "passed" while warning above it. Reading only the end of the output, or showing only its last lines, hides those warnings until someone else finds them later.

## How to check

The project's hooks or pipeline judge the full output of each check, failing on warnings, and the accepted ones are listed with a reason.
