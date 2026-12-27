"""The packages a project's lock files name, each with its exact version (decision 0050). Nothing here runs anything;
it only reads text.

A package's name may only leave the computer when its lock file says that it comes from the public registry. One from
any other place (a company's registry, a git address, a folder), and one whose place the file doesn't give, is held
back and shown as not looked up. The files of npm, Yarn, pnpm and Bun say it only as far as their settings do (npm.py,
settings). A requirements file doesn't say it at all: pip takes its index from there, from other files, and from
settings on any computer. What no reader here can read is named, never passed over (decision 0062).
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
PACKAGIST = "https://packagist.org/downloads/"
RUBYGEMS = ("https://rubygems.org/", "https://index.rubygems.org/")
PUB = ("https://pub.dev", "https://pub.dartlang.org")   # the second is an alias of the first
CRATES = {"registry+https://github.com/rust-lang/crates.io-index", "sparse+https://index.crates.io/"}
PART = re.compile(r"[!-~]{1,214}")   # what may be printed of a name: npm's longest, and no spaces
# A package's name, with npm's scope or without. A scope is given to npm on a command line (npm.py), where Windows reads
# signs such as & as commands: a name with any other sign is held back, and not shown.
NAME = re.compile(r"(?:@[A-Za-z0-9._~-]{1,100}/)?[A-Za-z0-9._~-]{1,214}")
NAMES = {"Packagist": re.compile(r"[A-Za-z0-9._-]{1,100}/[A-Za-z0-9._-]{1,100}")}   # vendor/package; NAME elsewhere
VERSION = re.compile(r"\d[\w.+!-]{0,99}")
VERSIONS = {"Packagist": re.compile(r"v?\d[\w.+-]{0,99}")}   # as its tag is written, which OSV.dev knows it by
ALIAS = re.compile(r"npm:(@?[^@]+)@(.+)")   # the first form of npm's file: "other": {"version": "npm:real@1.0.0"}
REQUIREMENTS = re.compile(r"(?:[\w.-]+[-_.])?requirements(?:[-_.][\w.-]+)?\.(?:txt|lock)")
UNSET = "undefined"   # what npm says of a setting nobody gave
# Lock files that are known and not read, with why where there is something to do about it: these don't show which of
# their packages are private, and each has a check of its own.
UNSHOWN = "it doesn't show which packages are private; "
NOT_READ = {"go.sum": UNSHOWN + "`govulncheck ./...`, Go's own check, looks them up",
            "packages.lock.json": UNSHOWN + "`dotnet list package --vulnerable`, NuGet's own check, looks them up",
            "gradle.lockfile": UNSHOWN + "OWASP's dependency-check has a plugin for Gradle that looks them up",
            "bun.lockb": "it is no text; `bun install --save-text-lockfile` writes one that is read",
            **dict.fromkeys(("pdm.lock", "deno.lock", "conda-lock.yml", "Podfile.lock", "Package.resolved"),
                            "this kind of lock file is not read yet")}
PYLOCK = re.compile(r"pylock(?:\..+)?\.toml")   # PEP 751


@dataclass
class Reading:
    packages: set = field(default_factory=set)
    held: set = field(default_factory=set)      # packages whose names stay here
    unplaced: set = field(default_factory=set)  # copies inside a package: not sent for that copy, sent for another
    unread: list = field(default_factory=list)  # what was not read, each with why

    def add(self, public, *package, inside=False):
        given = repr(package[1:])
        ecosystem, name, version = (part if isinstance(part, str) and PART.fullmatch(part) else "" for part in package)
        name = name if NAMES.get(ecosystem, NAME).fullmatch(name) else ""
        unshown = "" if name and version else hashlib.sha256(given.encode(errors="replace")).hexdigest()
        kept = self.unplaced if inside else self.held
        known = public and name and VERSIONS.get(ecosystem, VERSION).fullmatch(version)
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


def pylock(text, reading):
    """PEP 751: a package names its index, or the addresses of its files, or both; all of them have to be PyPI's."""
    for entry in tomllib.loads(text).get("packages", []):
        files = [entry.get("sdist"), entry.get("archive"), *(entry.get("wheels") or [])]
        places = [entry.get("index"), *(file.get("url") for file in files if file)]
        given = [place for place in places if place is not None]
        elsewhere = {"vcs", "directory", "archive"} & set(entry)
        reading.add(bool(given) and not elsewhere and all(begins(place, PYPI) for place in given), "PyPI",
                    python_name(entry.get("name")), entry.get("version"))


def pipenv(text, reading):
    """A package names its source only where it isn't the first one, or nothing: so it is public where every source is
    PyPI, or where the one it names is."""
    data = json.loads(text)
    sources = {source.get("name"): begins(source.get("url"), PYPI) for source in data["_meta"]["sources"]}
    everywhere = bool(sources) and all(sources.values())
    for group in (value for key, value in data.items() if key != "_meta"):   # default, develop and his own groups
        for name, entry in group.items():
            pinned = str(entry.get("version") or "").removeprefix("==")
            public = everywhere or sources.get(entry.get("index")) is True
            reading.add(public and not {"git", "path", "file"} & set(entry), "PyPI", python_name(name), pinned)


def composer(text, reading):
    """Only Packagist gives a package the address its installations are told to."""
    data = json.loads(text)
    for entry in [*(data.get("packages") or []), *(data.get("packages-dev") or [])]:
        reading.add(entry.get("notification-url") == PACKAGIST, "Packagist", entry.get("name"), entry.get("version"))


GEM = re.compile(r" {4}(\S+) \(([^()-]+)(?:-[^()]*)?\)")   # nokogiri (1.16.0-x86_64-linux): the platform is no version


def bundler(text, reading):
    """The gems of a GEM section come from its remotes: public where RubyGems is the only one."""
    if not re.search(r"(?m)^DEPENDENCIES", text):
        raise ValueError("Gemfile.lock")
    for section in re.split(r"\n(?=\S)", text):
        kind = section.partition("\n")[0].strip()
        remotes = re.findall(r"(?m)^ {2}remote: (\S+)", section)
        public = kind == "GEM" and bool(remotes) and all(remote.rstrip("/") + "/" in RUBYGEMS for remote in remotes)
        if kind in ("GEM", "GIT", "PATH", "PLUGIN SOURCE"):
            for gem in filter(None, map(GEM.fullmatch, section.split("\n"))):
                reading.add(public, "RubyGems", gem[1], gem[2])


HEX = re.compile(r'\s*"[^"]+": \{:(\w+), (.*)\},?')
HEX_PACKAGE = re.compile(r':?"?([a-z]\w*)"?, "([^"]+)", "[0-9a-f]*", \[.*\], "([^"]+)"(?:, "[0-9a-f]*")?')


def mix(text, reading):
    """One package on a line, with the repository it is from: hexpm, or hexpm:<organisation> for a private one."""
    for line in text.splitlines():
        kind = HEX.fullmatch(line)
        if kind:
            found = HEX_PACKAGE.fullmatch(kind[2]) if kind[1] == "hex" else None
            reading.add(bool(found) and found[3] == "hexpm", "Hex", *((found[1], found[2]) if found else ("", line)))
        elif line.strip() not in ("", "%{", "}"):
            raise ValueError(line)


def blocks(text, depth):
    """[(key, the lines below it)] of the keys at a depth of spaces, for the plain YAML that these programs write."""
    found = []
    for line in text.splitlines():
        if re.match(rf" {{{depth}}}[^\s#]", line) or (depth == 0 and re.match(r"[^\s#]", line)):
            key, _, value = line.strip().partition(": ") if ": " in line else (line.strip().removesuffix(":"), "", "")
            found.append((key.strip("'\""), [value] if value else []))
        elif found and line.strip():
            found[-1][1].append(line)
    return found


def value_of(lines, key, depth):
    """The value of `key: value` at a depth among some lines, without its quotes, or None."""
    begin = " " * depth + key + ": "
    return next((line[len(begin):].strip().strip("'\"") for line in lines if line.startswith(begin)), None)


def pub(text, reading):
    if not re.search(r"(?m)^(?:packages|sdks):", text):
        raise ValueError("pubspec.lock")
    for section, lines in blocks(text, 0):
        for name, entry in blocks("\n".join(lines), 2) if section == "packages" else []:
            source, place = value_of(entry, "source", 4), value_of(entry, "url", 6)
            if source != "sdk":   # Flutter's own
                reading.add(source == "hosted" and (place or "").rstrip("/") in PUB, "Pub", name,
                            value_of(entry, "version", 4))


def pnpm(text, reading):
    """A package from the registry that is set has only a checksum; one from elsewhere says where (tarball, repo)."""
    version = re.search(r"(?m)^lockfileVersion: '?(\d+)", text)
    if not version or int(version[1]) < OLDEST_PNPM:
        raise ValueError("lockfileVersion")
    for section, lines in blocks(text, 0):
        for key, entry in blocks("\n".join(lines), 2) if section == "packages" else []:
            name, _, pinned = key.removeprefix("/").partition("(")[0].rpartition("@")
            place = value_of(entry, "resolution", 4) or ""
            public = bool(re.fullmatch(r"\{integrity: [\w+/=-]+\}", place)) and VERSION.fullmatch(pinned)
            reading.add(bool(public), "npm", name, pinned)


def yarn(text, reading):
    if re.search(r"(?m)^__metadata:", text):
        return berry(text, reading)
    if "# yarn lockfile v1" not in text:
        raise ValueError("yarn.lock")
    for key, entry in blocks(text, 0):
        spec = key.split(", ")[0].strip("'\"")
        other = re.fullmatch(r"@?[^@]+@npm:(@?[^@]+)(?:@.*)?", spec)   # an alias of another package
        name = other[1] if other else spec[0] + spec[1:].partition("@")[0]
        lines = [re.sub(r"^( {2}\w+) ", r"\1: ", line) for line in entry]
        named = "://" not in spec   # an address written by hand: the name is the project's own word for it
        reading.add(named and begins(value_of(lines, "resolved", 2), NPM), "npm", name, value_of(lines, "version", 2))
    return None


def berry(text, reading):
    """Yarn 2 and later: "ms@npm:2.1.3" is from the registry that is set; the project's own are at workspace:."""
    for key, entry in blocks(text, 0):
        spec = value_of(entry, "resolution", 2)
        if key == "__metadata" or (spec and "@workspace:" in spec):
            continue
        found = re.fullmatch(r"(@?[^@]+)@npm:([^:]+)", spec or "")
        reading.add(bool(found), "npm", *((found[1], found[2]) if found else ("", spec or key)))


def bun(text, reading):
    """JSON with a comma after the last item: {"packages": {"ms": ["ms@2.1.3", "", {…}, "sha512-…"]}}. The second is
    the registry where it isn't the one that is set."""
    data = json.loads(re.sub(r",(?=\s*[}\]])", "", text))
    for entry in data["packages"].values():
        name, _, pinned = entry[0].rpartition("@")
        if not pinned.startswith("workspace:"):
            reading.add(entry[1:2] == [""] and len(entry) == BUN_PARTS, "npm", name, pinned)


OLDEST_PNPM = 6   # the first form with name@version as a key is 6
BUN_PARTS = 4
READERS = {"package-lock.json": npm, "npm-shrinkwrap.json": npm, "yarn.lock": yarn, "pnpm-lock.yaml": pnpm,
           "bun.lock": bun, "poetry.lock": poetry, "uv.lock": uv, "Pipfile.lock": pipenv, "Cargo.lock": cargo,
           "composer.lock": composer, "Gemfile.lock": bundler, "mix.lock": mix, "pubspec.lock": pub}
TOML = (poetry, uv, cargo, pylock)


def reader_of(path):
    name = os.path.basename(path)
    return pylock if PYLOCK.fullmatch(name) else READERS.get(name)


def shown(path):
    """A file's name as it may be printed: on one line, and not without end."""
    return "".join(c if c.isprintable() else "?" for c in path)[:200]


def manager(path, text):
    """The program whose settings say which registry this lock file's packages come from, or None where it says so
    itself: npm, yarn (1), berry (Yarn 2 and later), pnpm or bun."""
    reader = reader_of(path)
    if reader is yarn:
        return "berry" if re.search(r"(?m)^__metadata:", text or "") else "yarn"
    return {npm: "npm", pnpm: "pnpm", bun: "bun"}.get(reader)


def is_requirements(path):
    folder, name = os.path.split(path)
    return bool(REQUIREMENTS.fullmatch(name)) or (os.path.basename(folder) == "requirements" and name.endswith(".txt"))


def is_lock_file(path):
    name = os.path.basename(path)
    return reader_of(path) is not None or name in NOT_READ or is_requirements(path)


MERGING = re.compile(r"(?m)^(?:<{7}|>{7}) ")   # git's marks of a conflict


def whole(text):
    """A lock file's text as its reader takes it; a file in the middle of a merge is none."""
    if MERGING.search(text):
        raise ValueError(text[:0])
    return text.replace("\r\n", "\n").removeprefix("\ufeff")


def read(texts, settings=(), mirrored=()):
    """The Reading of some lock files, given as {path: text}, and of the settings npm.py found where they are. mirrored:
    the ecosystems whose packages come through a mirror that is set, which no lock file shows."""
    reading = Reading()
    for path, text in sorted(texts.items()):
        reader = reader_of(path)
        if text is None:
            reading.unread.append(f"{shown(path)}: it can't be read")
        elif is_requirements(path):
            reading.unread.append(f"{shown(path)}: a requirements file doesn't show whether its packages are public; "
                                  "uv.lock and poetry.lock do")
        elif reader is None:
            reading.unread.append(f"{shown(path)}: {NOT_READ[os.path.basename(path)]}")
        elif reader in TOML and tomllib is None:
            reading.unread.append(f"{shown(path)}: reading it needs Python 3.11 or later")
        else:
            found = Reading()
            try:
                reader(whole(text), found)
            except (ValueError, TypeError, AttributeError, LookupError, RecursionError):
                reading.unread.append(f"{shown(path)}: its content isn't what its name says")
                continue
            reading.packages |= found.packages
            reading.held |= found.held
            reading.unplaced |= found.unplaced
    default, scopes = registries(settings)
    reading.held |= {p for p in reading.packages if p.ecosystem == "npm"
                     and (not default or p.name.partition("/")[0] in scopes)}
    reading.held |= {p for p in reading.packages if p.ecosystem in mirrored}
    names = {(p.ecosystem, p.name) for p in reading.held}   # held back once: held back everywhere, in any version
    reading.packages = {p for p in reading.packages if (p.ecosystem, p.name) not in names}
    reading.unplaced -= reading.packages
    return reading
