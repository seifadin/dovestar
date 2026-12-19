"""Dovestar settings bundle: one file to move a project's Dovestar settings and records between
machines or chats, and to keep a copy.

    python3 settings_bundle.py export --profile PROFILE [--points LIST] --out FILE
    python3 settings_bundle.py import FILE --profile PROFILE [--points LIST] [--apply SECTIONS]
    python3 settings_bundle.py handoff-path --points LIST --project DIR   (where this project's handoff goes)

LIST is this chat's open-points list, the file the Dovestar reminder names: only that one, since the
plugin's data folder holds every project's lists, and the script is told the file rather than guessing
the folder (the shell that runs it may not know it).

The bundle holds what the user wrote or the work produced, never the plugin's own files: the project
profile (settings, models, practices, accepted warnings, and nothing else), this
chat's open-points list, and the handoff in the plugin's data folder if there is one. It never adds keys or the
hooks' error log; what the user wrote is copied as written, so read it before sharing. Import
shows, section by section, what would change; it writes only the sections named after --apply
(profile, open-points, handoff), each after the user's yes.
"""
import argparse
import difflib
import hashlib
import json
import os
import re
import sys
import time

from open_points import path_for  # only its file names: the folder is the one --points names

FORMAT, VERSION = "dovestar-settings", 1
SECTIONS = ("profile", "open-points", "handoff")
HANDOFFS = "handoffs"   # in the plugin's data folder, beside open-points/: one file per project (the handoff skill)
HERE = os.path.dirname(os.path.abspath(__file__))


class Refused(ValueError):
    """A bundle, section or name this script won't use; the message says which and why."""

    def __init__(self, what, why):
        super().__init__(f"{what}: {why}")


def points_path(path):
    """This chat's open-points list, as the reminder names it: a .md file in an open-points folder."""
    if not path:
        raise Refused("open-points", "name this chat's list with --points (the file the Dovestar reminder names)")
    folder = os.path.dirname(os.path.abspath(path))
    name = os.path.basename(path)
    made_by_open_points = name.endswith(".md") and os.path.basename(path_for(name[:-3])) == name
    if not made_by_open_points or os.path.basename(folder) != "open-points" or os.path.islink(folder):
        raise Refused(path, "not an open-points list (a .md file in the plugin's open-points folder)")
    return path


def same_file(a, b):
    """The same file by any path: links followed, and a case-insensitive disk allowed for."""
    if os.path.exists(a) and os.path.exists(b):
        return os.path.samefile(a, b)
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def plugin_version():
    with open(os.path.join(HERE, "..", ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
        return json.load(f)["version"]


def read(path):
    if not os.path.isfile(path) or os.path.islink(path):
        return None
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def project_of(profile_path):
    """The project a profile belongs to: the folder above .dovestar/, else the profile's own folder."""
    folder = os.path.dirname(os.path.abspath(profile_path))
    return os.path.dirname(folder) if os.path.basename(folder) == ".dovestar" else folder


def handoff_path(points, project):
    """One project's handoff, in the plugin's data folder above this chat's list (decision 0025: never in the
    project), named by the project so two projects never share one (card 0007)."""
    if not points or not project:
        return None
    real = os.path.realpath(project)
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.basename(real)).strip("-.") or "project"
    key = hashlib.sha256(real.encode("utf-8", "surrogateescape")).hexdigest()[:12]
    data = os.path.dirname(os.path.dirname(os.path.abspath(points_path(points))))
    return os.path.join(data, HANDOFFS, f"{name}-{key}.md")


def bundle(profile_path, points=None):
    return {
        "format": FORMAT, "version": VERSION, "plugin_version": plugin_version(),
        "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "profile": read(profile_path),
        "open-points": read(points_path(points)) if points else None,
        "handoff": read(handoff_path(points, project_of(profile_path))) if points else None,
    }


def load(path):
    """The bundle, checked whole before anything is shown or written."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise Refused(path, "not a Dovestar settings bundle")
    if isinstance(data.get("version"), bool) or data.get("version") != VERSION:
        raise Refused(path, f"bundle version {data.get('version')!r}; this plugin reads version {VERSION}")
    for key in SECTIONS:
        if data.get(key) is not None and not isinstance(data[key], str):
            raise Refused(path, f"{key} is not text")
    return data


def diff(old, new, name):
    if old == new:
        return f"{name}: unchanged"
    if new is None:
        return f"{name}: not in the bundle; kept as it is"
    if old is None:
        return f"{name}: new"
    old_lines, new_lines = (old or "").splitlines(), (new or "").splitlines()
    lines = difflib.unified_diff(old_lines, new_lines, name, name + " (bundle)", lineterm="")
    return "\n".join(lines)


def targets(profile_path, points):
    """Where each section goes."""
    return {"profile": profile_path, "open-points": points_path(points) if points else None,
            "handoff": handoff_path(points, project_of(profile_path))}


def changes(data, profile_path, points=None):
    """Each section's change, as text for the user to read before anything is written."""
    out = []
    for section, path in targets(profile_path, points).items():
        if path is None:
            note = "no list named with --points; not taken" if data.get(section) else "none"
            out.append(f"{section}: {note}")
        else:
            out.append(diff(read(path), data.get(section), section))
    unknown = sorted(set(data) - {"format", "version", "plugin_version", "exported_at", *SECTIONS})
    if unknown:
        out.append(f"not known to this plugin version, left out: {', '.join(unknown)}")
    if data.get("plugin_version") != plugin_version():
        out.append(f"exported by plugin {data.get('plugin_version')}; this is plugin {plugin_version()}")
    return "\n\n".join(out)


def write(path, text):
    """Whole or not at all: a new file beside the old one, then swapped in."""
    if os.path.islink(path):
        raise Refused(path, "a link: not written")
    if os.path.exists(path) and not os.path.isfile(path):
        raise Refused(path, "not a plain file: not written")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    temp = f"{path}.dovestar-{os.getpid()}.tmp"
    try:
        with open(temp, "x", encoding="utf-8") as f:
            f.write(text)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)


def apply(data, profile_path, sections, points=None):
    """Writes the named sections; returns the files written. Every check runs before the first write."""
    for section in sections:
        if section not in SECTIONS:
            raise Refused(repr(section), f"unknown section; one of {', '.join(SECTIONS)}")
    where = targets(profile_path, points)
    if "handoff" in sections and data.get("handoff") is not None and not points:
        raise Refused("handoff", "name this chat's list with --points: the handoff goes in the data folder above it")
    if "open-points" in sections and data.get("open-points") is not None:
        points_path(points)
    chosen = [(where[s], data[s]) for s in SECTIONS if s in sections and data.get(s) is not None]
    for n, (path, _) in enumerate(chosen):
        if os.path.islink(path) or (os.path.exists(path) and not os.path.isfile(path)):
            raise Refused(path, "a link or not a plain file: not written")
        if any(same_file(path, other) for other, _ in chosen[:n]):
            raise Refused(path, "two sections would write the same file")
    written = []
    try:
        for path, text in chosen:
            write(path, text)
            written.append(path)
    except OSError as err:
        raise Refused(path, f"{err}; already written: {', '.join(written) or 'nothing'}") from err
    return written


def main(argv):
    p = argparse.ArgumentParser(prog="settings_bundle.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--profile", required=True)
    e.add_argument("--out", required=True)
    e.add_argument("--points")
    i = sub.add_parser("import")
    i.add_argument("file")
    i.add_argument("--profile", required=True)
    i.add_argument("--apply", default="")
    i.add_argument("--points")
    h = sub.add_parser("handoff-path")
    h.add_argument("--points", required=True)
    h.add_argument("--project", required=True)
    a = p.parse_args(argv)
    try:
        if a.cmd == "handoff-path":
            print(handoff_path(a.points, a.project))
            return 0
        if a.cmd == "export":
            if not os.path.isfile(a.profile) or os.path.islink(a.profile):
                raise Refused(a.profile, "no profile there (a link is not read)")
            where = [p for p in targets(a.profile, a.points).values() if p]
            for path in where:
                if same_file(a.out, path):
                    raise Refused(a.out, f"is {path}: export to another file")
            if a.points and same_file(a.points, a.profile):
                raise Refused(a.points, "is the profile, not an open-points list")
            b = bundle(a.profile, a.points)
            write(a.out, json.dumps(b, ensure_ascii=False, indent=2) + "\n")
            held = ", ".join(s for s in SECTIONS if b[s] is not None)
            message = f"Exported to {a.out}. It holds, as written: {held}. Read it before sharing."
        elif not a.apply:
            message = changes(load(a.file), a.profile, a.points)
        else:
            sections = [s.strip() for s in a.apply.split(",") if s.strip()]
            if not sections:
                raise Refused("--apply", f"name the sections to take: {', '.join(SECTIONS)}")
            written = apply(load(a.file), a.profile, sections, a.points)
            message = f"Applied: {a.apply}. Written: {', '.join(written) or 'nothing'}."
    except (OSError, ValueError, RecursionError) as err:
        print(f"settings bundle: {err}", file=sys.stderr)
        return 1
    print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
