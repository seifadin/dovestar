"""Dovestar's sources: which standards, guides and bodies of knowledge fit a piece of work (decision 0049).

The catalogue is data (catalogue.json); this module gives the few entries that fit the labels of the work, so a plan
rests on a named source and reads only that one. `python3 <plugin folder>/scripts/sources --help` says how to ask.
"""
import json
import os

from sources.port import source

CATALOGUE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "catalogue.json")
MOST = 3   # entries given, unless more are asked for


def catalogue(path=CATALOGUE):
    with open(path, encoding="utf-8") as f:
        return [source(entry) for entry in json.load(f)["sources"]]


def pick(entries, areas=(), categories=(), scale=None, most=MOST):
    """The entries that fit, best first: made for the work's scale, on one of its areas or categories. A knowledge
    area says more than a category, so it counts double; a source on fewer subjects comes first among equals."""
    found = []
    for one in entries:
        shared = 2 * len(set(areas) & set(one.areas)) + len(set(categories) & set(one.categories))
        if shared and (scale is None or scale in one.scales):
            found.append((-shared, len(one.areas), one.id, one))
    return [one for *_, one in sorted(found, key=lambda f: f[:3])[:most]]


def described(one):
    lines = [f"{one.title}: {one.link}", f"  For {one.applies_to}, when {one.applies_when} ({one.applies_where}).",
             f"  Licence: {one.licence} (checked {one.checked})"]
    if not one.readable:
        lines.append("  Give the user the link only: don't open it or quote it.")
    if one.server:
        lines.append(f"  An MCP server for it, not made by its publisher, which the user may connect: {one.server}")
    return "\n".join(lines)
