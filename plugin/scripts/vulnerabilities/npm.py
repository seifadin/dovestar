"""The adapter for npm's own list of advisories, the one `npm audit` reads (decision 0050). It is sent names and
versions of npm packages, nothing else. It is asked about packages with a scope (@name/…), and about the others only
where OSV.dev can't be reached: a private package on npm's registry always has a scope, and npm holds its name already,
while OSV.dev would learn it.

`npm audit` itself would send every name in the lock file, private ones included, so the list is asked directly, in the
form npm's own code asks it. The answer is a range for each advisory, compared here as npm compares it.
"""
import json
import os
import re
import subprocess

from vulnerabilities.port import (
    WRONG_FORM,
    Finding,
    Unreachable,
    fetch,
    ids_in,
    level_named,
    nothing_says,
    outside_program,
)

NAME = "npm"
LIST = "https://registry.npmjs.org/-/npm/v1/security/advisories/bulk"
VERSION = re.compile(r"[v=\s]*(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?")
SECONDS = 20   # for npm to tell its settings
FULL = 3   # the numbers of a whole version
BOUND = re.compile(r"(>=|<=|>|<|=)?\s*([^\s<>=|]+)")


def tell(npm, folder, keys):
    """{key: value} of some of npm's settings in a folder, as npm itself puts them together from its files and
    variables; None when it doesn't tell one of them, as with an address that holds a password. It runs nothing of the
    project, and with its search for a newer npm turned off it asks no server."""
    quiet = {"npm_config_update_notifier": "false", "npm_config_logs_max": "0"}
    program, around = npm
    given = {k: v for k, v in around.items() if k.lower().replace("-", "_") not in quiet}
    try:
        done = subprocess.run([program, "config", "get", *keys], cwd=folder, env={**given, **quiet},
                              timeout=SECONDS, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    lines = [line.partition("=") for line in done.stdout.splitlines()]
    if done.returncode != 0 or [name for name, _, _ in lines] != keys:
        return None
    return {name: value for name, _, value in lines}


def settings(folder, project, scopes):
    """{"registry", "scope", and "@name:registry" for each of some scopes} as npm has them in a folder, a value None
    where npm doesn't tell it; or None when npm can't be asked."""
    while not os.path.isdir(folder):   # one that the change removed
        folder = os.path.dirname(folder)
    npm = outside_program("npm", project)
    main = tell(npm, folder, ["registry", "scope"]) if npm[0] else None
    if main is None:
        return None
    keys = [f"{scope}:registry" for scope in sorted(scopes)]
    together = tell(npm, folder, ["registry", *keys]) if keys else {}
    if together is not None:
        return {**main, **together}
    each = {key: tell(npm, folder, ["registry", key]) for key in keys}   # find the one it doesn't tell
    return {**main, **{key: told and told[key] for key, told in each.items()}}


# Yarn and Bun are not asked: a project can bring a Yarn and plugins of its own, which would then run. They are taken to
# use the public registry only where no file and no variable they read says a word of another.
OTHER_REGISTRY = re.compile(r"registr|scopes|plugins", re.IGNORECASE)
ANYTHING = re.compile("")
THEIR_FILES = {"yarn": (".yarnrc",), "berry": (".yarnrc.yml",), "bun": ("bunfig.toml", ".bunfig.toml")}
THEIR_VARIABLES = {"yarn": re.compile(r"yarn_\w*(?:registry|rc)\w*", re.IGNORECASE),
                   "berry": re.compile(r"yarn_\w*(?:registr|scopes|plugins|rc_file)\w*", re.IGNORECASE),
                   "bun": re.compile(r"bun_config_\w*", re.IGNORECASE)}
NEVER = re.compile("(?!)")
RUNS_CODE = re.compile(r"pnpm-?file|config-?dependencies", re.IGNORECASE)   # a setting of pnpm's that names such code
PUBLIC = {"registry": "https://registry.npmjs.org/", "scope": ""}


def silent(program, folder):
    """Whether nothing that Yarn or Bun reads names a registry of its own. For Bun any settings file counts."""
    return nothing_says(folder, THEIR_FILES[program], ANYTHING if program == "bun" else OTHER_REGISTRY,
                        THEIR_VARIABLES[program])


def pnpm_settings(folder, project):
    """pnpm's registries as pnpm tells them, in the form of settings(), or None. Its list is read whole, since `pnpm
    config get` leaves out those of pnpm-workspace.yaml. Told not to fetch another pnpm for the project, and not to run
    the project's .pnpmfile: that is code which can set a registry itself, so where one is there nothing is known. Nor
    is it after any warning: with a variable that isn't set, pnpm leaves out the whole .npmrc and says so only there."""
    program, around = outside_program("pnpm", project)
    if not program or not nothing_says(folder, (".pnpmfile.cjs", ".pnpmfile.mjs", ".pnpmfile.js"), ANYTHING, NEVER):
        return None
    quiet = {f"{start}_config_{name}": value for start in ("npm", "pnpm") for name, value in
             (("manage_package_manager_versions", "false"), ("ignore_pnpmfile", "true"), ("update_notifier", "false"))}
    given = {k: v for k, v in around.items() if k.lower() not in quiet}
    try:
        done = subprocess.run([program, "config", "list", "--json"], cwd=folder, capture_output=True, text=True,
                              env={**given, **quiet, "COREPACK_ENABLE_NETWORK": "0"}, timeout=SECONDS,
                              encoding="utf-8", errors="replace", check=False)
        told = json.loads(done.stdout)
        if done.stderr.strip() or any(RUNS_CODE.search(key) and "ignore" not in key.lower() for key in told):
            return None
        listed = {**{k.removesuffix(":registry"): v for k, v in told.items() if k.endswith(":registry")},
                  **(told.get("registries") or {})}
        default = listed.pop("default", None) or told["registry"]
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, AttributeError, KeyError):
        return None
    main = {"registry": default, "scope": ""}
    return {**main, **{f"{scope}:registry": value for scope, value in listed.items()}}


def registries_of(program, folder, project, scopes):
    """[what says where a lock file's packages come from, in the form of settings()], for the program that wrote it."""
    while not os.path.isdir(folder):   # one that the change removed
        folder = os.path.dirname(folder)
    if program == "pnpm":
        return [pnpm_settings(folder, project)]
    own = [] if program == "npm" else [PUBLIC if silent(program, folder) else None]
    return own if program == "berry" else [settings(folder, project, scopes), *own]   # Yarn 2 reads no .npmrc


def order(version):
    """A version as something to compare (Semantic Versioning 2.0.0, 11), or None."""
    found = VERSION.fullmatch(version.strip())
    if not found:
        return None
    words = [(0, int(w), "") if w.isdigit() else (1, 0, w) for w in found[4].split(".")] if found[4] else []
    return tuple(int(n or 0) for n in found.groups()[:3]), not words, words


def bound(sign, text):
    """[(sign, limit)] for one bound, or None. A version with parts left out stands for all it could be: "<=1.2" takes
    in every 1.2.x."""
    limit, parts = order(text), re.sub(r"^[v=\s]*", "", text).split(".")
    if limit is None or len(parts) >= FULL or not text.replace(".", "").strip("v=").isdigit():
        return None if limit is None else [(sign, limit)]
    numbers = [int(p) for p in parts]
    low = tuple(numbers + [0] * (FULL - len(numbers))), False, []   # before every version it could be, a beta included
    after = tuple([*numbers[:-1], numbers[-1] + 1] + [0] * (FULL - len(numbers))), False, []
    return {"<": [("<", low)], ">=": [(">=", low)], "<=": [("<", after)], ">": [(">=", after)],
            "=": [(">=", low), ("<", after)]}[sign]


def within(version, span):
    """Whether a version is in an advisory's range (">=1.0.0 <1.2.3 || <0.9"). What can't be read counts as inside:
    a finding too many is looked at, one too few is not."""
    given = order(version)
    if given is None:
        return True
    for part in span.split("||"):
        text = part.strip()
        if text in ("", "*"):
            return True
        bounds = BOUND.findall(text)
        limits = [bound(sign or "=", of.rstrip(",")) for sign, of in bounds]
        if BOUND.sub("", text).strip(" ,") or None in limits:
            return True
        limits = [one for limit in limits for one in limit]
        if all({"<": given < of, "<=": given <= of, ">": given > of, ">=": given >= of, "=": given == of}[sign]
               for sign, of in limits):
            return True
    return False


def ask(packages):
    versions = {}
    for package in sorted(packages):
        versions.setdefault(package.name, []).append(package)
    if not versions:
        return []
    answer = fetch(LIST, {name: [p.version for p in about] for name, about in versions.items()})
    if not (isinstance(answer, dict) and all(isinstance(told, list) for told in answer.values())):
        raise Unreachable(WRONG_FORM)   # such as {"error": "…"}
    try:
        return [Finding(package, ids_in([str(one.get("url") or "").rpartition("/")[2] or f"npm-{one.get('id')}"]),
                        level_named(one.get("severity")), NAME)
                for name, advisories in answer.items() for one in advisories for package in versions.get(name, [])
                if within(package.version, one.get("vulnerable_versions") or "*")]
    except (TypeError, AttributeError, ValueError) as error:
        raise Unreachable(WRONG_FORM) from error
