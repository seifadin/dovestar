"""Dovestar check selector: which of the profile's check commands a change needs.

  python3 check_selector.py [--plan F | --profile PATH] [--base REF | --files P ...] [--full] [--json]

The map is the plan file's profile snapshot (commandsByPath), or the profile at PATH, or the profile
on disk (.dovestar/profile.md in CLAUDE_PROJECT_DIR or the current folder). The changed files are
`git diff --name-only REF` (default HEAD) plus untracked files, or the files named after --files.
Prints one command per line, once, in the order of the first rule that matched; --json prints
{"commands": [...], "unmapped": [...]}; --full prints the profile's whole Checks set. A changed file
no rule covers is listed on stderr ("unmapped: ...") and in the JSON. Exit 0; exit 2 when there is no
map or the change can't be read.

A rule's command may hold the placeholder {files}: it becomes the changed files that rule matched, each
quoted for the shell (a name starting with - as ./name), in the order git lists them (so
`ruff check {files}` checks only what changed). A command that takes one file, as `bash -n {file}` does (bash
reads the first operand as the script and the rest as its arguments), holds {file}: it is printed once per file.
"""
import json
import os
import shlex
import subprocess
import sys

import plan_file
import profile_snapshot
from hook_support import GIT, glob_match

PLACEHOLDER = "{files}"
ONE_FILE = "{file}"


def fail(reason):
    sys.stderr.write(f"check_selector.py: {reason}\n")
    sys.exit(2)


def profile_for(args):
    if "--plan" in args:
        try:
            plan = plan_file.load(args[args.index("--plan") + 1])
        except (OSError, ValueError, IndexError) as error:
            fail(f"cannot read the plan file: {error}")
        if plan and plan.get("profile"):
            return plan["profile"]
    if "--profile" in args:
        try:
            with open(args[args.index("--profile") + 1], encoding="utf-8", errors="replace") as f:
                return profile_snapshot.parse(f.read(), "disk")
        except (OSError, IndexError) as error:
            fail(f"cannot read the profile: {error}")
    return profile_snapshot.load_disk(os.getcwd()) or {}


def changed_files(args):
    if "--files" in args:
        rest = args[args.index("--files") + 1:]
        names = []
        for word in rest:
            if word.startswith("--"):
                break
            names.append(word)
        return names
    base = args[args.index("--base") + 1] if "--base" in args and args.index("--base") + 1 < len(args) else "HEAD"
    try:
        tracked = subprocess.run([*GIT, "diff", "--name-only", "-z", base], capture_output=True, text=True, check=True)
        untracked = subprocess.run([*GIT, "ls-files", "-o", "-z", "--exclude-standard"], capture_output=True,
                                   text=True, check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        return fail(f"cannot read the change: {error}")
    return sorted(set((tracked.stdout + untracked.stdout).split("\0")) - {""})


def operand(name):
    """A file name as a command's operand: one that starts with - is written ./name, so it is not read as an option."""
    return "./" + name if name.startswith("-") else name


def select(rules, files):
    commands, matched = [], set()
    for rule in rules:
        hit = list(dict.fromkeys(f for f in files if any(glob_match(g, f) for g in rule.get("paths", []))))
        if hit:
            matched.update(hit)
            for command in rule.get("commands", []):
                every = " ".join(shlex.quote(operand(f)) for f in hit)
                if ONE_FILE in command:
                    filled = [command.replace(ONE_FILE, shlex.quote(operand(f))).replace(PLACEHOLDER, every)
                              for f in hit]
                else:
                    filled = [command.replace(PLACEHOLDER, every)]
                for c in filled:
                    if c not in commands:
                        commands.append(c)
    return commands, [f for f in files if f not in matched]


def main(argv):
    args = argv[1:]
    profile = profile_for(args)
    if "--full" in args:
        commands, unmapped = list(dict.fromkeys(profile.get("fullCommands", []))), []
        if not commands:
            fail("the profile lists no Checks")
    else:
        rules = profile.get("commandsByPath") or []
        if not rules:
            fail("the profile has no 'Checks by path' map")
        commands, unmapped = select(rules, changed_files(args))
    if "--json" in args:
        print(json.dumps({"commands": commands, "unmapped": unmapped}, ensure_ascii=False))
    else:
        for command in commands:
            print(command)
    if unmapped:
        sys.stderr.write("unmapped: " + " ".join(unmapped) + "\n")


if __name__ == "__main__":
    main(sys.argv)
