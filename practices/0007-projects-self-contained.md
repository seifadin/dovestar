# 0007. Each project stays self-contained

- **Priority:** Core
- **Category:** process
- **Source:** Learned in project work
- **Applies to:** people and tools that work on more than one project
- **Applies when:** more than one project is worked on with the same tools or by the same people
- **Applies where:** each project's files, rules and records
- **Status:** Accepted
- **Enforced by:** projects_self_contained (delivery, block)

## Practice

- **own-rules:** A project keeps its own rules in full; it may use tools, but never depends on another project's files or rules. *(judgment: whether rules are complete without another project's is a matter of reading them)*
- **no-other-names:** What one project learns reaches another only as a generic practice, with no names, files or rules of the first. *(checked by `projects_self_contained`; judgment: a name the profile doesn't list)*

## Why

Projects that lean on each other's files break together, leak private details into public places, and can't be understood alone.

## How to check

The project's rules are complete without reading another project; a check flags other projects' names in its files. A check at hand-over flags the other projects' names the profile lists. Whether the project's rules are complete without them stays judgment.
