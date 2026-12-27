"""Dovestar release guard: the body of the `release_guard` check (stage shell, before any tool that
runs a command).

judge(event) takes the hook's event (hosts/port.py) and returns the reason to block, or None. It blocks:
  - anyone: git push (unless DOVESTAR_ALLOW_PUSH=1), and the pushes of hub, jj, hg, sl and gh repo create; skipping a
    project's own hooks (--no-verify, commit -n, core.hooksPath, a settings file given with include.path, HUSKY=0,
    LEFTHOOK=0) or removing one of them (.git/hooks); a git alias that stands for any of these, or for a shell line;
  - anyone: a write to a GitHub repository by gh or a web request, past its issues and reviews (site_writes/);
  - agents (a subagent: agent_id present): history-changing git commands and release commands.
The main session may commit, for example to rehearse a commit message in a throwaway copy.

The command line is read by shell_commands.py, so words inside messages, quotes, file names and
here-documents that are only data never trigger a block, and commands inside it (`bash -c`,
`$(…)`, a script file that exists, …) are judged too; that module lists what it reads. So are the commands that a
program's own code starts, inline or in a script file (program_code.py says which). Not read: what a make target or a
package's script holds (make ship, npm run ship); its push still meets
git's own setting. Nor is a command handed to another place (tmux, ssh, at, parallel's list, expect), a word that a
pipe or the environment brings, or one that `set --` keeps. A PowerShell
command is judged by what its text holds (powershell.py says how). A command that can't be read, or input
it can't read, blocks the command; so does a line written in a way whose commands can't be told for certain, when its
text gives git a push (push_barrier.py); so does a failure of the check itself (the check is registered
fail-closed, and has no override: the human releases himself).
"""
import contextlib
import os
import re

import git_reading
import powershell
import program_code
import push_barrier
import site_writes
from hosts.port import POWERSHELL, SHELL
from releases import GIT_PUSHES, release_reason
from shell_commands import (
    COMMAND_LIMIT,
    FILE_LIMIT,
    KEYWORDS,
    SHELLS,
    SUB,
    ScriptUnreadable,
    Unreadable,
    changed_directory,
    command_word,
    commands_only,
    has_other_ways,
    in_this_way,
    inner_texts,
    locate,
    other_ways,
    positional,
    scan,
    shell_options,
    simple_commands,
    split,
    ways_of,
)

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
# Git's commands that push through another one: the word after them that does.
PUSHES_THROUGH = {"subtree": {"push"}, "lfs": {"push"}, "annex": {"push", "sync"}, "svn": {"dcommit"}, "p4": {"submit"}}
# A word the shell builds while it runs: a variable, a command's output, a pattern of file names or a brace list.
BUILT = re.compile(rf"[$`*?]|\[.*\]|\{{.*,.*\}}|{SUB}")
BRACES = re.compile(r"^\{[^{}$`]*,[^{}$`]*\}$")
VARIABLE_ALONE = re.compile(r"^\$(?:\{(\w+)\}|(\w+))$")
VARIABLE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
IN_QUOTES = re.compile(r'"\$\{?(\w+)\}?"')   # "$NAME": one word, whatever it holds
RUNS_AS_TEXT = ("command", "here")
LINE, SCRIPT = "line", "script"   # where a command stands
GROWN_LIMIT = 64 * FILE_LIMIT   # characters that large variables are written out to on one line, all together
JOINED_LIMIT = 2000   # characters of a value put together with +=: a command or a setting, not a text
GROWS = "a variable on the line grows past what can be read, so the command was blocked to be safe."
TEXTS_LIMIT = 20 * COMMAND_LIMIT   # characters read once more to tell where commands stand
# What a program nobody can read may be doing, by the words beside it: what the main session may not do either, and what
# agents may not.
RISKY = re.compile(r"^(?:push|send-pack|http-push|--no-v.*)$")
RISKY_FOR_AGENTS = re.compile(r"^(?:push|send-pack|http-push|commit|tag|publish|release|deploy|merge|--no-v.*)$")
FORWARDS = re.compile(r"^\$(?:[@*]|\{[@*](?::\d+)?\}|\d)$")   # "$@": a function or a shell runs what it is given
HOOKS_OFF = {"HUSKY": {"0"}, "LEFTHOOK": {"0", "false"}, "HUSKY_SKIP_HOOKS": {"1", "true"}}
TAKES_AWAY = {"rm", "unlink", "truncate", "shred"}
PROJECT_HOOK = re.compile(r"(?:^|/)\.git/hooks(?:/(?![^/]*\.sample$)|$)")
FUNCTION = re.compile(r"(?:^|[\s;&|])(?:function\s+)?([\w-]+)\s*\(\)\s*\{((?:[^{}]|\{[^{}]*\})*)\}")
BY_PATH = "/"   # stands for any script run by its path
COMBINATIONS = 2000   # commands a line's loops are read as
DEEPEST = 20   # commands handed on by commands (npm exec -- flock f sudo …)
CHOICES_READ = 50   # values of a loop's variable tried one by one


class Blocked(Exception):
    """The reason a command is blocked."""


def block(reason):
    raise Blocked(reason)


def allow_push():
    return os.environ.get("DOVESTAR_ALLOW_PUSH") == "1"


def config_setting(setting, aliases):
    """One `-c key=value` given to git: a hooks-path override blocks; an alias is recorded, and a
    shell alias (`!…`), which can run anything, blocks."""
    key, _, value = setting.partition("=")
    if key.lower() == HOOKS_PATH:
        block("overriding the project's hooks (core.hooksPath) is blocked.")
    if key.lower().startswith(("include.", "includeif.")):
        block("a settings file given to git on the command line is blocked: it can turn the project's hooks off.")
    if key.lower().startswith("alias."):
        if value.strip().startswith("!"):
            block("a shell alias (alias.x=!…) given to git is blocked: it can run anything, under a name nobody reads.")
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
    for key, equals, value in re.findall(r"'([^']*)'(?:(=)'([^']*)')?", env.get("GIT_CONFIG_PARAMETERS", "")):
        config_setting(key + equals + value, aliases)   # 'key=value', or 'key'='value'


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


def check_new_alias(rest, agent):
    """git config alias.x …: what it stands for is judged now, since it runs later under a name nobody reads."""
    for i, name in enumerate(rest[:-1]):
        value = rest[i + 1]
        if name.lower().startswith("alias.") and not value.startswith("-"):
            config_setting(f"{name}={value}", {})
            check_git(value.split(), {}, agent)


def first_word(rest):
    """The first plain word of a git command's words, past the options that take one (subtree --prefix a push)."""
    return next(iter(positional(rest, {"--prefix", "-P", "-m", "--message", "-b", "--branch", "--onto"})), "")


# Programs that run the rest of their words, after this first one (npm exec -- git push), and their options that take a
# word; then those that run a text (su -c "git push").
RUNS_REST = {"npm": {"exec", "x"}, "pnpm": {"exec", "dlx"}, "yarn": {"exec", "dlx"}, "bun": {"x"}, "bundle": {"exec"},
             "uv": {"run"}, "poetry": {"run"}, "pipenv": {"run"}, "pdm": {"run"}, "hatch": {"run"}, "rye": {"run"},
             "mise": {"exec", "x"}, "asdf": {"exec"}}
REST_VALUES = {"--with", "--python", "-p", "--project", "--directory", "--package", "--extra", "--group", "-w",
               "--workspace", "--filter", "-C", "--prefix"}
RUNS_TEXT = {"su", "script", "flock", "npm"}   # with -c, alone or last in a cluster (script -qc), or --command, --call
TEXT_OPTION = re.compile(r"^(?:-[a-zA-Z]*c|--command|--call)$")


def handed_on(words, args, state, given):
    """The commands that a program on the line is given to run, as words: a package manager's exec, flock, su -c, trap,
    a text kept in a variable (eval "$C"), and what a function or a shell runs as "$@". given: the command's words as
    written, before the line's variables were filled in."""
    program, texts = command_word(words)[0], []
    if program in RUNS_TEXT and (program != "npm" or args[:1] == ["exec"]):
        texts += [args[i + 1] for i, a in enumerate(args[:-1]) if TEXT_OPTION.match(a)]
    if program == "trap" and args and not args[0].startswith("-"):
        texts.append(args[0])
    if program == "concurrently":
        texts += [a for a in args if " " in a]
    if given[-len(args):] != args and args:   # a variable of the line stood here
        texts += [" ".join(args)] if program == "eval" else []
        texts += [shell_options(args)[1] or ""] if program in SHELLS and shell_options(args)[0] in RUNS_AS_TEXT else []
    found = [w for text in texts for w in simple_commands(text)]
    if program in RUNS_REST and args[:1] and args[0] in RUNS_REST[program]:
        found.append(after_options(args[1:]))
    if program == "flock":
        found.append(after_options(args)[1:])
    if program == "direnv" and args[:1] == ["exec"]:
        found.append(args[2:])
    for before in state.get("forwards", {}).get(program if "/" not in locate(words)[3] else BY_PATH, ()):
        found.append([*before, *after_options(args)])
    if program in SHELLS:
        found += passed_to_shell(args)
    return [way for t in found if t for way in ways_of(t)]


def before_forward(words):
    """What stands before the "$@" (or $1) of a command that runs what it is given: [] for "$@" alone, git and its
    options for git "$@"; None for any other command."""
    at = next((i for i, w in enumerate(words) if FORWARDS.match(w)), None)
    program = command_word(list(words))[0]
    if at is None or program not in ("git", words[at]):
        return None
    return list(words[:at]) if program == "git" else []


def forwards_in(text):
    with contextlib.suppress(Unreadable):
        every = [reading for words, _, _ in split(scan(in_this_way(text))[0]) for reading in ways_of(words)]
        return [b for b in map(before_forward, every) if b is not None]
    return []


def forwards_of(command, place):
    """{a function's name: what stands before the "$@" it runs}: g() { git -C /x "$@"; } gives git -C /x. Under BY_PATH
    and set, what a script file or the line itself runs as "$@" (./run.sh git push; set -- git push)."""
    def of(where):
        return [b for words, at in place.items() if at == where for b in [before_forward(words)] if b is not None]
    found = {BY_PATH: of(SCRIPT), "set": of(LINE)}
    for name, body in FUNCTION.findall(command):
        found[name] = [*found.get(name, []), *forwards_in(body)]
    return found


def passed_to_shell(args):
    """What a shell's own text runs of the words after it: bash -c '"$@"' _ git push, sh -c '"$0" "$@"' git push."""
    text = shell_options(args)[1] if shell_options(args)[0] == "command" else None
    if not text or text not in args:
        return []
    given = args[args.index(text) + 1:]
    return [[*before, *words] for before in forwards_in(text) for words in (given, given[1:]) if words]


def after_options(args):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] == "--":
            return args[i + 1:]
        i += 2 if args[i] in REST_VALUES else 1
    return args[i:]


def check_git(args, env, agent, direct=None):
    aliases = {}
    environment_settings(env, aliases)
    i = git_options(args, aliases)
    sub = args[i] if i < len(args) else ""
    if BUILT.search(sub) and direct == LINE and not FORWARDS.match(sub):   # git "$@": judged with what it is given
        block("git's command is built while it runs, so it can't be read; write it out.")
    rest = args[i + 1:]
    if " " in sub:   # a value of several words that the line also writes in quotes
        sub, rest = sub.split()[0], [*sub.split()[1:], *rest]
    for _ in range(len(aliases)):   # an alias given on the command line, or an alias of one: what it stands for
        if aliases.get(sub):
            sub, rest = aliases[sub][0], aliases[sub][1:] + rest
    if any(env.get(name) in off for name, off in HOOKS_OFF.items()) or \
            any(w.startswith("--no-v") and "--no-verify".startswith(w) for w in rest):
        block("skipping the project's own hooks is blocked (--no-verify, HUSKY=0, LEFTHOOK=0).")
    if sub == "config" and any(w.lstrip("-") in ("remove-section", "rename-section") for w in rest) \
            and any(w.lower() == "core" for w in rest):
        block("removing or renaming the core section is blocked: it holds core.hooksPath.")
    if sub == "config" and any(w.lower() == HOOKS_PATH for w in rest) and not config_read(rest):
        block("changing core.hooksPath is blocked: the project's own hooks stay on.")
    if sub == "config":
        check_new_alias(rest, agent)
    pushes = sub in GIT_PUSHES or bool(PUSHES_THROUGH.get(sub, set()) & {first_word(rest)})
    if rest in (["-h"], ["--help"]):   # it only prints how the command is used
        return
    if pushes and not allow_push():
        block("git push is blocked: the user pushes. Deliver the work as the project profile says.")
    if sub == "commit" and commit_skips_hooks(rest):
        block("skipping the project's own hooks is blocked (commit -n).")
    history = sub in AGENT_GIT and not git_reading.changes_nothing([sub, *rest], ())   # git tag -l only lists
    if agent and (history or (sub == "reset" and "--hard" in rest) or pushes):
        block("agents never commit, tag, merge, rewrite history or push; report back to the Sentinel instead.")


def filled(words, variables, quoted=()):
    """The words with the variables the line itself set to plain text read as that text. A variable that is a whole word
    is split at its spaces, as the shell does (C="git status"; $C), unless the line writes it in quotes (git commit -m
    "$MSG"): the reader has taken the quotes off, so the names seen in quotes are given (quoted)."""
    found = []
    for word in words:
        if BRACES.match(word):   # {git,push} is two words
            found += word[1:-1].split(",")
            continue
        alone = VARIABLE_ALONE.match(word)
        name = (alone.group(1) or alone.group(2)) if alone else None
        if name in variables and name not in quoted:
            found += variables[name].split()
        else:
            found.append(VARIABLE.sub(lambda m: variables.get(m.group(1) or m.group(2), m.group(0)), word))
        if len(found[-1] if found else "") > FILE_LIMIT:   # longer than any text read: put together, not written
            block(GROWS)
    return found


def unread(words, args, direct, agent):
    """Stops a command whose program is built while it runs, when a word beside it says what it may be: a push or a way
    past the hooks (for an agent, a commit or a release too). A path ending in a plain name ("$BIN/jest") is read by
    that name. With no such word it passes, since `$PYTHON -m pytest` is everyday work, and so does git's command built
    in a script file: what a push would be then still meets git's own setting (checks/session_start.py)."""
    _, after, _, program = locate(words)
    name = re.split(r"[\\/]", program)[-1]
    if SUB in words[:len(words) - len(after)]:   # $(echo git) push: the program is what the substitution prints
        name = SUB
    risky = RISKY_FOR_AGENTS if agent else RISKY
    beside = [program, *args] if name == SUB else args
    if direct and BUILT.search(name) and any(risky.match(a) for a in beside):
        block("the program this command runs is built while it runs, so it can't be read; write its name out.")


def loop_over(words, state):
    """Keeps what a loop's variable goes through (for NAME in …), and whether every value is written out; False when the
    command starts no loop. A value with a space is several words, unless the line writes the variable in quotes."""
    at = next((i for i, w in enumerate(words) if w not in KEYWORDS), 0)
    if words[at:at + 1] != ["for"] or words[at + 2:at + 3] != ["in"]:
        return False
    name, given = words[at + 1], words[at + 3:]
    plain = [w for w in given if not BUILT.search(w)][:CHOICES_READ]
    values = [[w] if name in state.get("quoted", ()) else w.split() for w in plain]
    state.setdefault("choices", {})[name] = (values, len(plain) == len(given))
    return True


def with_choices(words, state):
    """[(a command with one value of a loop's variable in its place, the state to judge it in)], and the command as
    written where the loop has values nobody can read; None when it uses no such variable."""
    for name, (values, whole) in state.get("choices", {}).items():
        marks = ("$" + name, "${" + name + "}")
        if any(w in marks for w in words):
            rest = {**state, "choices": {k: v for k, v in state["choices"].items() if k != name}}
            each = [[x for w in words for x in (value if w in marks else [w])] for value in values]
            state["tried"][0] += len(each)
            if state["tried"][0] > COMBINATIONS:
                block("the loops on the line go through too many values to read, so it was blocked to be safe.")
            return [(one, rest) for one in (each if whole and each else [*each, words])]
    return None


def keep_settings(program, args, assignments, state):
    """The variables a command sets, for the ones after it."""
    exported, variables, plain = (state.setdefault(k, {}) for k in ("exported", "variables", "plain"))

    def joined(name, value):
        """The value of name+=value: joined to what the name holds, while that is known and short; otherwise built."""
        whole = plain.get(name, exported.get(name, "$")) + value[len(f"${{{name}}}"):]
        return value if len(whole) > JOINED_LIMIT or BUILT.search(whole) else whole

    if not program:   # assignments alone set shell variables
        assignments = {n: joined(n, v) if v.startswith(f"${{{n}}}") else v for n, v in assignments.items()}
        variables.update(assignments)
        for name, value in assignments.items():
            plain.pop(name, None)
            if not BUILT.search(value):
                plain[name] = value
    elif program in ("export", "declare", "typeset"):
        for word in args:
            name, equals, value = word.partition("=")
            if name.endswith("+"):
                name = name[:-1]
                value = joined(name, f"${{{name}}}{value}")
            if not word.startswith("-"):
                exported[name] = value if equals else variables.get(name, exported.get(name, ""))
                plain.pop(name, None) if equals else None
                if equals and not BUILT.search(value):
                    plain[name] = value


def takes_hook_away(program, args):
    """Whether a command removes one of the project's own hooks or makes it no program any more. Installing one (cp, mv
    of a sample, chmod +x) is not."""
    named = [i for i, a in enumerate(args) if PROJECT_HOOK.search(a) and not a.startswith("/tmp/")]
    if program == "chmod":
        mode = next((a for a in args if re.match(r"^(?:[ugoa]*[-+=]|\d{3,4}$)", a)), "")
        return bool(named) and bool(re.match(r"^[ugoa]*-[rwst]*x", mode) or re.match(r"^\d?[0246]{3}$", mode))
    if program == "mv":
        return any(i < len(args) - 1 for i in named)
    return program in TAKES_AWAY and bool(named)


def other_push(program, args):
    """Whether another program pushes: hub is git by another name, and jj, hg, sl and gh have pushes of their own."""
    return (program == "hub" and first_word(args) in GIT_PUSHES) or (program == "jj" and args[:2] == ["git", "push"]) \
        or (program in ("hg", "sl") and first_word(args) == "push") \
        or (program == "gh" and args[:2] == ["repo", "create"] and "--push" in args)


def check(words, agent, state, direct=None):
    """Judge one simple command. state carries the shell's variables and its exported ones over to
    the commands after it (`HUSKY=0; export HUSKY`, `export HUSKY=0`). direct: whether the command stands on the line
    (LINE) or in a script file it runs (SCRIPT); None for what is no command (a case's pattern)."""
    if loop_over(words, state):
        return
    each = with_choices(words, state)
    if each is not None:
        for one, rest in each:
            check(one, agent, rest, direct)
        return
    given, words = words, filled(words, state.get("plain", {}), state.get("quoted", ()))
    grown = sum(len(w) for w in words if len(w) > COMMAND_LIMIT and w not in given)
    state["grown"] = state.get("grown", 0) + grown   # copies of a large variable, kept until the line is judged
    if state["grown"] > GROWN_LIMIT:
        block(GROWS)
    program, args, assignments = command_word(words)
    unread(words, args, direct, agent)
    from_pipe = program == "git" and "xargs" in words[:len(words) - len(args)]
    if from_pipe and args[git_options(args, {}):][:1] in ([], ["{}"]):
        block("git's command comes from a pipe here (xargs git), so it can't be read; write it out.")
    in_variables = ways_of(words)[1:] if words != given else []   # C='dotenv run git push'; $C
    for one in [*handed_on(words, args, state, given), *in_variables]:
        if state.get("depth", 0) >= DEEPEST:
            block("the command hands on commands too deeply to read, so it was blocked to be safe.")
        check(one, agent, {**state, "forwards": {}, "depth": state.get("depth", 0) + 1}, direct)
    program = program.lower()
    keep_settings(program, args, assignments, state)
    if program == "git":
        check_git(args, {**state["exported"], **assignments}, agent, direct)
    elif program.startswith("git-"):   # git's commands by their own names (git-push), where they are on the path
        check_git([program[len("git-"):], *args], {**state["exported"], **assignments}, agent)
    elif other_push(program, args) and not allow_push():
        block(f"{program}'s push is blocked: the user pushes. Deliver the work as the project profile says.")
    elif takes_hook_away(program, args):
        block("removing or switching off the project's own hooks is blocked (.git/hooks).")
    elif agent and release_reason(program, args):
        block(f"agents never publish, deploy or release ({release_reason(program, args)}); "
              "report back to the Sentinel instead.")
    left_on_the_site(program, args, state.get("documents") or ())


# The texts of a line's here-documents, for the commonest way to write a long text: --body "$(cat <<'EOF' …)".
DOCUMENTS = re.compile(r"<<-?[ \t]*(['\"]?)(\w+)\1[^\n]*\n(.*?)\n[ \t]*\2\b", re.DOTALL)


def left_on_the_site(program, args, documents):
    """What a program changes on the site that keeps the repository, unless pushing is allowed."""
    if documents:
        args = [a.replace(SUB, "\n".join(documents)) for a in args]
    if program == "glab" and "--no-verify" in args:   # glab stack save and amend commit
        block("skipping the project's own hooks is blocked (glab --no-verify).")
    left = None if allow_push() else site_writes.reason(program, args)
    if left:
        block(left)


def places(command, cwd):
    """{a simple command's words: LINE or SCRIPT}: whether each stands on the line itself, with what it gives a shell or
    eval, or in a script file it runs. What stands where a command could and is none is left out (commands_only)."""
    found, texts, seen, spent = {}, [(command, cwd, LINE)], set(), 0
    while texts and spent <= TEXTS_LIMIT:
        text, folder, place = here = texts.pop()
        if here in seen:
            continue
        seen.add(here)
        spent += len(text)
        try:
            outer, inner, _ = scan(in_this_way(text))
        except Unreadable:
            continue
        texts += [(t, folder, place) for t in inner]
        previous = None
        for words, after, inputs in split(outer):
            for reading in ways_of(words):
                try:
                    now, queued = inner_texts(reading, inputs, previous, folder)
                except ScriptUnreadable:
                    now, queued = [], []
                texts += [(t, folder, SCRIPT if from_file(reading, inputs) else place) for t in now + queued]
            folder = changed_directory(words, folder)
            previous = (words, inputs) if after in ("|", "|&") else None
        for words, _, _ in split(commands_only(outer)):
            for reading in ways_of(words):
                if found.get(tuple(reading)) != LINE:
                    found[tuple(reading)] = place
    return found


def from_file(words, inputs):
    """Whether what a command runs is a file's text: a script, a sourced file, a shell's input file."""
    name, args, _ = command_word(words)
    if name in SHELLS:
        return bool(inputs) or shell_options(args)[0] == "script"
    return name not in ("eval", "find", "git")


def judge_programs(command, cwd, agent):
    """Judge the commands that the line's own programs start (python3 -c, node -e, a script file): program_code.py."""
    for where, words in program_code.commands_started(command, cwd):
        try:
            check(words, agent, {"tried": [0]})
        except Blocked as reason:
            block(f"{str(reason).rstrip('.')} (started by {where}).")


def judge(event):
    """The reason this shell call is blocked, or None."""
    if event.kind == POWERSHELL:
        return powershell.judge(event.command, bool(event.agent_id), allow_push())
    try:
        if event.kind == SHELL:
            judge_line(event.command, event)
            if isinstance(event.command, str) and has_other_ways(event.command, event.cwd):
                with other_ways():
                    judge_line(event.command, event)
            if isinstance(event.command, str) and not allow_push():
                return push_barrier.in_doubt(event.command)
    except RecursionError:
        return "the command is too deeply nested to read, so it was blocked to be safe."
    except Unreadable as reason:
        return f"{reason}, so the command was blocked to be safe."
    except Blocked as reason:
        return str(reason)
    return None


def judge_line(command, event):
    """Judge every command of a line, and those its programs start; Blocked says why one is stopped."""
    if not isinstance(command, str):
        block("the hook could not read the command, so it was blocked to be safe.")
    agent = bool(event.agent_id)
    commands = simple_commands(command, event.cwd)
    state, place = {"quoted": set(IN_QUOTES.findall(command))}, places(command, event.cwd)
    state["documents"] = [found[2] for found in DOCUMENTS.findall(command)] if len(command) < COMMAND_LIMIT else []
    state["forwards"], state["tried"] = forwards_of(command, place), [0]
    for words in commands:
        check(words, agent, state, place.get(tuple(words)))
    judge_programs(command, event.cwd, agent)
