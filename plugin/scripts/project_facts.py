"""Dovestar project facts: what a project already declares about itself, read from its own files, so that no
Dovestar file is needed in a project (decisions 0023 and 0025). The settings layers (profile_snapshot.layered)
put these between the built-in defaults and an overrides file the owner may ask for.

  package.json      every package (the root and any folder holding one): its "test", "lint", "lint:*" and
                    "typecheck" scripts for a change, with "build" in the full set only; the full set uses
                    "check" alone where a package has it.
                    A changed file runs the scripts of the nearest package above it (Nx's and Turborepo's
                    package-level "affected"); a file in no package runs the root's.
  pyproject.toml    pytest when it configures [tool.pytest…], ruff when it configures [tool.ruff…]
  Makefile          the targets test, lint and check, as `make <target>`
  markdownlint      a markdownlint config: markdownlint-cli2 on changed .md files
  shell scripts     `bash -n` on changed .sh files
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
import shlex
import subprocess
import sys

from hook_support import GIT

PATH_SCRIPTS = ("lint", "typecheck", "test")   # with every "lint:*" after "lint": what a change runs
FULL_ONLY = ("build",)   # slow, and may write files: the full set only
NEVER_READ = {"node_modules", ".git", "__pycache__"}   # skipped even when tracked
SKIPPED = NEVER_READ | {"dist", "build", "vendor", "coverage", ".venv", "venv"}   # also skipped by the walk outside git
WALK_LIMIT = 20_000   # files listed when the project is not a git repository
UI_TYPES = ("html", "htm", "css", "scss", "sass", "less", "jsx", "tsx", "vue", "svelte", "astro")
MARKUP = {"html", "htm", "css", "scss", "sass", "less"}   # a folder holding these holds interface code too
UI_FRAMEWORKS = {"react", "react-dom", "vue", "svelte", "preact", "solid-js", "@angular/core", "lit"}
SHARED_NAMES = {"components", "hooks", "lib", "theme", "shared", "common", "utils", "ui"}
MARKDOWNLINT_CONFIGS = (".markdownlint-cli2.jsonc", ".markdownlint-cli2.yaml", ".markdownlint-cli2.cjs",
                        ".markdownlint-cli2.mjs", ".markdownlint.json", ".markdownlint.jsonc", ".markdownlint.yaml",
                        ".markdownlint.yml")
ADR_FOLDER = re.compile(r"^(?:docs?/)?(?:adr|adrs|decisions)/[^/]+\.md$", re.IGNORECASE)
MAKE_TARGETS = ("test", "lint", "check")
FILE_LIMIT = 1_000_000   # bytes: a project file larger than this is not read
# A Makefile rule: "a b: deps" or "a::"; not an assignment (:= or ::=).
MAKE_RULE = re.compile(r"^([A-Za-z][\w.\- \t]*?)\s*(?:::(?!=)|:(?![:=]))", re.MULTILINE)


def read_text(path):
    """A small project file's text, or None (missing, a link, too large, unreadable)."""
    try:
        if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > FILE_LIMIT:
            return None
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def scripts_of(root, folder):
    """A package's scripts (name → command text), or {} when its package.json can't be read."""
    text = read_text(os.path.join(root, folder, "package.json"))
    try:
        data = json.loads(text) if text else {}
    except (ValueError, RecursionError):
        return {}
    scripts = data.get("scripts") if isinstance(data, dict) else None
    return {k: v for k, v in scripts.items() if isinstance(v, str) and v.strip()} if isinstance(scripts, dict) else {}


def dependencies_of(root, folder):
    text = read_text(os.path.join(root, folder, "package.json"))
    try:
        data = json.loads(text) if text else {}
    except (ValueError, RecursionError):
        return set()
    found = set()
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        if isinstance(data, dict) and isinstance(data.get(key), dict):
            found.update(data[key])
    return found


def npm_run(folder, name):
    prefix = f"npm --prefix {shlex.quote(folder)} " if folder else "npm "
    return prefix + ("test" if name == "test" else f"run {name}")


NPM_INIT_TEST = re.compile(r'^echo "Error: no test specified" && exit 1$')   # npm init's placeholder, always fails


def path_commands(scripts, folder):
    scripts = {k: v for k, v in scripts.items() if not (k == "test" and NPM_INIT_TEST.match(v.strip()))}
    lints = [n for n in ("lint", *sorted(n for n in scripts if n.startswith("lint:"))) if n in scripts]
    return [npm_run(folder, n) for n in lints + [n for n in PATH_SCRIPTS if n != "lint" and n in scripts]]


def full_commands(scripts, folder):
    scripts = {k: v for k, v in scripts.items() if not (k == "test" and NPM_INIT_TEST.match(v.strip()))}
    if "check" in scripts:
        return [npm_run(folder, "check")]
    return path_commands(scripts, folder) + [npm_run(folder, n) for n in FULL_ONLY if n in scripts]


def python_commands(root):
    text = read_text(os.path.join(root, "pyproject.toml")) or ""
    found = []
    if re.search(r"^\[tool\.pytest", text, re.MULTILINE):
        found.append(("python3 -m pytest", "pyproject.toml"))
    if re.search(r"^\[tool\.ruff", text, re.MULTILINE):
        found.append(("ruff check .", "pyproject.toml"))
    return found


def make_commands(root):
    text = read_text(os.path.join(root, "Makefile")) or ""
    targets = {name for rule in MAKE_RULE.findall(text) for name in rule.split()}
    return [(f"make {t}", "Makefile") for t in MAKE_TARGETS if t in targets]


def git_hooks_installed(project):
    """Why the project's git hooks don't run (not a repository, a missing core.hooksPath, only samples), or None.
    The one source for session_start's hooks_wired and the settings layers."""
    def git(*args):
        return subprocess.run([*GIT, "-C", project, *args], capture_output=True, text=True, timeout=5, check=False)
    if git("rev-parse", "--git-dir").returncode != 0:
        return "the project folder is not a git repository"
    configured = git("config", "core.hooksPath").stdout.strip()
    if configured:
        folder = configured if os.path.isabs(configured) else os.path.join(project, configured)
        return None if os.path.isdir(folder) else f"core.hooksPath points to {configured}, which does not exist"
    folder = git("rev-parse", "--git-path", "hooks").stdout.strip()
    folder = folder if os.path.isabs(folder) else os.path.join(project, folder)
    names = os.listdir(folder) if os.path.isdir(folder) else []
    if any(os.access(os.path.join(folder, n), os.X_OK) and not n.endswith(".sample") for n in names):
        return None
    return "no git hook is installed (core.hooksPath is unset and .git/hooks holds only samples)"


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


def owner_of(path, packages):
    """The nearest package folder above a file; "" (the root) when no package holds it."""
    best = ""
    for folder in packages:
        if folder and path.startswith(folder + "/") and len(folder) > len(best):
            best = folder
    return best


def cover(files, packages, owner):
    """Globs for exactly the files whose nearest package is owner: a folder holding no other package is one
    "folder/**"; a folder that holds one is split further; files at a split level are named one by one (a root
    file as "/name", so it doesn't match the same name in a folder)."""
    inner = [p for p in packages if p != owner and (owner == "" or p.startswith(owner + "/"))]

    def walk(base):
        globs, children = [], {}
        for f in files:
            if base and not f.startswith(base + "/"):
                continue
            rest = f[len(base) + 1:] if base else f
            if "/" not in rest:
                if owner_of(f, packages) == owner:
                    globs.append(f if base else "/" + f)   # a leading "/" anchors a root file at the root
            else:
                children.setdefault(rest.split("/", 1)[0], True)
        for child in sorted(children):
            path = f"{base}/{child}" if base else child
            if path in inner:
                continue
            if any(p.startswith(path + "/") for p in inner):
                globs += walk(path)
            else:
                globs.append(f"{path}/**")
        return globs
    return walk(owner)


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


def tool_rules(root, files, packages, full, sources):
    """The rules and full-set commands of the project's other tools: python, make, markdownlint, shell scripts."""
    rules = []
    python, make = python_commands(root), make_commands(root)
    for command, source in python + make:
        full.append(command)
        sources[command] = source
    if python:
        rules.append({"paths": ["**/*.py", "/pyproject.toml"], "commands": [c for c, _ in python]})
    if make:   # make runs from the root: it takes the files no package holds
        loose = cover(files, packages, "")
        if loose:
            rules.append({"paths": loose, "commands": [c for c, _ in make]})
    if any(os.path.basename(f) in MARKDOWNLINT_CONFIGS for f in files):
        rules.append({"paths": ["**/*.md"], "commands": ["npx markdownlint-cli2 {files}"]})
        sources["npx markdownlint-cli2 {files}"] = "markdownlint config"
        if any(os.path.basename(f).startswith(".markdownlint-cli2.") for f in files) and \
                "check" not in scripts_of(root, ""):   # a root "check" script is the whole full set
            full.append("npx markdownlint-cli2")   # its config names the files to lint
            sources["npx markdownlint-cli2"] = "markdownlint config"
    if any(f.endswith(".sh") for f in files):
        rules.append({"paths": ["**/*.sh"], "commands": ["bash -n {file}"]})   # bash checks one script per run
        sources["bash -n {file}"] = "shell scripts"
    return rules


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
    sources, full, rules = {}, [], []
    for folder in packages:
        scripts = scripts_of(root, folder)
        source = os.path.join(folder, "package.json") if folder else "package.json"
        for command in full_commands(scripts, folder):
            full.append(command)
            sources[command] = source
        commands = path_commands(scripts, folder)
        if commands:
            rules.append({"paths": cover(files, packages, folder), "commands": commands})
    rules += tool_rules(root, files, packages, full, sources)
    ui = ui_paths(root, files, packages)
    practices = {}
    if any(ADR_FOLDER.match(f) for f in files):
        practices["0008"] = True
    if ui:
        practices["0011"] = True
    return {"fullCommands": list(dict.fromkeys(full)), "commandsByPath": rules, "uiPaths": ui,
            "sharedPaths": shared_paths(files), "practices": practices, "factSources": sources,
            "hooksInstalled": (git_hooks_installed(root) is None) if hooks else None}


if __name__ == "__main__":
    print(json.dumps(detect(sys.argv[1] if len(sys.argv) > 1 else os.getcwd()), indent=1))
