# 0009. One place per fact

- **Priority:** Recommended
- **Category:** docs
- **Applies when:** a project keeps documentation, configuration or rules in more than one file
- **Status:** Accepted

## Practice

Each fact is written in one place; everywhere else points to it. A list that can be derived (an index, a table of contents) is generated, never copied by hand.

## Why

Two copies drift apart, and then nobody knows which one is true.

## How to check

Searching for a rule or value finds it once; derived lists are generated and a test fails when they are out of date.
