"""Dovestar project facts: what a project already declares about itself, read from its own files, so that no
Dovestar file is needed to start (decision 0023). The settings layers (profile_snapshot.layered) put these
between the built-in defaults and the project's committed overrides file.

  package.json      the "test", "lint", "check" and "typecheck" scripts, as `npm test` / `npm run <name>`
  pyproject.toml    pytest when it configures [tool.pytest…], ruff when it configures [tool.ruff…]
  Makefile          the targets test, lint and check, as `make <target>`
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

from hook_support import GIT

NPM_SCRIPTS = ("test", "lint", "check", "typecheck")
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


def npm_commands(root):
    text = read_text(os.path.join(root, "package.json"))
    try:
        scripts = (json.loads(text) or {}).get("scripts") if text else None
    except (ValueError, AttributeError, RecursionError):
        return []
    if not isinstance(scripts, dict):
        return []
    return [("npm test" if name == "test" else f"npm run {name}", "package.json")
            for name in NPM_SCRIPTS if isinstance(scripts.get(name), str) and scripts[name].strip()]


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


def detect(root, hooks=True):
    """The facts a project declares, as the profile's keys: fullCommands with where each came from, and (with hooks;
    three git calls, so the guards' own reads leave it out) whether the project's git hooks run."""
    if not root or not os.path.isdir(root):
        return {"fullCommands": [], "factSources": {}, "hooksInstalled": False if hooks else None}
    pairs = npm_commands(root) + python_commands(root) + make_commands(root)
    return {"fullCommands": list(dict.fromkeys(c for c, _ in pairs)), "factSources": dict(pairs),
            "hooksInstalled": (git_hooks_installed(root) is None) if hooks else None}


if __name__ == "__main__":
    print(json.dumps(detect(sys.argv[1] if len(sys.argv) > 1 else os.getcwd()), indent=1))
