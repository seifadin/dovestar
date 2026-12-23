"""Selection adapters: Nx and Turborepo (decision 0028). Both know which packages depend on a changed one, so a change
also checks its dependents before delivery, where the nearest-package rule alone checks the changed package.

  nx          nx.json at the root, and nx declared in the root package.json:
              NX_HEAD= npx nx affected -t <tasks> --base=HEAD --output-style=static
  turborepo   turbo.json (or turbo.jsonc) at the root, and turbo declared in the root package.json:
              npx turbo run <tasks> --filter='...[HEAD]'

What each covers: the packages holding a file changed since HEAD (staged, unstaged or untracked, not ignored by git),
and every package that depends on them, directly or not. HEAD is the comparison, so the branch and its name don't
matter. A package whose files changed only in earlier commits is not run again. In a repository with no commit, or
outside git, there is no HEAD to compare with: the command then runs the tasks in every package.
The tasks are lint, typecheck and test, each only where the project declares it to the tool. Turborepo stops on a
name it doesn't know; Nx skips it. --output-style=static makes Nx print each task's whole output. NX_HEAD is emptied:
where it is set, as some CI jobs do, Nx compares commits only and misses the files not committed yet.

A script the tool runs is no longer run for the package on its own ("replaces" in the rule, read by selection.detect).
Any other script keeps its rule: lint:*, a task the tool isn't told of, a package outside the workspace, a root script.
The tool runs a root script only where Turborepo has a "//#<task>" entry (or the root is the only package), or where
the root is an Nx project. The whole set at delivery stays whole; Nx tasks that no package script holds are added.

What they can't do:
  - A link the tool doesn't know is not followed. A root file reaches the packages only where the tool's own settings
    say so (Nx's inputs, Turborepo's globalDependencies). A package that has no such task is not checked.
  - Turborepo 1 misses a file with a non-ASCII name, and the old folder of a file moved between packages (both seen
    on 1.13.4; 2.11.17 finds them). The whole set at delivery covers these.
  - Nx targets made by a plugin are read for the plugins in NX_PLUGINS only, by their config files. A package.json
    outside the workspace, an Nx preset ("extends" in nx.json) or a workspace list in YAML beyond a plain one is not
    read. Where this reading is unsure of a package, the package keeps its own scripts beside the tool.
"""
import fnmatch
import os
import re
import subprocess

from hook_support import GIT, glob_regex

from selection import readings as facts
from selection.port import Found

TASKS = facts.PATH_SCRIPTS
# Nx's own plugins that make one of the tasks from a tool's config file, as their code does it (24.1.1, and 20 for the
# test target of @nx/vite): the config file, the option that renames the target, and its name without one.
VITE = r"(vite|vitest)\.config\.[cm]?[jt]s"
NX_PLUGINS = {
    "@nx/eslint/plugin": [(r"\.eslintrc(\..+)?|eslint\.config\.[cm]?[jt]s", "targetName", "lint")],
    "@nx/jest/plugin": [(r"jest\.config\.[cm]?[jt]s", "targetName", "test")],
    "@nx/vitest": [(VITE, "testTargetName", "test")],
    "@nx/vite/plugin": [(VITE, "testTargetName", "test"), (VITE, "typecheckTargetName", "typecheck")],
    "@nx/js/typescript": [(r"tsconfig\.json", "typecheck", "typecheck")],
}
YAML_LIST = re.compile(r"^packages:[ \t]*(?:#.*)?\n((?:[ \t]*(?:#.*|-[ \t].*)?\n)*)", re.MULTILINE)
YAML_ITEM = re.compile(r"""^[ \t]*-[ \t]+(?:"([^"]*)"|'([^']*)'|([^#\n]*))""", re.MULTILINE)
YAML_FLOW = re.compile(r"^packages:[ \t]*(\[[^\]]*\])", re.MULTILINE)
FLOW_ITEM = re.compile(r"""[^\s,\[\]"']+""")
BRACES = re.compile(r"\\\{([^{}]*)\\\}")   # {a,b} as glob_regex leaves it
UNREAD_GLOB = re.compile(r"[\[\]()]")   # classes and extglobs, which glob_regex doesn't read


def table(value):
    """A JSON value as a dict: {} for anything else, so a file of an unexpected shape declares nothing."""
    return value if isinstance(value, dict) else {}


def strings(value):
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def in_order(tasks):
    return [t for t in TASKS if t in tasks]


def has_head(root):
    """Whether there is a commit to compare the working tree with."""
    try:
        return subprocess.run([*GIT, "-C", root, "rev-parse", "--verify", "--quiet", "HEAD"], capture_output=True,
                              timeout=5, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return True   # git gave no answer: the narrow command says why if it can't run


def pnpm_globs(root):
    """The packages list of pnpm-workspace.yaml, as a block or on one line."""
    text = (facts.read_text(os.path.join(root, "pnpm-workspace.yaml")) or "") + "\n"
    block, flow = YAML_LIST.search(text), YAML_FLOW.search(text)
    if block:
        return ["".join(item).strip() for item in YAML_ITEM.findall(block[1])]
    return FLOW_ITEM.findall(flow[1]) if flow else []


def package_globs(manifest):
    """The workspaces of a root package.json: a list, or Yarn's {"packages": [...]}."""
    declared = manifest.get("workspaces")
    return strings(table(declared).get("packages") if isinstance(declared, dict) else declared)


def member_test(globs):
    """A test of whether a package folder is in the workspace these globs name. A glob that leaves packages out and
    can't be read here makes every answer no: a package then keeps its own scripts, which is never too few checks."""
    include, exclude = [], []
    for glob in globs:
        name = glob.lstrip("!")
        if UNREAD_GLOB.search(name):
            if glob.startswith("!"):
                return lambda folder: False
            continue
        name = re.sub(r"^(?:\./)?/*", "", name).rstrip("/")
        name = "/package.json" if name in ("", ".") else f"/{name}/package.json"
        pattern = BRACES.sub(lambda m: "(?:" + m[1].replace(",", "|") + ")", glob_regex(name))
        (exclude if glob.startswith("!") else include).append(re.compile(pattern))

    def member(folder):
        path = f"{folder}/package.json" if folder else "package.json"
        return any(p.fullmatch(path) for p in include) and not any(p.fullmatch(path) for p in exclude)
    return member


def rule(command, source, replaced):
    return {"paths": ["**"], "commands": [command], "source": source, "replaces": replaced}


def nx_ignored(root):
    """A test of whether .nxignore hides a path from Nx, read broadly: a folder wrongly taken as hidden only keeps its
    own scripts."""
    lines = (facts.read_text(os.path.join(root, ".nxignore")) or "").splitlines()
    globs = [g for g in (line.strip().strip("/") for line in lines) if g and g[0] not in "#!"]

    def ignored(path):
        parts = path.split("/")
        above = ["/".join(parts[:i + 1]) for i in range(len(parts))]
        return any(fnmatch.fnmatchcase(p, g) or fnmatch.fnmatchcase(p, "*/" + g) for g in globs for p in above)
    return ignored


def nx_targets(root, folder):
    """(the scripts Nx runs as they are, every other target) that one Nx project declares."""
    manifest = facts.manifest_of(root, folder)
    own = table(manifest.get("nx"))
    scripts = facts.real_scripts(facts.scripts_of(root, folder))
    if isinstance(own.get("includedScripts"), list):   # an empty list includes none
        scripts = {k: v for k, v in scripts.items() if k in own["includedScripts"]}
    declared = table(facts.read_json(os.path.join(root, folder, "project.json")).get("targets"))
    others = set()
    for name, declaration in [*table(own.get("targets")).items(), *declared.items()]:
        target = table(declaration)
        runs_script = target.get("executor") == "nx:run-script" and \
            table(target.get("options")).get("script", name) == name
        # A target with its own way to run takes the place of the script of its name; without one it only adds to it.
        if name not in scripts or target.get("command") or (target.get("executor") and not runs_script):
            others.add(name)
    return set(scripts) - others, others


def nx_plugin_targets(root, files):
    """The tasks Nx's own plugins make, for the plugins nx.json names whose config files the project holds."""
    names, found = {f.rsplit("/", 1)[-1] for f in files}, set()
    plugins = facts.read_json(os.path.join(root, "nx.json")).get("plugins")
    for listed in plugins if isinstance(plugins, list) else []:
        entry = {"plugin": listed} if isinstance(listed, str) else table(listed)
        name, options = entry.get("plugin"), table(entry.get("options"))
        for config, option, default in NX_PLUGINS.get(name, []) if isinstance(name, str) else []:
            value = options.get(option, default)
            value = value.get("targetName", default) if isinstance(value, dict) else default if value is True else value
            if isinstance(value, str) and any(re.fullmatch(config, n) for n in names):
                found.add(value)
    return found


def nx(project):
    """The tasks of every package a change affects, by Nx's project graph."""
    root = project.root
    if facts.read_text(os.path.join(root, "nx.json")) is None or "nx" not in facts.dependencies_of(root, ""):
        return Found()
    manifest = facts.manifest_of(root, "")
    globs = package_globs(manifest) + pnpm_globs(root)
    if facts.read_text(os.path.join(root, "lerna.json")) is not None:
        globs += strings(facts.read_json(os.path.join(root, "lerna.json")).get("packages")) or ["packages/*"]
    # An "nx" entry in the root package.json, even an empty one, makes the root a project.
    member, ignored = member_test(globs + (["."] if isinstance(manifest.get("nx"), dict) else [])), nx_ignored(root)
    beside = {os.path.dirname(f) for f in project.files if os.path.basename(f) == "project.json" and not ignored(f)}
    folders = beside | {f for f in project.packages if member(f) and not ignored(os.path.join(f, "package.json"))}
    replaced, scripts, others = [], set(), nx_plugin_targets(root, project.files)
    for folder in sorted(folders):
        own, more = nx_targets(root, folder)
        replaced += [facts.npm_run(folder, t) for t in in_order(own)]
        scripts, others = scripts | own, others | more
    tasks, added = in_order(scripts | others), in_order(others)
    if not tasks:
        return Found()

    def every(names):
        return f"npx nx run-many -t {' '.join(names)} --output-style=static"
    command = f"NX_HEAD= npx nx affected -t {' '.join(tasks)} --base=HEAD --output-style=static" if has_head(root) \
        else every(tasks)
    # A root "check" script is the whole set, as for Bazel.
    full = [(every(added), "nx.json")] if added and "check" not in facts.scripts_of(root, "") else []
    return Found(rules=[rule(command, "nx.json", replaced)], full=full)


def turbo_tasks(config):
    """A Turborepo configuration's tasks ("pipeline" before Turborepo 2)."""
    return table(config.get("tasks", config.get("pipeline")))


def turborepo(project):
    """The tasks of every package a change affects, by Turborepo's package graph."""
    root = project.root
    marker = next((n for n in facts.TURBO_CONFIGS if facts.read_text(os.path.join(root, n)) is not None), None)
    if not marker or "turbo" not in facts.dependencies_of(root, ""):
        return Found()
    manifest, shared = facts.manifest_of(root, ""), turbo_tasks(facts.read_json(os.path.join(root, marker)))
    manager = manifest.get("packageManager")
    pnpm = pnpm_globs(root) if not isinstance(manager, str) or manager.startswith("pnpm@") else []
    globs = pnpm or package_globs(manifest)
    member, replaced, tasks = member_test(globs), [], set()
    for folder in project.packages:
        name = facts.manifest_of(root, folder).get("name")
        if not folder:   # the root's own scripts need "//#<task>", unless the root is the only package
            declared = {t for t in TASKS if f"//#{t}" in shared or (t in shared and not globs)}
        elif member(folder) and isinstance(name, str) and name:   # Turborepo leaves out a package with no name
            own = {}
            for config in facts.TURBO_CONFIGS:
                own.update(turbo_tasks(facts.read_json(os.path.join(root, folder, config))))
            dropped = {t for t, v in own.items() if v == {"extends": False}}   # the package opts out of the task
            declared = {t for t in TASKS if t in shared or f"{name}#{t}" in shared or t in own} - dropped
        else:
            continue
        run = in_order(declared & set(facts.real_scripts(facts.scripts_of(root, folder))))
        replaced += [facts.npm_run(folder, t) for t in run]
        tasks.update(run)
    if not tasks:
        return Found()
    command = f"npx turbo run {' '.join(in_order(tasks))}" + (" --filter='...[HEAD]'" if has_head(root) else "")
    return Found(rules=[rule(command, marker, replaced)])
