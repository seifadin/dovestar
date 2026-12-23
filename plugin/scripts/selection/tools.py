"""Selection adapters: the project's other tools (decision 0028). Python (pytest, ruff), make, markdownlint, shell
scripts, as Dovestar read them before the selection port; and two that use a tool's own knowledge of what a change
affects: pytest-testmon (tests whose covered code changed) and Bazel (its own cache re-runs only the targets whose
inputs changed, so the whole build graph is the exact set)."""
import os
import re

from selection import readings as facts
from selection.port import Found

BAZEL_ROOTS = ("MODULE.bazel", "WORKSPACE", "WORKSPACE.bazel")
BAZEL_TEST = "bazel test //..."
# The package's name in any of the spellings PEP 503 treats as one (pytest-testmon, pytest_testmon, pytest.testmon).
TESTMON = re.compile(r"(?<![\w.-])pytest[-_.]+testmon(?![\w.-])", re.IGNORECASE)
COMMENT = re.compile(r"#.*$", re.MULTILINE)   # a comment in TOML or a requirements file names nothing it installs
TEST_RULE = re.compile(r"\b\w+_test\s*\(")   # a Bazel test rule (sh_test, py_test, go_test, …): there are tests to run
BUILD_FILES = ("BUILD", "BUILD.bazel")
REQUIREMENTS = re.compile(r"^requirements[\w.-]*\.txt$")
PYTEST = "python3 -m pytest"


def testmon(project):
    """Whether the project declares pytest-testmon (pyproject.toml, or a requirements file at its root)."""
    names = ["pyproject.toml"] + [f for f in project.files if "/" not in f and REQUIREMENTS.match(f)]
    return any(TESTMON.search(COMMENT.sub("", facts.read_text(os.path.join(project.root, n)) or "")) for n in names)


def python(project):
    commands = facts.python_commands(project.root)
    if not commands:
        return Found()
    path = [c for c, _ in commands]
    if not (PYTEST in path and testmon(project)):
        return Found(rules=[{"paths": ["**/*.py", "/pyproject.toml"], "commands": path}], full=commands)
    # testmon follows the code the tests ran, not pytest's own settings: a change to pyproject.toml runs every test.
    narrowed = [f"{PYTEST} --testmon" if c == PYTEST else c for c in path]
    # conftest.py runs as pytest collects, which testmon may not follow: it runs every test too.
    return Found(rules=[{"paths": ["/pyproject.toml", "**/conftest.py"], "commands": path},
                        {"paths": ["**/*.py"], "commands": narrowed, "source": "pyproject.toml"}], full=commands)


def make(project):
    commands = facts.make_commands(project.root)
    if not commands:
        return Found()
    loose = facts.cover(project.files, project.packages, "")   # make runs from the root: the files no package holds
    return Found(rules=[{"paths": loose, "commands": [c for c, _ in commands]}] if loose else [], full=commands)


# What can make a lint of one file depend on something else than the config files and the installed version: a config
# that is a program, or one that names rules, plugins or other configs.
ELSEWHERE = re.compile(r"\b(?:customRules|extends|markdownItPlugins|markdownItFactory|modulePaths|outputFormatters"
                       r"|require|import)\b")
LOCK_FILES = ["/package-lock.json", "/yarn.lock", "/pnpm-lock.yaml", "/bun.lock", "/package.json"]


def plain_config(text):
    return text is not None and not ELSEWHERE.search(text)


def markdownlint(project):
    files = project.files
    if not any(os.path.basename(f) in facts.MARKDOWNLINT_CONFIGS for f in files):
        return Found()
    command = "npx markdownlint-cli2 {files}"
    rule = {"paths": ["**/*.md"], "commands": [command], "source": "markdownlint config"}
    configs = [f for f in files if os.path.basename(f) in facts.MARKDOWNLINT_CONFIGS]
    if all(plain_config(facts.read_text(os.path.join(project.root, f))) for f in configs):
        rule["inputs"] = {command: [f"**/{c}" for c in facts.MARKDOWNLINT_CONFIGS] + LOCK_FILES}
    found = Found(rules=[rule])
    if any(os.path.basename(f).startswith(".markdownlint-cli2.") for f in files) and \
            "check" not in facts.scripts_of(project.root, ""):   # a root "check" script is the whole full set
        found.full.append(("npx markdownlint-cli2", "markdownlint config"))   # its config names the files to lint
    return found


def shell_scripts(project):
    if not any(f.endswith(".sh") for f in project.files):
        return Found()
    # bash checks one script per run: {file}; -n reads that script alone
    return Found(rules=[{"paths": ["**/*.sh"], "commands": ["bash -n {file}"], "source": "shell scripts",
                         "inputs": {"bash -n {file}": []}}])


def bazel(project):
    """Every file is in Bazel's graph, so every change runs `bazel test //...`, and Bazel's cache re-runs only the
    targets whose inputs changed. Only where a BUILD file declares a test rule: with none, `bazel test` exits 4 (no
    tests found). A root "check" script is the whole set, as for markdownlint."""
    marker = next((n for n in BAZEL_ROOTS if n in project.files), None)
    builds = [f for f in project.files if os.path.basename(f) in BUILD_FILES]
    if not marker or not any(TEST_RULE.search(COMMENT.sub("", facts.read_text(os.path.join(project.root, f)) or ""))
                             for f in builds):
        return Found()
    full = [] if "check" in facts.scripts_of(project.root, "") else [(BAZEL_TEST, marker)]
    return Found(rules=[{"paths": ["**"], "commands": [BAZEL_TEST], "source": marker}], full=full)
