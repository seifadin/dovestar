"""Dovestar test selection: the port (decision 0028). Which checks a change needs is answered by providers, each an
adapter for one way a project declares its checks; the detected facts (project_facts.detect) put their answers
together as the profile's Checks (fullCommands) and Checks by path (commandsByPath), which check_selector.py reads.

A provider is a function provider(project) -> Found, where project is a Project (the root, its files, its package
folders) and Found holds:
  rules   [{"paths": [glob, ...], "commands": [command, ...]}, ...]: what a changed file matching a path runs
          ({files} and {file} are filled by check_selector.py). "source" may name the file it came from, and
          "replaces" the commands of other rules that this one's tool runs itself: those rules drop them;
  full    [(command, source), ...]: the whole set, run once at delivery, each with the file it came from.

Providers run in the order providers() gives, and the order of their rules is the order check_selector.py prints them
in. A provider that finds nothing returns an empty Found. They read the project's own scripts and tools as Dovestar
read them before this port, and use a project's own affected-tests tool where it tracks what a change affects
itself: pytest-testmon (the code the tests ran) and Bazel (each target's declared inputs), in tools.py, and Nx and
Turborepo (the packages that depend on a changed one), in monorepo.py. A file no rule covers is reported as unmapped,
and the whole set runs at delivery: the whole-tree rule stays the fallback.
"""
from selection import monorepo, packages, tools
from selection.port import Found, Project

__all__ = ["Found", "Project", "detect", "providers"]


def providers():
    """The providers, in order."""
    return [packages.package_scripts, monorepo.nx, monorepo.turborepo, tools.python, tools.make, tools.markdownlint,
            tools.shell_scripts, tools.bazel]


def detect(project):
    """(rules, full commands in order, each command's source) from every provider, in order."""
    rules, full, sources = [], [], {}
    for provider in providers():
        found = provider(project)
        rules += found.rules
        for command, source in found.full:
            full.append(command)
            sources[command] = source
        for rule in found.rules:
            for command in rule.get("commands", []):
                sources.setdefault(command, rule.get("source", ""))
    replaced = {command for rule in rules for command in rule.pop("replaces", [])}
    for rule in rules:
        rule.pop("source", None)
        rule["commands"] = [c for c in rule.get("commands", []) if c not in replaced]
    return [r for r in rules if r["commands"]], list(dict.fromkeys(full)), {k: v for k, v in sources.items() if v}
