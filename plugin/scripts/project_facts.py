"""Dovestar project facts: what a project already declares about itself, read from its own files, so that no
Dovestar file is needed in a project (decisions 0023 and 0025). The settings layers (profile_snapshot.layered)
put these between the built-in defaults and an overrides file the owner may ask for. The checks are read by the
selection port's providers (selection/, decision 0028), with the readings they share in selection/readings.py.

  package.json      every package (the root and any folder holding one): its "test", "lint", "lint:*" and
                    "typecheck" scripts for a change, with "build" in the full set only; the full set uses
                    "check" alone where a package has it.
                    A changed file runs the scripts of the nearest package above it; a file in no package
                    runs the root's.
  pyproject.toml    pytest when it configures [tool.pytest…], ruff when it configures [tool.ruff…]
  Makefile          the targets test, lint and check, as `make <target>`
  markdownlint      a markdownlint config: markdownlint-cli2 on changed .md files
  shell scripts     `bash -n` on changed .sh files
  Nx, Turborepo     nx.json or turbo.json(c), with the tool declared in the root package.json: its own affected
                    lint, typecheck and test, dependent packages included, in place of the scripts it runs
  affected tests    pytest-testmon declared: `pytest --testmon` on a Python change; Bazel (MODULE.bazel or
                    WORKSPACE, with a test rule): `bazel test //...`, exact by its own cache
  interface         files of interface types (html, css, jsx, tsx, vue, svelte…), every file in a folder
                    holding markup or styles, and src/, public/ and index.html of a package that depends
                    on a UI framework
  shared paths      folders named components, lib, theme, shared, common, utils or ui, and src/hooks
  practices         0008 where decision records exist (docs/adr…), 0011 where the project has an interface
  git hooks         whether any hook runs (core.hooksPath, or a hook in .git/hooks that is not a sample)

Each fact names the file it came from, so the settings skill can show it and the user confirm it. Nothing here
runs a project file; it only reads them.

Usage: python3 project_facts.py [PROJECT_DIR]   (prints the facts as JSON)
"""
import json
import os
import re
import subprocess
import sys

import selection
from hook_support import GIT, single_repository
from selection.readings import dependencies_of

NEVER_READ = {"node_modules", ".git", "__pycache__"}   # skipped even when tracked
SKIPPED = NEVER_READ | {"dist", "build", "vendor", "coverage", ".venv", "venv"}   # also skipped by the walk outside git
WALK_LIMIT = 20_000   # files listed when the project is not a git repository
UI_TYPES = ("html", "htm", "css", "scss", "sass", "less", "jsx", "tsx", "vue", "svelte", "astro")
MARKUP = {"html", "htm", "css", "scss", "sass", "less"}   # a folder holding these holds interface code too
UI_FRAMEWORKS = {"react", "react-dom", "vue", "svelte", "preact", "solid-js", "@angular/core", "lit"}
SHARED_NAMES = {"components", "hooks", "lib", "theme", "shared", "common", "utils", "ui"}
ADR_FOLDER = re.compile(r"^(?:docs?/)?(?:adr|adrs|decisions)/[^/]+\.md$", re.IGNORECASE)


def git_hooks_installed(project):
    """Why the project's git hooks don't run (not a repository, a missing core.hooksPath, only samples), or None.
    A folder that is in no repository stands for the only clone one or two folders below it, as it does for the other
    checks (single_repository). The one source for session_start's hooks_wired and the settings layers."""
    def git(*args):
        return subprocess.run([*GIT, "-C", project, *args], capture_output=True, text=True, timeout=5, check=False)
    where = ""
    if git("rev-parse", "--git-dir").returncode != 0:
        inner = single_repository(project)
        if inner in (None, project):
            return "the project folder is not a git repository"
        project, where = inner, f"in {os.path.basename(inner)}, "
    configured = git("config", "core.hooksPath").stdout.strip()
    if configured:   # git reads a relative one from the repository's top folder
        top = git("rev-parse", "--show-toplevel").stdout.strip() or project
        folder = os.path.join(top, os.path.expanduser(configured))
        return None if os.path.isdir(folder) else f"{where}core.hooksPath points to {configured}, which does not exist"
    folder = git("rev-parse", "--git-path", "hooks").stdout.strip()
    folder = folder if os.path.isabs(folder) else os.path.join(project, folder)
    names = os.listdir(folder) if os.path.isdir(folder) else []
    if any(os.access(os.path.join(folder, n), os.X_OK) and not n.endswith(".sample") for n in names):
        return None
    return f"{where}no git hook is installed (core.hooksPath is unset and .git/hooks holds only samples)"


def project_files(root):
    """The project's files, relative: git's tracked and untracked-but-not-ignored files, else a walk that skips
    dependency and build folders."""
    try:
        out = subprocess.run([*GIT, "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                             capture_output=True, text=True, timeout=5, check=False)
        if out.returncode == 0:
            return sorted({f for f in out.stdout.split("\0") if f and not NEVER_READ & set(f.split("/")[:-1])})
    except (OSError, subprocess.SubprocessError):
        pass
    found = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIPPED)
        found += [os.path.relpath(os.path.join(folder, n), root).replace(os.sep, "/") for n in names]
        if len(found) > WALK_LIMIT:
            break
    return sorted(found)


def shared_paths(files):
    folders = set()
    for f in files:
        parts = f.split("/")[:-1]
        for i, part in enumerate(parts):
            if part in SHARED_NAMES and (part != "hooks" or parts[i - 1:i] == ["src"]):   # React's src/hooks, not git's
                folders.add("/".join(parts[:i + 1]))
                break
    return [f"{d}/**" for d in sorted(folders)]


def ui_paths(root, files, packages):
    types = sorted({f.rsplit(".", 1)[1].lower() for f in files if "." in f.rsplit("/", 1)[-1]} & set(UI_TYPES))
    globs = [f"**/*.{t}" for t in types]
    folders = sorted({f.rsplit("/", 1)[0] for f in files if "/" in f and f.rsplit(".", 1)[-1].lower() in MARKUP})
    globs += [f"{d}/**" for d in folders if not any(d.startswith(o + "/") for o in folders)]   # code beside them
    for folder in packages:
        if dependencies_of(root, folder) & UI_FRAMEWORKS:
            base = f"{folder}/" if folder else ""
            for name in ("src", "public"):
                if any(f.startswith(base + name + "/") for f in files):
                    globs.append(f"{base}{name}/**")
            if f"{base}index.html" in files:
                globs.append(f"{base}index.html")
    return list(dict.fromkeys(globs))


_detected = {}


def detect(root, hooks=True):
    """The facts a project declares, read once per process (a hook builds its settings for two readings of the
    same call); each caller gets its own copy. See detect_now."""
    key = (os.path.abspath(root) if root else root, hooks)
    if key not in _detected:
        _detected[key] = json.dumps(detect_now(root, hooks))
    return json.loads(_detected[key])


def detect_now(root, hooks=True):
    """The facts a project declares, as the profile's keys (fullCommands, commandsByPath, uiPaths, sharedPaths,
    practices), with where each came from (factSources), and (with hooks; three git calls, so the guards' own
    reads leave it out) whether the project's git hooks run."""
    if not root or not os.path.isdir(root):
        return {"fullCommands": [], "commandsByPath": [], "uiPaths": [], "sharedPaths": [], "practices": {},
                "factSources": {}, "hooksInstalled": False if hooks else None}
    files = project_files(root)
    packages = sorted({os.path.dirname(f) for f in files if os.path.basename(f) == "package.json"},
                      key=lambda p: (-p.count("/") - bool(p), p))
    rules, full, sources = selection.detect(selection.Project(root, files, packages))
    ui = ui_paths(root, files, packages)
    practices = {}
    if any(ADR_FOLDER.match(f) for f in files):
        practices["0008"] = True
    if ui:
        practices["0011"] = True
    return {"fullCommands": full, "commandsByPath": rules, "uiPaths": ui,
            "sharedPaths": shared_paths(files), "practices": practices, "factSources": sources,
            "hooksInstalled": (git_hooks_installed(root) is None) if hooks else None}


if __name__ == "__main__":
    print(json.dumps(detect(sys.argv[1] if len(sys.argv) > 1 else os.getcwd()), indent=1))
