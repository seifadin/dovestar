"""The vulnerability port's shapes (decision 0050): what a service is asked, and what it answers.

A service is an adapter for one place that knows of vulnerabilities. One that is asked about packages is a function
ask(packages) -> [Finding, ...], which raises Unreachable when it can't answer for every one of them: half an answer
would read as a clean one. One that is asked about the repository (Dependabot) says what it can in an Answer.

What a service writes in its own words (a title, a description) is never kept: the output is read by an assistant, and
only identifiers and levels in a known form go into it.
"""
import hashlib
import http.client
import json
import os
import re
import shutil
import time
import urllib.request
from dataclasses import dataclass, field

# The levels of CVSS (FIRST, Qualitative Severity Rating Scale), malware above them, and "unknown" where none is given.
LEVELS = ("unknown", "low", "medium", "high", "critical", "malware")
SERIOUS = ("high", "critical", "malware")
NAMES = {"moderate": "medium"}   # GitHub's and npm's word for it
SECONDS = 10   # without a byte from the service
WHOLE = 30     # the whole of an answer, its headers aside
ANSWER_LIMIT = 32 * 1024 * 1024   # bytes; OSV.dev's own limit for an answer
TOO_LONG = "its answer is too long"
WRONG_FORM = "its answer isn't in the form it documents"
# The forms the open databases use: GHSA-xxxx-xxxx-xxxx, CVE-2021-44906, PYSEC-2021-1, MAL-2026-1, npm-1179.
ID = re.compile(r"GHSA(?:-[0-9a-z]{4}){3}|[A-Z]{2,12}-\d{4}-\d{1,9}|npm-\d{1,9}")
TOO_SLOW = "it answers too slowly"


class Unreachable(Exception):
    """A service that can't be reached, or whose answer can't be read."""


@dataclass(frozen=True, order=True)
class Package:
    ecosystem: str   # as OSV.dev names it: npm, PyPI, crates.io, Packagist, RubyGems, Hex, Pub
    name: str
    version: str
    unshown: str = ""   # tells apart two packages held back for a name that is not shown


@dataclass(frozen=True)
class Finding:
    package: Package   # its version is "" where the service names none
    ids: frozenset     # the vulnerability's identifiers, aliases included
    level: str = "unknown"
    service: str = ""


@dataclass
class Answer:
    findings: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def outside_path(project):
    """PATH without the project's own folders, reached by a link or not, and without relative ones: a program that a
    service needs is the user's, never a file of the project."""
    root = os.path.join(os.path.realpath(project), "")
    return os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep)
                           if os.path.isabs(p) and not os.path.join(os.path.realpath(p), "").startswith(root))


def outside_program(name, project):
    """(a program's path, the environment to run it in), neither from inside the project, or (None, None)."""
    path = outside_path(project)
    found = shutil.which(name, path=path) or ""
    # Windows looks in the current folder first, whatever the path says: then it is no whole path, or refused below.
    places = {os.path.normpath(p) for p in path.split(os.pathsep)}
    root = os.path.join(os.path.realpath(project), "")   # a link to a file of the project is that file
    if not os.path.isabs(found) or os.path.normpath(os.path.dirname(found)) not in places or \
            os.path.realpath(found).startswith(root):
        return None, None
    return found, {**os.environ, "PATH": path, "NoDefaultCurrentDirectoryInExePath": "1"}


def nothing_says(folder, names, words, variables, files=()):
    """Whether no file of these names, in the folder, above it or in the user's own places, holds one of the words, and
    no variable of this form is set. files: more files to look in."""
    if any(variables.fullmatch(name) for name in os.environ):
        return False
    home, folder = os.path.expanduser("~"), os.path.abspath(folder)
    where = {folder, home, os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")}
    while folder != os.path.dirname(folder):
        folder = os.path.dirname(folder)
        where.add(folder)
    for path in [*files, *(os.path.join(place, name) for place in where for name in names)]:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                if words.search(f.read()):
                    return False
        except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
            continue
        except OSError:
            return False   # there, and not to be read
    return True


def level_named(word):
    word = word.strip().lower() if isinstance(word, str) else ""
    word = NAMES.get(word, word)
    return word if word in LEVELS else "unknown"


def highest(levels):
    return max(levels, key=LEVELS.index, default="unknown")


def ids_in(values):
    """The identifiers among some values. One in no known form is replaced by a digest of it: it still tells two
    vulnerabilities apart, and nothing a stranger wrote is printed."""
    texts = [v for v in values if isinstance(v, str) and v]
    known = frozenset(v for v in texts if ID.fullmatch(v))
    return known or frozenset(f"other-{hashlib.sha256(v.encode(errors='replace')).hexdigest()[:8]}" for v in texts[:1])


def fetch(url, body=None):
    """The JSON a service answers, or Unreachable. Only the fixed addresses of the adapters are asked."""
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json",
                                                              "User-Agent": "dovestar"})
    try:
        with urllib.request.urlopen(request, timeout=SECONDS) as answer:
            text, end = b"", time.monotonic() + WHOLE
            while more := answer.read1(1 << 20):
                text += more
                if len(text) > ANSWER_LIMIT or time.monotonic() > end:
                    raise Unreachable(TOO_LONG if len(text) > ANSWER_LIMIT else TOO_SLOW)
            if getattr(answer, "length", None):   # it broke off
                raise http.client.IncompleteRead(b"")
        return json.loads(text)
    # URLError, a timeout and a bad certificate are OSErrors
    except (OSError, http.client.HTTPException, ValueError, RecursionError) as error:
        raise Unreachable(getattr(error, "code", None) or error.__class__.__name__) from error
