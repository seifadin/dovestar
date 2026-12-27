"""Git's own "pushes are off" in the hosts beside Claude Code (decision 0063). Claude Code gives its hooks a file whose
lines it runs before each command (checks/session_start.py); the others don't, but their hook before a command may
change it. So the same setting is put in front of a command there, and a push from inside a script, a make target or a
package's script stops as git's own error.

Only a command that can start such a program is changed, and only in a chat whose guards run. A host's own default is
its adapter's PUSHES_OFF; the project's Caps line "Pushes off in programs: on|off" decides otherwise. What the guards
read of a command, afterwards too, is what was written, without this setting (without). Not covered: what 0041 and 0043
name for Claude Code, and PowerShell, whose commands are left as they are."""
import os

import hosts
from hosts.port import SHELL
from shell_commands import Unreadable, command_word, simple_commands

NO_PUSH = "the-user-pushes://"   # git asks for a push address through this one, whose helper doesn't exist
ADDRESSES = ("http", "ssh://", "git")   # how an address begins, each as short as it can be: the user reads this
PARAMETERS = "GIT_CONFIG_PARAMETERS"
OURS = " ".join(f"'url.{NO_PUSH}.pushInsteadOf={a}'" for a in ADDRESSES)
SETTING = f'export {PARAMETERS}="{OURS}"; '
# Where the user has settings in it already.
BESIDE = f'export {PARAMETERS}="${{{PARAMETERS}:+${PARAMETERS} }}{OURS}"; '
# The git commands that run no hook of the project's; its own push is the release guard's.
QUIET_GIT = {"add", "blame", "branch", "config", "describe", "diff", "fetch", "grep", "init", "log", "ls-files", "mv",
             "reflog", "remote", "reset", "restore", "rev-parse", "rm", "shortlog", "show", "stash", "status", "tag"}
# Programs that start no other one that could push. The defaults' readOnlyCommands count too.
PLAIN = {"[", "cd", "chmod", "cp", "curl", "cut", "date", "df", "du", "export", "false", "id", "kill", "ln",
         "mkdir", "mv", "popd", "ps", "pushd", "pwd", "rg", "rm", "sleep", "sort", "tee", "test", "touch", "tr", "tree",
         "true", "type", "uname", "uniq", "unset", "wget", "which", "whoami"}


def starts_nothing(command, cwd, read_only):
    """Whether each command on the line is a plain one, not a file of the same name (./ls)."""
    try:
        found = simple_commands(command, cwd or None)
    except Unreadable:
        return False
    def plain(words):
        name, args, _ = command_word(words)
        quiet = name == "git" and next((a for a in args if not a.startswith("-")), "") in QUIET_GIT
        return not name or ((quiet or name in PLAIN | read_only) and not any(w.endswith(f"/{name}") for w in words))
    return all(map(plain, found))


def instead(ctx):
    """The command to run in place of this one, or None."""
    event, chosen = ctx.event, (ctx.profile.get("caps") or {}).get("pushesOff")
    default = hosts.current().PUSHES_OFF
    if default is None or event.kind != SHELL or os.environ.get("DOVESTAR_ALLOW_PUSH") == "1":
        return None
    command = ctx.command
    if not (default == "on" if chosen is None else chosen) or not command.strip() or NO_PUSH in command:
        return None
    if "apply_patch" in command or starts_nothing(command, ctx.cwd, set(ctx.defaults.get("readOnlyCommands", []))):
        return None   # Codex reads a patch out of the command by its first word
    return (BESIDE if os.environ.get(PARAMETERS) else SETTING) + command


def without(command):
    """A command as it was before this setting was put in front of it."""
    return command.removeprefix(SETTING).removeprefix(BESIDE) if isinstance(command, str) else command
