# 0009. One source for everything

- **Priority:** Core
- **Category:** process
- **Source:** “Don't repeat yourself” (The Pragmatic Programmer)
- **Applies to:** whoever adds anything to the project, people and agents
- **Applies when:** anything is added to a project: code, a rule, a document, a setting, data, or similar
- **Applies where:** the whole project: code, documents, configuration, records
- **Status:** Accepted
- **Enforced by:** reuse_map_followed (delivery, block)

## Practice

- **one-source:** Everything (a piece of logic, a component, a style, a test helper, a fact, a rule, a setting, a decision, or similar) has one source, at the highest abstraction that still serves every use clearly, and every other use calls it or points to it. *(judgment: no check reads for near-copies)*
- **search-first:** Before anything is added, or a new situation handled, what already exists is searched first: the code and its shared parts, practice cards, decision records, docs, skills and agent instructions, configuration, the project's profile and its own rules, or similar. What already covers it, fully or partly, is reused, widened or pointed to, never repeated. *(checked by `reuse_map_followed`; judgment: whether a reuse is a good fit, and additions outside the profile's shared paths)*
- **points-to-the-earlier:** A change to part of an earlier decision says so and points to it. *(judgment: a script can't tell that a decision changes another)*
- **rule-whole-once:** Each rule is whole in one place; everywhere else names it and points to it, adding nothing: no part, no condition, no rewording. A tool's own mechanics (which agent, which model, which hook) are rules of their own, not parts of a principle. *(judgment: a reworded rule shares no text a script could match)*
- **value-named-once:** A value that can change (a model, a version, a limit, an address, or similar) is named once, kept where the project keeps its settings, and read by that name where it is used; a fixed value used in more than one place is a named constant. *(judgment: a script can't tell which equal values are the same value)*
- **list-generated:** A list that can be derived is generated, never copied. *(judgment: a script can't tell that a list could be derived)*

## Why

Copies drift apart, each one has to be checked and fixed separately, and a partial copy hides that the thing already exists. A long list of near-repeated rules gets skimmed, and the rule that mattered is missed.

## How to check

Searching for a piece of logic, a rule or a value finds it once. Each addition names what was searched and what it found. Derived lists are generated, a test fails when they are out of date or when a rule's text is copied elsewhere, and the review flags any new near-copy. A check at hand-over flags a new file under the profile's shared paths that the plan's reuse map doesn't name. Near-copies stay with the reviewer: no check reads for them. Whether a reuse is a good fit stays judgment.
