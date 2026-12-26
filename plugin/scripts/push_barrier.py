"""The second barrier of the release guard (decision 0056): a line written in a way the shell reader can be wrong about
is stopped when its text gives git a push.

in_doubt(command) asks two things. Is the line certain: written plainly, or with only such quotes, comments and
here-documents as bash can read in one way alone? If not, does git stand in its text with a push as its command? It is
asked only about a line the reader let through, so it never frees one."""
import re

from git_reading import GLOBAL_WITH_VALUE
from releases import GIT_PUSHES
from shell_commands import decode_ansi, written_plainly

# ----- whether a line is certain
# Plain characters that still hide a command: [[ …, a word's subscript, a block's output given to another command, zsh's
# words before a command, a program that runs its text, and what git runs for an option or a setting.
HIDES_WHEN_PLAIN = re.compile(
    r"\[\[|\w\[(?!\])|\b(?:fi|done|esac)\b[ \t]*\||\b(?:noglob|nocorrect|repeat|alias)\b"
    r"|(?:^|[;&|\n])[ \t]*[=-][ \t]*git\b"
    r"|\b(?:perl|ruby|php|lua|g?awk)\b|\bsed\b.*(?:(?<![A-Za-z])e\s+git|/\w*e\w*['\";])|--(?:u|rec|exe)[a-z-]*="
    r"|\b\w+\.[\w.]*\w=['\"]?\s*!?git\b|\b[A-Z_]*(?:COMMAND|EDITOR|PAGER|ASKPASS)=(?!=)|-filter\b|\bdifftool\b",
    re.IGNORECASE)
# An option of git's whose value starts with a git push, and those whose value is only a text.
GIVEN = re.compile(r"(?<![\w-])(-{1,2}[A-Za-z][\w-]*)[ \t=]*['\"]\s*!?git\s[^'\"]*push")
A_TEXT = re.compile(r"-[A-Za-z]*[^-uxOc]|--(?:message|grep|title|body|notes|regexp|format|pretty|author|trailer"
                    r"|subject)")
# Output sent to a file written out: it hides no command.
TO_A_FILE = re.compile(r"(?<![^\s;|])[12]?>>?[ \t]*[\w./~+-]+(?=[\s;&|]|$)")
# A here-document that is data for certain: before it only plain commands, without a quote, a variable or a pattern; its
# command one of these, its marker one word, quoted or with nothing below that the shell would work out.
BEFORE_DATA = re.compile(r"[\w \t\n./~:=@%+,;&>-]*")
TAKES_DATA = {"cat", "tee", "git", "gh", "python", "python3", "node"}
GIT_TAKES_DATA = {"commit", "tag", "notes", "hash-object"}
MARK = re.compile(r"<<(-?)[ \t]*(['\"]?)(\w+)\2(?:[ \t]*>>?[ \t]*[\w./~+-]+)?[ \t]*\n")
WORKED_OUT = re.compile(r"[$`\\]")
# One program given its code in quotes, with nothing the shell would work out.
CODE_ALONE = re.compile(r"(?P<program>python3?|node)(?:[ \t]+-[\w-]+)*[ \t]+"
                        r"(?P<text>\"[^\"$`\\!]*\"|'[^']*')\s*")
# Code that can start a program: only code that can't is data. Python's modules that start none may be brought in.
HARMLESS_IMPORT = re.compile(r"^[ \t]*(?:import[ \t]+(?:re|json|pathlib|datetime|textwrap|csv|math|string|io)"
                             r"|from[ \t]+(?:re|json|pathlib|datetime|textwrap|collections|io)[ \t]+import[ \t]+\w+)"
                             r"[ \t]*$",
                             re.MULTILINE)
CAN_START = re.compile(r"import|require|(?<!\.)\bexec|spawn|system|popen|eval|getattr|__|globalThis|process|Function",
                       re.IGNORECASE)
CODE = ("python", "python3", "node")
# A comment, where everything before it is plain and holds no quote. Only these end a word in bash.
COMMENT = re.compile(r"((?:[\w \t\n./~:=@%+,;|&-]*[ \t\n;|&])?)#[^\n]*", re.ASCII)
# A quoted word where everything before it is plain: its end can't be mistaken. The last form is a text given as
# "$(cat <<'EOF' … EOF)", the way a long message is often written.
QUOTED = re.compile(r"""((?:[\w \t\n./~:=@%+,*?|&;>-]|\$(?=[A-Za-z_]))*)"""
                    r"""(?:'[^']*'|"(?:[^"$`\\!]|\$[A-Za-z_]|\\[^"$`\\!\n])*\""""
                    r"""|"\$\(cat <<[ \t]*'(?P<mark>\w+)'\n(?:(?!(?P=mark)).*\n)*(?P=mark)\n[ \t]*\)")""")
# Programs that run nothing they are given in quotes. (Of git's options, HIDES_WHEN_PLAIN holds those that do.)
TAKES_TEXT = {"git", "gh", "grep", "egrep", "fgrep", "rg", "echo", "cat", "ls", "head", "tail", "wc", "sort", "uniq",
              "cd", "mkdir", "touch", "true", "fi", "done", "jq", "printf"}
BEFORE_A_COMMAND = {"if", "then", "elif", "else", "while", "until", "do", "!"}

# ----- whether its text gives git a push
GIT = re.compile(r"(?:^|[^\w.])git(?:\.exe)?$", re.IGNORECASE)
GIT_PUSH = re.compile(r"(?:^|[^\w.])git-(?:push|send-pack|http-push)$", re.IGNORECASE)
PUSHES = GIT_PUSHES | {"dcommit"}
PUSHES_BELOW = {"subtree", "lfs", "annex", "svn"}   # git's commands that have a push of their own
WITH_VALUE = {*GLOBAL_WITH_VALUE, "-c", "--config-env"}
# What may stand around git's words: redirections, whose & and | end no command; brackets, commas and spaces.
REDIRECTED = re.compile(r"(?:(?<!\d)\d+|\{\w+\}|&)?(?<![<>])[<>]{1,3}[&|]?[ \t]*[^\s;|&<>(){}]+")
BRACKETS = re.compile(r"[\s(){}\[\],<>]+")
WORDS = re.compile(r"[;|&`]|[^\s;|&`]+")
ANSI = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.DOTALL)
EXPANDED = re.compile(r"\$\{[^{}]*\}|[$<>]\([^()]*\)|`[^`]*`")
IFS = re.compile(r"\$IFS\b|\$\{IFS\}")   # a space by another name
IN_QUOTES = re.compile(r"\"[^\"]*\"|'[^']*'")
DEEPEST = 5   # expansions inside expansions that are looked through

IN_DOUBT = ("this line is written in a way whose commands can't be told for certain, and its text gives git a push; "
            "the user pushes, so it was blocked to be safe. If nothing here pushes, write it plainly: a file's text "
            "with the Write tool, a commit message in a file (git commit -F), a search as one plain command.")


def without(part, text, instead=""):
    """The text without each such part, read from its start: one goes on where the last one ended."""
    kept, at = [], 0
    while found := part.match(text, at):
        kept.append(found[1] + instead)
        at = found.end()
    return "".join(kept) + text[at:]


def runs_nothing(program, text):
    """Whether what a here-document or a quoted code holds starts no program."""
    return program not in CODE or not CAN_START.search(HARMLESS_IMPORT.sub("", text))


def after_data(command):
    """What follows the line's first here-document when that is data for certain, or None."""
    at = command.find("<<")
    before = without(QUOTED, command[:max(at, 0)], "_")
    mark = MARK.match(command, at) if at >= 0 and BEFORE_DATA.fullmatch(before) else None
    tabs = r"\t*" if mark and mark[1] else ""
    end = mark and re.compile(rf"^{tabs}{mark[3]}(?:\n|\Z)", re.MULTILINE).search(command, mark.end())
    words = re.split(r"[;&\n]+", before)[-1].split() if end else []
    if not words or words[0] not in TAKES_DATA or (words[0] == "git" and not GIT_TAKES_DATA & set(words[1:2])) \
            or (words[0] in CODE and "-m" in words):
        return None
    text = command[mark.end():end.start()]
    data = runs_nothing(words[0], text) and (mark[2] or not WORKED_OUT.search(text))
    return command[end.end():] if data else None


def certain(command):
    """Whether bash can read the line in one way alone, and the shell reader with it."""
    if HIDES_WHEN_PLAIN.search(TO_A_FILE.sub(" ", command)) \
            or not all(A_TEXT.fullmatch(option) for part in re.split(r"[;|&\n]", command)
                       if re.match(r"[ \t]*(?:\w+=\S*[ \t]+)*git\b", part) for option in GIVEN.findall(part)):
        return False
    command = without(COMMENT, command)
    while (rest := after_data(command)) is not None:
        command = without(COMMENT, rest)
    alone = CODE_ALONE.fullmatch(command)
    if (alone and runs_nothing(alone["program"], alone["text"])) or written_plainly(TO_A_FILE.sub(" ", command)):
        return True
    bare = TO_A_FILE.sub(" ", without(QUOTED, command, " _ "))
    parts = [[w for w in part.split() if w not in BEFORE_A_COMMAND] for part in re.split(r"[;|&\n]+", bare)]
    return written_plainly(bare) and {words[0] for words in parts if words} <= TAKES_TEXT


def one_mark(text):
    """The text with each quoted value that holds a space or a shell's mark as one mark."""
    text = re.sub(r"\\[ \t;|&<>]", "_", text)
    return IN_QUOTES.sub(lambda m: "$" if re.search(r"[\s;|&<>]", m[0]) else m[0], text)


def readings(command):
    """The text as it may be read: with and without joined lines, and with what is worked out or quoted as one mark."""
    text = IFS.sub(" ", ANSI.sub(lambda m: decode_ansi(m[1]), command))
    collapsed = text
    for _ in range(DEEPEST):
        collapsed = EXPANDED.sub("$", collapsed)
    found = {text, collapsed, one_mark(text), one_mark(collapsed)}
    return {re.sub(r"\$(?=['\"])|[\\'\"]", "", t) for each in found for t in (each, each.replace("\\\n", ""))}


def gives_a_push(text):
    """Whether push stands as git's own command: only options, their values, redirections, brackets and variables may
    stand between."""
    after_git = valued = False
    for word in WORDS.findall(BRACKETS.sub(" ", REDIRECTED.sub(" ", text))):
        plain = word.rstrip("$")
        verb = plain.partition("/")[0].lower()   # sed's s/x/git push/e
        if GIT_PUSH.search(plain) or (after_git and verb in PUSHES):
            return True
        if GIT.search(plain):
            after_git, valued = True, False
        elif after_git and (word in WITH_VALUE or word in PUSHES_BELOW):
            valued = True   # its value may hold spaces, so the words after it are all looked at
        elif not (valued or word.startswith("-") or "$" in word) or word in (*";|&`", "--"):
            after_git = False
    return False


def in_doubt(command):
    """The reason to stop a line the reader let through, or None."""
    return IN_DOUBT if not certain(command) and any(map(gives_a_push, readings(command))) else None
