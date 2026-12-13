"""Dovestar release guard: the logic behind scripts/release-guard.sh (PreToolUse, Bash).

Reads the hook's JSON on stdin and exits 2 (reason on stderr) to block:
  - anyone: git push (unless DOVESTAR_ALLOW_PUSH=1); skipping a project's own hooks
    (--no-verify, commit -n, core.hooksPath, HUSKY=0);
  - agents (a subagent: agent_id present): history-changing git commands and release commands.
The main session may commit, for example to rehearse a commit message in a throwaway copy.

The command line is read by shell_commands.py, so words inside messages, quotes, file names and
here-documents that are only data never trigger a block, and commands inside it (`bash -c`,
`$(…)`, a script file that exists, …) are judged too; that module lists what it reads. A command
that can't be read, input it can't read, or a failure of the guard itself blocks the command.
"""
import json
import os
import re
import sys

from hook_support import record_error
from releases import release_reason
from shell_commands import Unreadable, command_word, simple_commands

ALLOW_PUSH = os.environ.get("DOVESTAR_ALLOW_PUSH") == "1"
GIT_GLOBAL_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix",
                         "--config-env", "--attr-source", "--list-cmds"}
AGENT_GIT = {"commit", "tag", "merge", "rebase", "cherry-pick", "am", "revert", "commit-tree", "update-ref", "pull",
             "stash"}
# Value-taking short options of git commit (the value is the rest of the cluster or the next word).
COMMIT_VALUE_SHORT = set("mFCct")
# Short options of git commit whose value can only be attached (-Skey, -uno): the rest of the cluster.
COMMIT_ATTACHED_SHORT = set("Su")
COMMIT_VALUE_LONG = {"--message", "--file", "--reuse-message", "--reedit-message", "--template", "--author",
                     "--date", "--fixup", "--squash", "--cleanup", "--trailer", "--pathspec-from-file"}
HOOKS_PATH = "core.hookspath"


def block(reason):
    sys.stderr.write("Dovestar: " + reason + "\n")
    sys.exit(2)


def config_setting(setting, aliases):
    """One `-c key=value` given to git: a hooks-path override blocks; an alias is recorded, and a
    shell alias (`!…`), which can run anything, blocks."""
    key, _, value = setting.partition("=")
    if key.lower() == HOOKS_PATH:
        block("overriding the project's hooks (core.hooksPath) is blocked.")
    if key.lower().startswith("alias."):
        if value.strip().startswith("!"):
            block("a shell alias given to git on the command line is blocked: it can run anything.")
        aliases[key[len("alias."):]] = value.split()


def git_options(args, aliases):
    """The index of git's subcommand, past its global options."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        option = args[i]
        if option in GIT_GLOBAL_WITH_VALUE:
            value = args[i + 1] if i + 1 < len(args) else ""
            if option in ("-c", "--config-env"):
                config_setting(value, aliases)
            i += 2
            continue
        if option.startswith("-c") and not option.startswith("--"):
            config_setting(option[2:], aliases)
        elif option.startswith("--config-env="):
            config_setting(option.partition("=")[2], aliases)
        i += 1
    return i


def environment_settings(env, aliases):
    """Settings given to git through its environment (GIT_CONFIG_COUNT with GIT_CONFIG_KEY_n and
    GIT_CONFIG_VALUE_n, or GIT_CONFIG_PARAMETERS), judged as -c settings are."""
    for name, key in env.items():
        if name.startswith("GIT_CONFIG_KEY_"):
            config_setting(f"{key}={env.get('GIT_CONFIG_VALUE_' + name[len('GIT_CONFIG_KEY_'):], '')}", aliases)
    for setting in re.findall(r"'([^']*)'", env.get("GIT_CONFIG_PARAMETERS", "")):
        config_setting(setting, aliases)


def commit_skips_hooks(rest):
    """Whether git commit's options hold -n (in any cluster, past option values)."""
    j = 0
    while j < len(rest):
        word = rest[j]
        if word == "--":
            break
        if word in COMMIT_VALUE_LONG:
            j += 2
            continue
        if word.startswith("-") and not word.startswith("--") and len(word) > 1:
            for k, letter in enumerate(word[1:]):
                if letter == "n":
                    return True
                if letter in COMMIT_ATTACHED_SHORT:
                    break
                if letter in COMMIT_VALUE_SHORT:
                    if k == len(word) - 2:
                        j += 1  # the value is the next word
                    break
        j += 1
    return False


# Words that only choose where or how `git config` reads; anything else may write, so it is blocked.
CONFIG_READ_WORDS = {"--get", "--get-all", "--show-origin", "--show-scope", "--local", "--global",
                     "--system", "--worktree", "-z", "--null", "--includes", "--no-includes", "--bool", "--int",
                     "--path", "--type=bool", "--type=int", "--type=path"}


def config_read(rest):
    """True only for a plain read of core.hooksPath: the key alone, with reading words around it. `get`
    reads only as the first word (the subcommand); after the key it would be the value written."""
    rest = rest[1:] if rest[:1] == ["get"] else rest
    others = [w for w in rest if w.lower() != HOOKS_PATH]
    return len(others) == len(rest) - 1 and all(w in CONFIG_READ_WORDS for w in others)


def check_git(args, env, agent):
    aliases = {}
    environment_settings(env, aliases)
    i = git_options(args, aliases)
    sub = args[i] if i < len(args) else ""
    rest = args[i + 1:]
    if aliases.get(sub):   # an alias given on the command line: judge what it stands for
        sub, rest = aliases[sub][0], aliases[sub][1:] + rest
    if env.get("HUSKY") == "0" or any(w.startswith("--no-v") and "--no-verify".startswith(w) for w in rest):
        block("skipping the project's own hooks is blocked (--no-verify, HUSKY=0).")
    if sub == "config" and any(w.lstrip("-") in ("remove-section", "rename-section") for w in rest) \
            and any(w.lower() == "core" for w in rest):
        block("removing or renaming the core section is blocked: it holds core.hooksPath.")
    if sub == "config" and any(w.lower() == HOOKS_PATH for w in rest) and not config_read(rest):
        block("changing core.hooksPath is blocked: the project's own hooks stay on.")
    if sub == "push" and not ALLOW_PUSH:
        block("git push is blocked: the user pushes. Deliver the work as the project profile says.")
    if sub == "commit" and commit_skips_hooks(rest):
        block("skipping the project's own hooks is blocked (commit -n).")
    if agent and (sub in AGENT_GIT or (sub == "reset" and "--hard" in rest) or sub == "push"):
        block("agents never commit, tag, merge, rewrite history or push; report back to the Sentinel instead.")


def check(words, agent, state):
    """Judge one simple command. state carries the shell's variables and its exported ones over to
    the commands after it (`HUSKY=0; export HUSKY`, `export HUSKY=0`)."""
    program, args, assignments = command_word(words)
    exported, variables = state.setdefault("exported", {}), state.setdefault("variables", {})
    env = {**exported, **assignments}
    if not program:   # assignments alone set shell variables
        variables.update(assignments)
    elif program in ("export", "declare", "typeset"):
        for word in args:
            if word.startswith("-"):
                continue
            name, equals, value = word.partition("=")
            exported[name] = value if equals else variables.get(name, exported.get(name, ""))
    elif program == "git":
        check_git(args, env, agent)
    elif agent and release_reason(program, args):
        block(f"agents never publish, deploy or release ({release_reason(program, args)}); "
              "report back to the Sentinel instead.")


def main():
    try:
        data = json.loads(sys.stdin.read())
    except ValueError:
        block("the hook could not read its input, so the command was blocked to be safe.")
    if not isinstance(data, dict):
        block("the hook could not read its input, so the command was blocked to be safe.")
    if data.get("tool_name") not in (None, "Bash"):
        return
    tool_input = data.get("tool_input") or {}
    command = tool_input.get("command", "") if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        block("the hook could not read the command, so it was blocked to be safe.")
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else None
    agent = bool(data.get("agent_id"))
    try:
        commands = simple_commands(command, cwd)
    except Unreadable as reason:
        block(f"{reason}, so the command was blocked to be safe.")
    state = {}
    for words in commands:
        check(words, agent, state)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as error:  # the safety net: a failure must never let a command through
        log = record_error("release guard")
        where = f" Details: {log}." if log else ""
        block(f"the hook failed ({error.__class__.__name__}), so the command was blocked to be safe.{where}")
