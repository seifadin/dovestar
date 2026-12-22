"""The readings of a project's own files that the selection adapters share (decision 0028): its package scripts and
dependencies, its Python, make and markdownlint configuration, and which package folder holds a file. Nothing here
runs a project file; it only reads them. project_facts.py reads the interface and shared paths with them too."""
import json
import os
import re
import shlex

PATH_SCRIPTS = ("lint", "typecheck", "test")   # with every "lint:*" after "lint": what a change runs
FULL_ONLY = ("build",)   # slow, and may write files: the full set only
FILE_LIMIT = 1_000_000   # bytes: a project file larger than this is not read
MARKDOWNLINT_CONFIGS = (".markdownlint-cli2.jsonc", ".markdownlint-cli2.yaml", ".markdownlint-cli2.cjs",
                        ".markdownlint-cli2.mjs", ".markdownlint.json", ".markdownlint.jsonc", ".markdownlint.yaml",
                        ".markdownlint.yml")
MAKE_TARGETS = ("test", "lint", "check")
# A Makefile rule: "a b: deps" or "a::"; not an assignment (:= or ::=).
MAKE_RULE = re.compile(r"^([A-Za-z][\w.\- \t]*?)\s*(?:::(?!=)|:(?![:=]))", re.MULTILINE)
NPM_INIT_TEST = re.compile(r'^echo "Error: no test specified" && exit 1$')   # npm init's placeholder, always fails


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
