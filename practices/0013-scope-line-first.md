# 0013. The scope is stated before acting

- **Priority:** Core
- **Category:** process
- **Source:** Learned in project work
- **Applies to:** an assistant or agent acting for a person
- **Applies when:** a request is about to be acted on
- **Applies where:** the conversation
- **Status:** Accepted
- **Enforced by:** working_reminder (prompt, warn)

## Practice

Before acting on a request, state on three lines what will be done, what won't, and where the work stops, each starting with a bullet (•), a label and a colon, in this order:

```text
• Scope: <what will be done>
• Not: <what won't be done>
• Stop: <where the work stops>
```

When an instruction holds an ambiguous word ("all", "fix", "continue", "finish"), state the reading taken, or ask when a wrong reading would be costly. A reply that only answers a question needs no scope line.

## Why

A short instruction read the convenient way leads to work beyond what was meant, or short of it, and the mismatch shows only at the end. Three short lines up front let the person correct the reading before any work is done.

## How to check

Replies that act open with a scope line; misses of the "wrong reading" kind are logged and become rare. A reminder with each message repeats the format. Whether the reading taken is the right one stays judgment.
