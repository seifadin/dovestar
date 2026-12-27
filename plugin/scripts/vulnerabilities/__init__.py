"""Dovestar's check for known vulnerabilities in a project's packages (card 0023, decision 0050): one place that asks,
and each service behind it an adapter (osv.py, npm.py, github.py; port.py says what one is).

  python3 guard_state.py vulnerabilities --file <state file> --project DIR [--base COMMIT]

It reads the project's lock files (lockfiles.py) as they are now and as they were before the change, asks OSV.dev and
npm, reads Dependabot's alerts where there are some, and prints what was found: what the
change adds first, then what was there. The result is kept in the chat's state, tied to the text of the lock files, and
the hand-over's check (checks/delivery.py) reads it there: no hook asks a service anything.

Before the change means the commit where the work left the remote's default branch, so a change stays one after it is
committed, and after its own branch is pushed.
"""
import hashlib
import json
import os
import re
import subprocess

import profile_snapshot
from hook_support import GIT, single_repository
from project_facts import NEVER_READ, project_files

from vulnerabilities import github, lockfiles, npm, osv
from vulnerabilities.lockfiles import shown
from vulnerabilities.port import SERIOUS, Finding, Package, Unreachable, highest, nothing_says

SHOWN = 40   # findings printed of each group; the rest are counted
OFF_LINE = "`- Vulnerability check: off` under `## Caps` in .dovestar/profile.md"


NOTICE = ("Known vulnerabilities in this project's packages. The names and versions of those shown to come "
          f"from a public registry are sent to OSV.dev and npm; the line {OFF_LINE} turns this off.")
HELD_SHOWN = 10   # packages named that were not sent


class NoSuchCommit(subprocess.SubprocessError):
    def __init__(self, name):
        super().__init__(f"no commit {name}")


def git(project, *args):
    done = subprocess.run([*GIT, "-C", project, *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=10, check=False)
    return done.stdout if done.returncode == 0 else None


def remote_heads(project):
    """The names a remote's default branch may have here, origin's first. Whole names, so that no local branch or tag
    of the same name stands in for one."""
    remotes = (git(project, "remote") or "").split()
    for remote in sorted(remotes, key=lambda r: r != "origin"):
        yield from (f"refs/remotes/{remote}/{name}" for name in ("HEAD", "main", "master"))


def commit(project, name):
    """The commit a name stands for here, or None."""
    if not isinstance(name, str) or not name or name.startswith("-"):
        return None
    try:
        return (git(project, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}") or "").strip() or None
    except (OSError, ValueError):   # a text that no command line can hold
        return None


def base_of(project, given=None, since=None):
    """The commit the change is compared with: the one given, where it is known here, else where the work left a
    remote's default branch, so that a branch of its own counts whole though it was pushed. Where no such branch is
    known here, the last commit before the plan's yes (since, in seconds); with no plan, the upstream branch or the last
    commit. None where there is no such commit."""
    named = commit(project, given)
    if named:
        return named
    last = commit(project, "HEAD")
    if not last:
        return None
    for remote in remote_heads(project):
        found = (git(project, "merge-base", "HEAD", remote) or "").strip()
        if found:
            return found
    if since:
        return (git(project, "rev-list", "-1", f"--before={int(since)}", "HEAD") or "").strip() or None
    return (git(project, "merge-base", "HEAD", "@{upstream}") or "").strip() or last


def inside_repository(folder):
    """Whether a .git stands in the folder or above it, whatever git itself says of it."""
    folder = os.path.abspath(folder)
    return os.path.lexists(os.path.join(folder, ".git")) or (
        folder != os.path.dirname(folder) and inside_repository(os.path.dirname(folder)))


def text_now(project, path):
    try:
        with open(os.path.join(project, path), encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def mine(path):
    """Whether a path is a lock file of the project, not of a package installed in it."""
    return lockfiles.is_lock_file(path) and not NEVER_READ & set(path.split("/"))


def changed(project, base):
    """{lock file: (its text before the change or None, its text now or None)} for each one that differs."""
    listed = git(project, "diff", "--name-only", "--no-renames", "--relative", "-z", base) if base else None
    if base and listed is None:
        raise subprocess.SubprocessError(base)   # an unknown difference is no empty one
    others = git(project, "ls-files", "-o", *([] if base else ["-c"]), "-z", "--exclude-standard")   # none: all are
    if others is None and inside_repository(project):
        raise subprocess.SubprocessError("ls-files")
    names = {n for n in ((listed or "") + "\0" + (others or "")).split("\0") if n and mine(n)}
    return {n: (git(project, "show", f"{base}:./{n}") if base else None, text_now(project, n)) for n in sorted(names)}


def key(files):
    """What a result is tied to: the lock files that differ, before and now."""
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode(errors="replace")).hexdigest()


def repository(folder):
    return single_repository(folder) or folder


def merged(findings):
    """Each vulnerability of a package once, whichever services and records name it: those that share an identifier."""
    out = []
    for one in findings:
        same = [f for f in out if f.package == one.package and f.ids & one.ids]
        out = [f for f in out if f not in same]
        group = [*same, one]
        out.append(Finding(one.package, frozenset().union(*(f.ids for f in group)), highest(f.level for f in group),
                           " and ".join(dict.fromkeys(name for f in group for name in f.service.split(" and ")))))
    return out


def ask_services(packages):
    """(findings, the packages nobody answered for, notes). npm answers for its packages with a scope, since those
    may be private there; OSV.dev for the others, and npm for its own among them where OSV.dev can't be reached."""
    own = {p for p in packages if p.ecosystem == "npm"}
    scoped = {p for p in own if p.name.startswith("@")}
    findings, silent, notes = [], set(packages), []
    for service, meant in ((osv, packages - scoped), (npm, own)):
        mine = meant & silent
        if mine:
            try:
                findings += service.ask(mine)
                silent -= mine
                notes.append(f"{service.NAME}: asked about {len(mine)} packages.")
            except Unreachable as error:
                notes.append(f"{service.NAME}: could not be asked ({error}).")
    return findings, silent, notes


def about(finding):
    version = f" {finding.package.version}" if finding.package.version else ""
    names = sorted(finding.ids, key=lambda i: (not i.startswith("GHSA-"), i))
    return (f"{finding.package.name}{version} ({finding.package.ecosystem}): {finding.level}, "
            f"{', '.join(names) or 'no identifier'}")


def judge(before, now, findings):
    """(what the change adds, what was there): a vulnerability is added when a package that is new, or new in this
    version, has it and no version of that package before the change did."""
    added, older = [], []   # judged record by record, and merged after: one that names two faults hides neither
    fresh = now.packages - before.packages
    for one in findings:
        if one.package not in now.packages:
            continue   # asked only to know what was there before
        known = any(f.package in before.packages and f.ids & one.ids and
                    (f.package.ecosystem, f.package.name) == (one.package.ecosystem, one.package.name)
                    for f in findings)
        (added if one.package in fresh and not known else older).append(one)
    added = merged(added)
    return added, [o for o in merged(older) if not any(a.package == o.package and a.ids & o.ids for a in added)]


# A mirror serves a registry's packages, and may serve others under its name, which the lock file then can't show.
# {lock file: (ecosystem, the settings files that can name one, their words for it, the variables that can, {a variable
# that says where a settings file is: the file's name in that folder, "" where it names the file itself})}
MIRROR = re.compile("mirror", re.IGNORECASE)
# Hex can be given any address as that of its own registry.
ELSEWHERE = re.compile(r"mirror|https?://(?!(?:[\w-]+\.)*hex\.pm\b)", re.IGNORECASE)
MIRRORS = {"Gemfile.lock": ("RubyGems", (".bundle/config", "bundle/config"), MIRROR,
                            re.compile(r"BUNDLE_MIRROR.*", re.IGNORECASE),
                            {"BUNDLE_APP_CONFIG": "config", "BUNDLE_USER_HOME": "config", "BUNDLE_USER_CONFIG": ""}),
           "mix.lock": ("Hex", (".hex/hex.config", "hex/hex.config"), ELSEWHERE,
                        re.compile(r"HEX_(?:MIRROR\w*|\w*URL)", re.IGNORECASE),
                        {"HEX_HOME": "hex.config"}),
           "Pipfile.lock": ("PyPI", (), MIRROR, re.compile(r"PIPENV_PYPI_MIRROR", re.IGNORECASE), {})}


def mirrored(project, names):
    """The ecosystems of these lock files for which a mirror is set here."""
    found = set()
    for name in names:
        if os.path.basename(name) not in MIRRORS:
            continue
        ecosystem, files, says, variables, places = MIRRORS[os.path.basename(name)]
        folder = os.path.join(project, os.path.dirname(name))
        told = [os.path.join(folder, os.environ[p], file).rstrip(os.sep)
                for p, file in places.items() if os.environ.get(p)]
        if not nothing_says(folder, files, says, variables, told):
            found.add(ecosystem)
    return found


def look(project, given=None, since=None):
    """The check's result: {key, serious, lines}."""
    base = base_of(project, given, since)
    files = changed(project, base)
    texts = {n: text_now(project, n) for n in project_files(project) if mine(n)}
    earlier = {n: old for n, (old, _) in files.items() if old is not None}
    scopes = {p.name.partition("/")[0] for given in (texts, earlier) for p in lockfiles.read(given).packages
              if p.ecosystem == "npm" and p.name.startswith("@")}
    written_by = {(lockfiles.manager(n, text), os.path.dirname(n)) for given in (texts, earlier)
                  for n, text in given.items()}
    settings = [one for program, folder in sorted(w for w in written_by if w[0])
                for one in npm.registries_of(program, os.path.join(project, folder), project, scopes)]
    through = mirrored(project, {*texts, *earlier})
    now = lockfiles.read({n: t for n, t in texts.items() if t is not None or n not in files}, settings, through)
    before = lockfiles.read({**{n: t for n, t in texts.items() if n not in files}, **earlier}, settings, through)
    renewed = {(p.ecosystem, p.name) for p in now.packages - before.packages}
    held = {(p.ecosystem, p.name) for p in now.held | before.held}
    asked = {p for p in now.packages | {b for b in before.packages if (b.ecosystem, b.name) in renewed}
             if (p.ecosystem, p.name) not in held}
    findings, silent, notes = ask_services(asked)
    added, older = judge(before, now, findings)
    alerts = github.ask(project)
    seen = [*added, *older]
    others = [a for a in merged(alerts.findings)
              if not any((s.package.ecosystem, s.package.name) == (a.package.ecosystem, a.package.name)
                         and s.ids & a.ids for s in seen)]
    lines = [NOTICE, *notes, *alerts.notes,
             f"The change is what differs from {base[:12] if base else 'an empty project'}."]
    if not texts:
        lines.append("No lock file here, so there is no package to ask about.")
    if silent & now.packages:
        lines.append(f"NOT CHECKED: {len(silent & now.packages)} packages, since no service could be asked about them.")
    kept = now.held | now.unplaced
    if kept:
        names = sorted({p.name for p in kept if p.name})
        shown = [*names[:HELD_SHOWN], *(["..."] if names[HELD_SHOWN:] else [])]
        unshown = sum(not p.name for p in kept)
        shown += [f"{unshown} with a name that is not shown, for its signs"] if unshown else []
        lines.append(f"Not sent, so not checked: {len(kept)} packages that their lock file, or the settings of the "
                     "program that wrote it, don't show to come from a public registry: "
                     f"{', '.join(shown)}.")
    lines += [f"Not read, so not checked: {why}." for why in now.unread]
    for title, group in (("Added by this change", added), ("There before this change", [*older, *others])):
        first = sorted(group, key=lambda f: (f.level not in SERIOUS, f.package, sorted(f.ids)))[:SHOWN]
        lines.append(f"{title}: {len(group) or 'none found'}" + (":" if group else "."))
        lines += [f"- {about(f)} (from {f.service})" for f in first]
        if len(group) > SHOWN:
            lines.append(f"- and {len(group) - SHOWN} more")
    return {"key": key(files), "serious": sorted(about(f) for f in added if f.level in SERIOUS), "lines": lines}


def is_off(profile):
    return (profile.get("caps") or {}).get("vulnerabilities") is False


def turned_off(folder):
    """Whether its owner turned the check off: in the settings of the folder, or of one above it, where the hooks look
    too."""
    place = os.path.abspath(folder)
    while not (os.path.isfile(os.path.join(place, ".dovestar", "profile.md"))
               and is_off(profile_snapshot.load_disk(place, explicit=True))):
        if place == os.path.dirname(place):
            return False
        place = os.path.dirname(place)
    return True


def check(folder, base=None, since=None):
    """The result for the project in a folder, or None when its owner turned the check off."""
    project = repository(os.path.abspath(folder))
    if turned_off(project):
        return None
    if base and not commit(project, base):
        raise NoSuchCommit(base)   # said to whoever gave it, not replaced in silence
    return look(project, base, since)


__all__ = ["Package", "base_of", "changed", "check", "commit", "is_off", "key", "look", "repository", "shown",
           "turned_off"]
