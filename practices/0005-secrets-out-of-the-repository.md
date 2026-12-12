# 0005. Secrets stay out of the repository

- **Priority:** Core
- **Category:** security
- **Applies when:** a project uses keys, tokens or passwords
- **Status:** Accepted

## Practice

Secrets live in local environment files that version control ignores, or in a secret store. The repository holds only an example file naming each variable without its value. Anything a build ships to users never contains a secret.

## Why

A secret committed once stays in the history, even after it is deleted, and a public repository exposes it to everyone.

## How to check

The ignore file covers the environment files; an example file lists the names; a scan of the diff finds no key-like values.
