"""Dovestar: what counts as a release, in one place for both hooks. The release guard stops agents
from releasing; the delivery gate holds a release, like any hand-over, while points are open.

A release is a command that publishes or deploys: a package manager's publish (npm, pnpm, yarn,
bun; workspaces and `yarn npm publish` included) or a script, a make target or a workflow named for
releasing, publishing or deploying (`npm run release`, `make deploy`, `gh workflow run
release.yml`); an image pushed by docker or podman; `gh release …`, `gh pr merge` and `gh api`
writes to releases or merges; and the tools in RELEASE_COMMANDS. Options are skipped wherever they sit (`npm -w pkg
publish`, `gh -R o/r release create`).
"""
import re

from shell_commands import last_value, positional

GIT_PUSHES = {"push", "send-pack", "http-push"}   # git's push, and the commands under it
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
PACKAGE_MANAGERS = {"npm", "pnpm", "yarn", "bun"}
RUNNERS = {"dlx", "exec", "x"}   # a package manager's word that runs another program (npm exec, pnpm dlx, bun x)
RUN_WORDS = {"run", "run-script", "rum", "urn"}
SHORT_PUBLISH = re.compile(r"^pub(?:l(?:i(?:s(?:h)?)?)?)?$")   # npm takes a shortened command
# A package manager started through its own script (node …/npm-cli.js publish).
SCRIPTS_OF = {"npm-cli.js": "npm", "npx-cli.js": "npx", "pnpm.cjs": "pnpm", "pnpm.mjs": "pnpm", "yarn.js": "yarn",
              "yarn.cjs": "yarn"}
# Package-manager options that take a value, wherever they sit.
PACKAGE_OPTION_VALUES = {"-w", "--workspace", "--filter", "-F", "--prefix", "-C", "--dir", "--cwd", "--registry",
                         "--tag", "--otp", "--access", "--userconfig"}
GH_OPTION_VALUES = {"-R", "--repo", "--hostname", "-H", "--header", "--cache", "-q", "--jq", "-t", "--template",
                    "-p", "--preview", "-X", "--method", "-L", "--limit"}
# A script's name that holds the word on its own, in any case and joining style: deploy:prod, DeployProd, DEPLOYprod.
RELEASE_SCRIPT = re.compile(r"(?i:(?<![a-z])(?:release|publish|deploy)(?![a-z]))"
                            r"|(?<![A-Za-z])(?:release|publish|deploy)(?=[A-Z])|(?:Release|Publish|Deploy)(?![a-z])|(?:RELEASE|PUBLISH|DEPLOY)")
GH_RELEASE_ENDPOINT = re.compile(r"/releases\b|/merges?\b|/git/refs\b")
# program: the plain words after it that make a release (empty: the program itself releases).
LOOKS_ONLY = r"(?![-_:](?:check|test|preview|plan|diff|dry|notes|status|logs?)\b)"   # deploy-check deploys nothing
WORKFLOW = re.compile(rf"(?i)(?<![a-z])(?:release|publish|deploy)(?![a-z]){LOOKS_ONLY}")
RELEASE_COMMANDS = {
    "cargo": ("publish",), "twine": ("upload",), "poetry": ("publish",), "gem": ("push",),
    "docker": ("push",), "podman": ("push",), "fastlane": (), "wrangler": ("deploy", "publish"),
    "firebase": ("deploy",), "vercel": (), "netlify": ("deploy",),
    "semantic-release": (), "release-it": (), "vsce": ("publish",), "ovsx": ("publish",), "changeset": ("publish",),
    "lerna": ("publish",), "uv": ("publish",), "hatch": ("publish",), "flit": ("publish",), "pdm": ("publish",),
}


def package_release(program, args):
    words = positional(args, PACKAGE_OPTION_VALUES)
    if program == "yarn" and words[:1] == ["npm"]:   # yarn npm publish
        words = words[1:]
    if words[:1] == ["release"] or (words and SHORT_PUBLISH.match(words[0])):
        return f"{program} {words[0]}"
    if words[:1] and words[0] in RUNNERS and len(words) > 1:
        return release_reason(package_name(words[1]), words[2:])
    if words[:1] and words[0] in RUN_WORDS and len(words) > 1 and RELEASE_SCRIPT.search(words[1]):
        return f"{program} {words[0]} {words[1]}"
    if program != "npm" and words and words[0] != "deploy" and RELEASE_SCRIPT.search(words[0]):
        return f"{program} {words[0]}"   # yarn, pnpm and bun run a script by its name alone
    return None


def package_name(word):
    """The program a package runs as npx starts it: no scope, no version (@vscode/vsce@3 is vsce)."""
    return re.sub(r"(?<=.)@[^/]*$", "", word).split("/")[-1]


def gh_release(args):
    words = positional(args, GH_OPTION_VALUES)
    if words[:2] == ["workflow", "run"] and any(WORKFLOW.search(w) for w in words[2:3]):
        return f"gh workflow run {words[2]}"
    if words[:1] == ["release"] or words[:2] == ["pr", "merge"]:
        return f"gh {' '.join(words[:2])}"
    if words[:1] == ["api"] and len(words) > 1 and GH_RELEASE_ENDPOINT.search(words[1]):
        method = last_value(args, ("-X",), ("--method",))
        fields = any(re.match(r"-[fF]|--field|--raw-field|--input", a) for a in args)
        if method in WRITE_METHODS or (method is None and fields):
            return f"gh api {method or 'POST'} {words[1]}"
    return None


def container_release(program, args):
    """docker and podman: an image pushed by its own command, an image, manifest or compose one, or with a build."""
    words = positional(args, {"-f", "--file", "-t", "--tag", "-p", "--project-name", "--context", "-H", "--host"})
    if words[:1] == ["push"] or (words[:1] and words[0] in ("image", "manifest", "compose") and words[1:2] == ["push"]):
        return " ".join([program, *words[:2]])
    return f"{program} --push" if words[:1] and words[0] in ("build", "buildx") and "--push" in args else None


# A make target named for it.
TARGET = re.compile(rf"^(?:publish|deploy)(?![a-z]){LOOKS_ONLY}|[-:_](?:publish|deploy)$")


def target_release(program, args):
    """make and its like: a target named for publishing or deploying; a dry run or a list runs none."""
    if {"-n", "--dry-run", "--just-print", "--list", "-l", "--help", "-T", "-P"} & set(args):
        return None
    named = next((a for a in positional(args, {"-C", "-f", "-j", "--file", "--directory", "--justfile", "-d", "-t"})
                  if TARGET.search(a) and "=" not in a), None)
    return f"{program} {named}" if named else None


OWN_WAYS = {**{name: container_release for name in ("docker", "podman")},
            **{name: target_release for name in ("make", "gmake", "just", "task", "rake")},
            "gh": lambda _, args: gh_release(args)}


def release_reason(program, args):
    """Why this command publishes or deploys, or None."""
    program = package_name(program).lower()
    if program in OWN_WAYS:
        return OWN_WAYS[program](program, args)
    if program == "node" or program.startswith("python"):   # a tool started through its own script or module
        started = next((a for a in args if not a.startswith("-")), "")
        rest = args[args.index(started) + 1:] if started else []
        known = SCRIPTS_OF.get(re.split(r"[\\/]", started)[-1].lower())
        if known == "npx":
            return release_reason(rest[0], rest[1:]) if rest else None
        return release_reason(known or started, rest) if known or "-m" in args else None
    if program in PACKAGE_MANAGERS:
        return package_release(program, args)
    if program in RELEASE_COMMANDS:
        wanted = RELEASE_COMMANDS[program]
        words = [w for w in positional(args, set()) if not w.startswith("+")]   # cargo +nightly publish
        if not wanted or (words[:1] and words[0] in wanted):
            return " ".join([program, *words[:1]])
    return None
