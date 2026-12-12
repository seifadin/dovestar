# 0003. Every guard has a planted case

- **Priority:** Core
- **Category:** testing
- **Applies when:** a project writes its own checks, guards or audit rules
- **Status:** Accepted

## Practice

Each guard is tested against a planted case: a small example that breaks the rule, which the guard must catch, and one that follows it, which the guard must let through.

## Why

A guard that never fires looks the same as a guard that works. Without a planted case, a broken pattern or a wrong path silently turns it off.

## How to check

Each guard has a test with at least one case it must catch and one it must pass.
