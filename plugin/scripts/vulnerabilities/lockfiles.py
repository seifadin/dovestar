"""The packages a project's lock files name, each with its exact version (decision 0050). Nothing here runs anything;
it only reads text.

A package's name may only leave the computer when its lock file says that it comes from the public registry. One from
any other place (a company's registry, a git address, a folder), and one whose place the file doesn't give, is held
back and shown as not looked up. npm's file says it only as far as npm's
settings do (npm.py, settings). A requirements file doesn't say it
at all: pip takes its index from there, from other files, and from settings on any computer. What no reader here can
read is named, never passed over.
"""
import hashlib
import json
import os
import re
from dataclasses import dataclass, field

from vulnerabilities.port import Package

try:
    import tomllib
except ImportError:   # Python before 3.11
    tomllib = None

NPM = ("https://registry.npmjs.org/", "https://registry.yarnpkg.com/")   # the second is an alias of the first
PYPI = ("https://pypi.org/", "https://files.pythonhosted.org/")
CRATES = {"registry+https://github.com/rust-lang/crates.io-index", "sparse+https://index.crates.io/"}
PART = re.compile(r"[!-~]{1,214}")   # what may be printed of a name: npm's longest, and no spaces
# A package's name, with npm's scope or without. A scope is given to npm on a command line (npm.py), where Windows reads
# signs such as & as commands: a name with any other sign is held back, and not shown.
NAME = re.compile(r"(?:@[A-Za-z0-9._~-]{1,100}/)?[A-Za-z0-9._~-]{1,214}")
VERSION = re.compile(r"\d[\w.+!-]{0,99}")
ALIAS = re.compile(r"npm:(@?[^@]+)@(.+)")   # the first form of npm's file: "other": {"version": "npm:real@1.0.0"}
REQUIREMENTS = re.compile(r"(?:[\w.-]+[-_.])?requirements(?:[-_.][\w.-]+)?\.(?:txt|lock)")
UNSET = "undefined"   # what npm says of a setting nobody gave
# Lock files that are known and not read: their format needs a parser of its own, or doesn't say what is public.
NOT_READ = {"yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb", "go.sum", "Gemfile.lock", "composer.lock",
            "Pipfile.lock", "gradle.lockfile", "packages.lock.json", "mix.lock", "pubspec.lock", "pdm.lock",
            "pylock.toml", "deno.lock", "conda-lock.yml", "Podfile.lock", "Package.resolved"}


@dataclass
class Reading:
    packages: set = field(default_factory=set)
    held: set = field(default_factory=set)      # packages whose names stay here
    unplaced: set = field(default_factory=set)  # copies inside a package: not sent for that copy, sent for another
    unread: list = field(default_factory=list)  # what was not read, each with why

    def add(self, public, *package, inside=False):
        given = repr(package[1:])
        ecosystem, name, version = (part if isinstance(part, str) and PART.fullmatch(part) else "" for part in package)
        name = name if NAME.fullmatch(name) else ""
        unshown = "" if name and version else hashlib.sha256(given.encode(errors="replace")).hexdigest()
        kept = self.unplaced if inside else self.held
        known = public and name and VERSION.fullmatch(version)
        (self.packages if known else kept).add(Package(ecosystem, name, version, unshown))


def begins(address, places):
    return isinstance(address, str) and address.startswith(places)


def registries(settings):
    """(whether npm's default registry is the public one everywhere, the scopes that have another), from npm's settings
    in each folder (npm.py), None for one npm didn't tell. npm reads the public address in a lock file as whichever
    registry is set, and a private one may give that address itself, so the address alone doesn't say. With a scope of
    its own set, npm may take that scope's registry for every package."""
    default = all(told is not None and is_public(told.get("registry")) and not told.get("scope") for told in settings)
    return default, {name.removesuffix(":registry") for told in settings if told for name, value in told.items()
                     if name.endswith(":registry") and value != UNSET and not is_public(value)}


def is_public(address):
    return isinstance(address, str) and address.rstrip("/") + "/" == NPM[0]


def npm(text, reading):
    """A copy that a package carries inside itself has no address of its own (inBundle, or bundled in the first form of
    the file). It is public when its carrier is, has no scope, and says that it carries copies; else it is unplaced."""
    data = json.loads(text)
    if data.get("packages"):
        carries = {}   # by place: a package's place starts with that of the one that carries it
        for place, entry in sorted(data["packages"].items(), key=lambda item: item[0].count("node_modules/")):
            above, _, name = place.rpartition("node_modules/")
            if "node_modules/" not in place or entry.get("link"):
                continue   # the project itself, or a package of its own
            name, public = entry.get("name") or name, begins(entry.get("resolved"), NPM)
            inside = entry.get("resolved") is None and entry.get("inBundle") is True
            open_here = carries.get(above.rstrip("/"), False)
            carries[place] = open_here if inside else \
                public and not name.startswith("@") and bool(entry.get("bundleDependencies"))
            reading.add(open_here if inside else public, "npm", name, entry.get("version"), inside=inside)
        return
    waiting = [data.get("dependencies") or {}]   # the first version of the format: a tree
    while waiting:
        for name, entry in waiting.pop().items():
            other = ALIAS.fullmatch(entry.get("version") or "")
            reading.add(begins(entry.get("resolved"), NPM), "npm",
                        *(other.groups() if other else (name, entry.get("version"))),
                        inside=entry.get("resolved") is None and entry.get("bundled") is True)
            waiting.append(entry.get("dependencies") or {})


def python_name(name):
    return re.sub(r"[-_.]+", "-", name).lower() if isinstance(name, str) else name   # PEP 503


def poetry(text, reading):
    for entry in tomllib.loads(text).get("package", []):
        source = entry.get("source")   # Poetry writes one for a package that isn't from PyPI
        public = source is None or begins(source.get("url"), PYPI)
        reading.add(public, "PyPI", python_name(entry.get("name")), entry.get("version"))


def uv(text, reading):
    for entry in tomllib.loads(text).get("package", []):
        source = entry.get("source") or {}
        if {"virtual", "editable"} & set(source):
            continue   # the project itself
        reading.add(begins(source.get("registry"), PYPI), "PyPI", python_name(entry.get("name")),
                    entry.get("version"))


def cargo(text, reading):
    for entry in tomllib.loads(text).get("package", []):
        if "source" in entry:   # one with none is the project's own
            reading.add(entry["source"] in CRATES, "crates.io", entry.get("name"), entry.get("version"))


READERS = {"package-lock.json": npm, "npm-shrinkwrap.json": npm, "poetry.lock": poetry, "uv.lock": uv,
           "Cargo.lock": cargo}
TOML = (poetry, uv, cargo)


def shown(path):
    """A file's name as it may be printed: on one line, and not without end."""
    return "".join(c if c.isprintable() else "?" for c in path)[:200]


def is_npm(path):
    return READERS.get(os.path.basename(path)) is npm


def is_requirements(path):
    folder, name = os.path.split(path)
    return bool(REQUIREMENTS.fullmatch(name)) or (os.path.basename(folder) == "requirements" and name.endswith(".txt"))


def is_lock_file(path):
    name = os.path.basename(path)
    return name in READERS or name in NOT_READ or is_requirements(path) or bool(re.fullmatch(r"pylock\..+\.toml", name))


def read(texts, settings=()):
    """The Reading of some lock files, given as {path: text}, and of npm's settings where they are."""
    reading = Reading()
    for path, text in sorted(texts.items()):
        reader = READERS.get(os.path.basename(path))
        if text is None:
            reading.unread.append(f"{shown(path)}: it can't be read")
        elif is_requirements(path):
            reading.unread.append(f"{shown(path)}: a requirements file doesn't show whether its packages are public; "
                                  "uv.lock and poetry.lock do")
        elif reader is None:
            reading.unread.append(f"{shown(path)}: this kind of lock file is not read yet")
        elif reader in TOML and tomllib is None:
            reading.unread.append(f"{shown(path)}: reading it needs Python 3.11 or later")
        else:
            found = Reading()
            try:
                reader(text, found)
            except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
                reading.unread.append(f"{shown(path)}: its content isn't what its name says")
                continue
            reading.packages |= found.packages
            reading.held |= found.held
            reading.unplaced |= found.unplaced
    default, scopes = registries(settings)
    reading.held |= {p for p in reading.packages if p.ecosystem == "npm"
                     and (not default or p.name.partition("/")[0] in scopes)}
    names = {(p.ecosystem, p.name) for p in reading.held}   # held back once: held back everywhere, in any version
    reading.packages = {p for p in reading.packages if (p.ecosystem, p.name) not in names}
    reading.unplaced -= reading.packages
    return reading
