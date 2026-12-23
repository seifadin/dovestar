"""Dovestar: what counts as a release, in one place for both hooks. The release guard stops agents
from releasing; the delivery gate holds a release, like any hand-over, while points are open.

A release is a command that publishes or deploys: a package manager's publish (npm, pnpm, yarn,
bun; workspaces and `yarn npm publish` included) or a script named for releasing, publishing or
deploying (`npm run release`); `gh release …`, `gh pr merge` and `gh api` writes to releases or
merges; and the tools in RELEASE_COMMANDS. Options are skipped wherever they sit (`npm -w pkg
publish`, `gh -R o/r release create`).
"""
import re

from shell_commands import last_value, positional

GIT_PUSHES = {"push", "send-pack", "http-push"}   # git's push, and the commands under it
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
PACKAGE_MANAGERS = {"npm", "pnpm", "yarn", "bun"}
# Package-manager options that take a value, wherever they sit.
PACKAGE_OPTION_VALUES = {"-w", "--workspace", "--filter", "-F", "--prefix", "-C", "--dir", "--cwd", "--registry",
                         "--tag", "--otp", "--access", "--userconfig"}
GH_OPTION_VALUES = {"-R", "--repo", "--hostname", "-H", "--header", "--cache", "-q", "--jq", "-t", "--template",
                    "-p", "--preview", "-X", "--method", "-L", "--limit"}
RELEASE_SCRIPT = re.compile(r"(?:^|[^a-z])(?:release|publish|deploy)(?:$|[^a-z])")
GH_RELEASE_ENDPOINT = re.compile(r"/releases\b|/merges?\b|/git/refs\b")
# program: the plain words after it that make a release (empty: the program itself releases).
RELEASE_COMMANDS = {
    "cargo": ("publish",), "twine": ("upload",), "poetry": ("publish",), "gem": ("push",),
    "docker": ("push",), "fastlane": (), "wrangler": ("deploy", "publish"), "firebase": ("deploy",),
    "vercel": (), "netlify": ("deploy",),
}


def package_release(program, args):
    words = positional(args, PACKAGE_OPTION_VALUES)
    if program == "yarn" and words[:1] == ["npm"]:   # yarn npm publish
        words = words[1:]
    if words[:1] in (["publish"], ["release"]):
        return f"{program} {words[0]}"
    if words[:1] in (["run"], ["run-script"]) and len(words) > 1 and RELEASE_SCRIPT.search(words[1]):
        return f"{program} {words[0]} {words[1]}"
    return None


def gh_release(args):
    words = positional(args, GH_OPTION_VALUES)
    if words[:1] == ["release"] or words[:2] == ["pr", "merge"]:
        return f"gh {' '.join(words[:2])}"
    if words[:1] == ["api"] and len(words) > 1 and GH_RELEASE_ENDPOINT.search(words[1]):
        method = last_value(args, ("-X",), ("--method",))
        fields = any(re.match(r"-[fF]|--field|--raw-field|--input", a) for a in args)
        if method in WRITE_METHODS or (method is None and fields):
            return f"gh api {method or 'POST'} {words[1]}"
    return None


def release_reason(program, args):
    """Why this command publishes or deploys, or None."""
    if program in PACKAGE_MANAGERS:
        return package_release(program, args)
    if program == "gh":
        return gh_release(args)
    if program in RELEASE_COMMANDS:
        wanted = RELEASE_COMMANDS[program]
        words = positional(args, set())
        if not wanted or (words[:1] and words[0] in wanted):
            return " ".join([program, *words[:1]])
    return None
