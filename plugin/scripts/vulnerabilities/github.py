"""The adapter for GitHub's Dependabot alerts (decision 0050), read with the user's own `gh`. It only reads: turning
Dependabot on is the user's, so it gives the page and the command. No package name is sent; GitHub has the files.

Dependabot looks at the default branch only, so its alerts are about what is there already, never about the change.
A login may not be allowed to see them (a Codespace's own is not, seen on 2026-12-25): that is said as it is, and never
taken for "off" or for "none".
"""
import json
import re
import subprocess

from hook_support import GIT

from vulnerabilities.lockfiles import PART, python_name
from vulnerabilities.port import Answer, Finding, Package, ids_in, level_named, outside_program

NAME = "Dependabot"
SECONDS = 20
REMOTE = re.compile(r"(?:https://(?:[^@/]+@)?|ssh://git@|git@)github\.com[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")
ECOSYSTEMS = {"pip": "PyPI", "rust": "crates.io"}   # GitHub's names where OSV.dev's differ
OPEN = "dependabot/alerts?state=open&per_page=100"


def repository(project):
    """owner/name on github.com, from the origin remote, or None."""
    found = subprocess.run([*GIT, "-C", project, "remote", "get-url", "origin"], capture_output=True, text=True,
                           timeout=5, check=False)
    match = REMOTE.match(found.stdout.strip())
    return f"{match[1]}/{match[2]}" if match else None


def gh(program, around, *args):
    try:
        done = subprocess.run([program, "api", "--hostname", "github.com", *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=SECONDS, check=False, env=around)
    except (OSError, subprocess.SubprocessError):
        return None, ""
    return (True, done.stdout) if done.returncode == 0 else (False, done.stdout + done.stderr)


def pages(text):
    """The entries of every page: gh writes one list after another."""
    entries, at, decoder = [], 0, json.JSONDecoder()
    text = text.strip()
    while at < len(text):
        page, at = decoder.raw_decode(text, at)
        entries += page
        at += len(text[at:]) - len(text[at:].lstrip())
    return entries


def finding(alert):
    package = alert["dependency"]["package"]
    kind = package["ecosystem"]
    advisory = alert["security_advisory"]
    if not (PART.fullmatch(kind) and PART.fullmatch(package["name"])):
        raise ValueError(kind)
    name = python_name(package["name"]) if kind == "pip" else package["name"]
    return Finding(Package(ECOSYSTEMS.get(kind, kind), name, ""),
                   ids_in([advisory.get("ghsa_id"), advisory.get("cve_id")]),
                   level_named(alert["security_vulnerability"].get("severity")), NAME)


def ask(project):
    where = repository(project)
    if not where:
        return Answer()
    page = f"https://github.com/{where}/settings/security_analysis"
    program, around = outside_program("gh", project)
    if not program:
        return Answer(notes=[f"Dependabot: not asked: no gh command was found outside the project. Its page: {page}"])
    worked, text = gh(program, around, "--paginate", f"repos/{where}/{OPEN}")
    if worked:
        try:
            return Answer([finding(alert) for alert in pages(text)], ["Dependabot: on, and its open alerts were read."])
        except (ValueError, KeyError, TypeError, AttributeError):
            return Answer(notes=["Dependabot: its answer could not be read."])
    if worked is False and "alerts are disabled" in text:
        said = (f"its alerts are off for {where}. To turn them on, which only you do: {page}, or "
                f"`gh api -X PUT repos/{where}/vulnerability-alerts`.")
    else:
        said = ("can't tell whether its alerts are on, since this login may not see them or GitHub can't be reached. "
                f"Its page: {page}")
    return Answer(notes=[f"Dependabot: {said}"])
