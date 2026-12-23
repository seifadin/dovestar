"""Dovestar: what a PowerShell command may not do, for the release guard and the data folder guard.

PowerShell is not read word by word, as shell_commands.py reads a POSIX shell: strings run as code there in many
ways (`iex`, `& "git"`, -Command, Start-Process), and quotes, escapes and separators can join or part words. So this
only looks for text, wherever it sits and whatever it touches, and stops the command when it could be a release. The
Bash tool, which the hooks themselves need, runs the same command read properly, and a harmless command stopped here
goes there: the reason says so, except for one that can't be read at all.

It stops, in any letter case, quotes and PowerShell's escapes aside:
  - anyone: a text that names git and a push (unless pushing is allowed), a commit, or a way past the project's hooks
    (--no-v and its longer forms, core.hooksPath, HUSKY, an alias set, a section removed or renamed); a
    PowerShell started on an encoded command, which nobody can read; a command over 100,000 characters, which can't
    be read in time;
  - agents: any text that names git; a program that publishes or deploys, with its verb;
  - anyone: a path to the plugin's data folder, into it, or to a folder above it below the home folder.
What it can't see: a word built or decoded at run time ("pu" + "sh", a variable, a character code), a script file's
contents, npm started through its own script (node …/npm-cli.js), an alias written into git's config.worktree, and
the data folder reached from the current folder (a folder change, `.claude/..`), by a command on the home folder or
one above it, by a name built at run time (Join-Path, cmd's !USERPROFILE!) or shortened by Windows (CLAUDE~1), or
through a link. No other guard of the shell stage reads PowerShell."""
import fnmatch
import os
import re

from releases import GH_RELEASE_ENDPOINT, PACKAGE_MANAGERS, RELEASE_COMMANDS

QUOTES = re.compile("[\"'\u2018-\u201b\u201c-\u201e]")   # every character PowerShell takes as a quote
DASHES = re.compile("[\u2010-\u2015\u2212]")
BETWEEN = re.compile(r"[\s;|&(),=<>{}\[\]:@]+")   # what stands between two words
PROGRAM_ENDING = re.compile(r"\.(?:exe|cmd|bat|ps1)$")
# Words that hold "git" and are not git, and those that hold "push" and are not a push.
NOT_GIT = re.compile(r"\.git(?:hub|ignore|attributes|modules|keep)|github|digit|legit")
PUSH = re.compile(r"push(?!-location|d\b)|send-pack")
PAST_HOOKS = re.compile(r"commit|--no-v|hookspath|husky")
# An alias given to one command (git -c alias.x=…), and git told a setting (git config, --config-env, GIT_CONFIG_…).
ONE_ALIAS = re.compile(r"(?<![\w-])-c[\s,]*alias\.")
SETTING = re.compile(r"(?<![\w.-])config(?![\w./\\])|--config|git_?config")
SET_PAST_HOOKS = re.compile(r"alias|--rem|--ren|(?:remove|rename)-s")
# -EncodedCommand, or a shorter form of it, also glued to the program's name (powershell/enc).
ENCODED = re.compile(r"(?:(?<![\w.-])|(?<=powershell)|(?<=pwsh)|(?<=\.exe))(?:-+|/)e(?:nc(?!oding)|[nc]?(?![\w-]))")
RELEASE_VERB = re.compile(r"release|publ(?!ic)|^pub$|deploy")   # npm takes a shortened publish
RUNS = {"run", "run-script"}
# A path, a scoped package or a file: a script's name only after run.
A_FILE = re.compile(r"[\\/]|\.(?:[cm]?[jt]sx?|json|md)$")
LONGEST_COMMAND = 100_000
BASH = "run it through the Bash tool, where it is read word by word, if it is harmless"


def readings(command):
    """The command read two ways, in lower case: quotes and escapes dropped (g`it, "gi"t), and each as a space,
    since a closing quote ends a word ("push"origin) and an escape can be one (`t). Every dash is a hyphen."""
    text = DASHES.sub("-", re.sub(r"`\r?\n", " ", command)).lower()
    return (QUOTES.sub("", re.sub(r"[`^]", "", text)), QUOTES.sub(" ", re.sub(r"`\w|[`^]", " ", text)))


def words_of(text):
    """The words a reading holds: each as written, without the switches of a cmd it is glued to (/q/cnpm), and as a
    program's name (its folder and ending left out)."""
    found = set()
    for word in BETWEEN.split(text):
        found |= {word, re.sub(r"^(?:/[a-z])*/[ck]", "", word), PROGRAM_ENDING.sub("", re.split(r"[\\/]", word)[-1])}
    return found - {""}


def releases(texts):
    """The program that publishes or deploys, or None."""
    words = set().union(*map(words_of, texts))
    if "gh" in words and (words & {"release", "merge"} or any(map(GH_RELEASE_ENDPOINT.search, texts))):
        return "gh"
    if words & PACKAGE_MANAGERS and any(RELEASE_VERB.search(w) for w in words if words & RUNS or not A_FILE.search(w)):
        return min(words & PACKAGE_MANAGERS)
    return next((name for name, verbs in RELEASE_COMMANDS.items()
                 if name in words and (not verbs or words & set(verbs))), None)


def git_reason(texts, agent, may_push):
    """Why a command that names git is blocked, or None."""
    texts = [*texts, texts[0].replace("\\", "")]   # a backslash is an escape in a bash started here (g\it)

    def holds(pattern):
        return any(map(pattern.search, texts))
    if not any("git" in NOT_GIT.sub(" ", text) for text in texts):
        return None
    if agent:
        return f"agents don't run git in PowerShell; {BASH}."
    if holds(PAST_HOOKS) or holds(ONE_ALIAS) or (holds(SETTING) and holds(SET_PAST_HOOKS)):
        return ("this PowerShell command names git and a commit, or what could be a way past the project's own hooks; "
                f"{BASH}.")
    if holds(PUSH) and not may_push:
        return f"this PowerShell command names git and a push, and the user pushes; {BASH}."
    return None


def judge(command, agent, may_push):
    """The reason this command is blocked, or None."""
    if not isinstance(command, str):
        return "the hook could not read the command, so it was blocked to be safe."
    if len(command) > LONGEST_COMMAND:
        return "a PowerShell command this long can't be read in time, so it was blocked to be safe; split it up."
    texts = readings(command)
    if any(("powershell" in t or "pwsh" in t) and ENCODED.search(t) for t in texts):
        return "a PowerShell command given encoded can't be read, so it was blocked to be safe; give it as plain text."
    reason = git_reason(texts, agent, may_push)
    found = releases(texts) if agent and not reason else None
    if found:
        return f"agents never publish, deploy or release, and this PowerShell command names {found}; {BASH}."
    return reason


# The home folder by its names: ~, $HOME, ${env:HOME}, $($HOME), $env:USERPROFILE, $env:HOMEPATH, %USERPROFILE%.
HOME = re.compile(r"(?:~|\$\(?\$?\{?(?:\w+:)?(?:home|userprofile|homepath)\}?\)?|%(?:home|userprofile|homepath)%)(?=/)")
THIS_PROJECT = re.compile(r"\$\{?(?:pwd|psscriptroot)\}?(?=/)")   # variables that never stand for the home folder
LONGEST_NAME = 255   # characters a file system takes in one name
A_VARIABLE = re.compile(r"[$~%]")
GAP = "\0"   # stands for a space inside the home folder's own path, so the path stays one word


def parts_of(path):
    """A path's parts: no drive, no empty or `.` part, and each `..` taken with the part before it."""
    parts = []
    for part in re.sub(r"^[a-z]:", "", path).split("/"):
        if part == "..":
            parts = parts[:-1]
        elif part.rstrip("."):   # Windows leaves a name's last dots out
            parts.append(part.rstrip("."))
    return parts


def meets(word, parts):
    """Whether a path's parts, wildcards read, name a folder: it, one inside it, or one above it. A part too long to
    be a name (LONGEST_NAME) could only be wildcards, so it counts as one that matches."""
    return all(len(w) > LONGEST_NAME or fnmatch.fnmatchcase(p, w) for p, w in zip(parts, word))


def reaches(path, parts, home):
    """Whether a path as written reaches a folder (its parts; home: the home folder's). A path from the root, or with
    the home folder in it (a share, /proc/self/root), is compared from there. Any other may begin anywhere, so its
    end is compared with the folder's place below home: one part is enough after a variable or an expression, which
    may be the home folder; a plain path needs two, since a project may have a `.claude` folder of its own."""
    word = parts_of(path)
    inside = parts[:len(home)] == home
    if path.startswith("/") and len(word) > max(len(home) if inside else 1, 1) and meets(word, parts):
        return True
    if not inside or not home:
        return False
    below = parts[len(home):]
    varies = A_VARIABLE.search(path)
    for i in range(len(word)):
        rest = word[i + len(home):i + len(home) + len(below)]
        if rest and word[i:i + len(home)] == home and meets(rest, below):
            return True
        least = 1 if varies or (i == 0 and path.startswith("/")) else 2
        if len(word) - i >= least and re.search(r"\w", word[i]) and meets(word[i:i + len(below)], below):
            return True
    return False


def names_folder(command, folders, home=None):
    """How the command names one of these folders, or None: by its variable, by a path that reaches it, or by the
    last two parts of its path or of its parent's."""
    if len(command) > LONGEST_COMMAND:   # judge blocks it
        return None
    home = readings(home or os.path.expanduser("~"))[0].replace("\\", "/").rstrip("/")   # as the command is read
    texts = [text.replace("\\", "/") for text in readings(command)]
    if any("claude_plugin_data" in text for text in texts):
        return "CLAUDE_PLUGIN_DATA"
    whole = home.replace(" ", GAP)
    paths = {re.sub(r"^.*:(?=/)|^(?:\./+)+", "", path.replace(GAP, " "))   # no drive, provider or -Name: before it
             for text in texts for path in re.split(r"[\s;|&(),<>{}=]+", THIS_PROJECT.sub(
                 ".", HOME.sub(lambda _: whole, text.replace(home, whole)))) if "/" in path}
    squeezed = [re.sub(r"/(?:\./|/)+", "/", text) for text in texts]
    home_parts = parts_of(home)
    for folder in folders:
        parts = parts_of(readings(folder or "")[0].replace("\\", "/"))
        if not parts:
            continue
        above = len(home_parts) if parts[:len(home_parts)] == home_parts else 1
        tails = [r"(?:^|\W)" + re.escape("/".join(parts[-2:]))] if len(parts) > 1 else []
        if len(parts) - 1 > above + 1:   # the parent's, only where a path starts: app/plugins/data is a project's own
            tails.append(r"(?<![\w/-])" + re.escape("/".join(parts[-3:-1])))
        if (any(reaches(path, parts, home_parts) for path in paths)
                or any(re.search(t + r"(?![\w.-])", text) for t in tails for text in squeezed)):
            return folder
    return None
