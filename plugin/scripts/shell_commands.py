"""Dovestar shell reading, shared by the release guard and the delivery gate: what a Bash command
line will run, read the way the shell reads it. It only reads; each hook decides what to do with
the commands, and what to do when a command can't be read (the guard blocks, the gate judges what
it could read and lets the rest through with a note).

simple_commands(command, cwd) lists every simple command the line runs, as words without
redirections, inner commands included:
  - lines, `;`, `&&`, `||`, `|`, `&`, sub-shells and groups; line continuations; `$'…'` quoting;
    NUL bytes dropped, as bash drops them from its input; punctuation inside quotes stays a word;
  - comments (a `#` starting a word, outside quotes), here-document bodies (data, unless fed to a
    shell; their `$(…)` and backticks run when the delimiter isn't quoted), arithmetic `$((…))`;
  - `$(…)`, backticks and `<(…)`/`>(…)` outside single quotes, read on their own (in the outer
    command each becomes one placeholder word, SUB, since what it prints can't be known);
  - `bash -c "…"`, `bash -s`, `eval` and `source` (read in place, since they run in the current
    shell), here-strings and here-documents fed to a shell (directly, behind a wrapper or through a
    pipe), `echo`/`printf`/`cat` output piped into a shell, `find -exec`, `env -S`, `npx -c`, and what git runs
    itself (`submodule foreach`, `bisect run`, `rebase --exec`, `for-each-repo`); the
    assignments in front of a command carry into the shells it starts;
  - script files that exist when the hook runs: `bash x.sh`, `bash < x.sh`, `source x.sh`,
    `cat x.sh | sh`, and a text file run by its path (with a shell on its `#!` line, or none); a
    `cd` earlier on the line, `~`, `$HOME` and `$PWD` are followed when finding them.
command_word(words) gives the program a simple command runs, past assignments, shell keywords and
wrappers (`env`, `sudo`, `xargs`, `timeout`, `npx`, …), with the assignments made in front of it.

It reads within limits rather than to a depth: a command longer than COMMAND_LIMIT characters isn't
read, substitutions nest at most NESTING_LIMIT deep, and inner texts are read from a queue up to a
work budget (ten times the command's length, at least three script files' worth). Past a limit, or on a script file that
can't be read, Unreadable is raised, carrying the commands read so far. What it can't know: a file
the same line writes first, a path built from other variables, a command built while running
(`git $(echo push)`, `$CMD push`), the output of a command run as a script (`bash <(…)`), a
here-document piped on a later line (`cat <<EOF |` with the shell after the body), a here-document
fed to a group (`{ …; } <<EOF`), and programs it doesn't know that run other commands
(`python -c`, `ssh host …`).

A few lines may be read in more than one way (other_ways): a guard that must not miss a command judges the line again
there. The first reading stays what it is, so a second one can only stop more.
"""
import contextlib
import functools
import os
import re
import shlex
from collections import deque


class Mode:
    """How lines are read now. Each reading is kept apart (simple_commands)."""
    files = True   # whether the scripts a line runs are opened (typed_only)
    ways = False   # whether a line's other ways are read too (other_ways)


_mode = Mode()


@contextlib.contextmanager
def typed_only():
    """Lines read inside are read as typed: no script they run is opened."""
    _mode.files = False
    try:
        yield
    finally:
        _mode.files = True


@contextlib.contextmanager
def other_ways():
    """Lines read inside are read in their other ways too: `a &>f b` as bash reads it, one command `a b` (the first
    reading takes it as sh does, for two), and each word a wrapper in SPLITS may start its command at."""
    _mode.ways = True
    try:
        yield
    finally:
        _mode.ways = False


SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
SUB = "__dovestar_substitution__"
ARITHMETIC = "0"   # what $((…)) stands for in the outer command
PUNCTUATION = "();<>|&\n"
# Punctuation inside quotes is written as these stand-ins while splitting, then restored in each word.
STAND_IN = {c: chr(0xE000 + k) for k, c in enumerate(PUNCTUATION)}
RESTORE = str.maketrans({v: k for k, v in STAND_IN.items()})
HIDE = str.maketrans(STAND_IN)
KEYWORDS = {"if", "then", "elif", "else", "fi", "while", "until", "do", "done", "{", "}", "!", "function", "coproc"}
# Wrappers that run the rest of their words as a command: their options that take the next word as a
# value, and how many plain words come before the command (timeout's duration).
WRAPPERS = {
    "env": ({"-u", "--unset", "-C", "--chdir"}, 0),
    "command": (set(), 0),
    "builtin": (set(), 0),
    "exec": ({"-a"}, 0),
    "nohup": (set(), 0),
    "time": ({"-f", "-o", "--format", "--output"}, 0),
    "sudo": ({"-u", "-g", "-h", "-p", "-C", "-D", "-r", "-t", "-U", "-T"}, 0),
    "doas": ({"-u", "-C"}, 0),
    "nice": ({"-n", "--adjustment"}, 0),
    "ionice": ({"-c", "-n", "-p"}, 0),
    "timeout": ({"-s", "--signal", "-k", "--kill-after"}, 1),
    "stdbuf": ({"-i", "-o", "-e"}, 0),
    "setsid": (set(), 0),
    "watch": ({"-n", "--interval"}, 0),
    "xargs": ({"-I", "-n", "-P", "-L", "-s", "-d", "-E", "-a", "--max-args", "--max-procs", "--delimiter",
               "--arg-file", "--max-lines", "--max-chars", "--eof"}, 0),
    "npx": ({"-p", "--package"}, 0),
    "cross-env": (set(), 0),
    "dotenv": ({"-e", "-c", "-v", "-p"}, 0),
    "strace": ({"-e", "-o", "-p", "-s", "-u", "-P", "-S", "-O", "-X", "-a", "-b", "-I", "-E", "-U"}, 0),
    "unbuffer": (set(), 0),
    "busybox": (set(), 0),
    "chroot": ({"--userspec", "--groups"}, 1),
    "bunx": ({"-p", "--package"}, 0),
    "parallel": ({"-j", "--jobs", "-S", "--sshlogin", "--joblog", "--results"}, 0),
}
# Wrapper options whose value is itself a command line.
COMMAND_OPTIONS = {"env": {"-S", "--split-string"}, "npx": {"-c", "--call"}}
SHELL_VALUE_OPTIONS = {"-O", "+O", "-o", "+o", "--rcfile", "--init-file"}
STDIN_PATHS = {"/dev/stdin", "/dev/fd/0", "-"}
COMMAND_LIMIT = 200_000   # characters; a longer command isn't read
NESTING_LIMIT = 30   # substitutions inside substitutions
FILE_LIMIT = 1024 * 1024   # a script file larger than this is judged unreadable (configure scripts fit)
FIRST_LINE = 256   # bytes read to see whether a file run by its path is a script
BUDGET_FACTOR, BUDGET_MIN = 10, 3 * FILE_LIMIT
HEAD_CHARS = 400   # how much of a simple command is read to find its program
MARKER_CHARS = 300   # how far a here-document marker is read (its delimiter is short)
INLINE_DEPTH = 20   # eval/source nesting read in place; deeper ones are queued
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*\+?=", re.ASCII)   # A=x, and A+=x, which adds to what A holds
PROGRAM_ENDING = re.compile(r"\.(?:exe|cmd|bat|com)$", re.IGNORECASE)   # git.exe is git
HEREDOC_AT = re.compile(r"<<(-?)[ \t]*\\?(['\"]?)([A-Za-z_][\w.-]*)\2")
# A line written plainly: words, quotes, variables by their bare name, and marks between commands; output may only be
# thrown away. What such a line does can be told from its words; the many ways to hide a command need other syntax.
PLAIN = re.compile(r"(?:[\w \t\n./~:=@%+,*?!|&;\"'\[\]-]|\$(?=[A-Za-z_]))*")
PLAIN_LIMIT = 2000   # characters
DISCARDED = re.compile(r"(?:(?<![^\s;|])[12]|&)?>[ \t]*/dev/null(?=[\s;&|]|$)|(?<![^\s;|])2>&1(?=[\s;&|]|$)")
SEPARATOR_CHARS = ";&|()\n"   # where a new simple command may start (a case pattern ends with ")")


class Unreadable(Exception):
    """The command line can't be read within the limits, or runs a script that can't be read.
    commands holds the simple commands read before it stopped."""

    commands = ()


class TooLarge(Unreadable):
    def __init__(self):
        super().__init__("the command is too large or too deeply nested to read")


class ScriptUnreadable(Unreadable):
    def __init__(self, path, why):
        super().__init__(f"the script {path} {why}")


class Unclosed(Unreadable):
    def __init__(self):
        super().__init__("a substitution in the command is never closed")


class Budget:
    """How much text may still be read: BUDGET_FACTOR times the command's length, at least BUDGET_MIN."""

    def __init__(self, command):
        self.left = max(BUDGET_FACTOR * len(command), BUDGET_MIN)

    def spend(self, text):
        self.left -= len(text)
        if self.left < 0:
            raise TooLarge


# --- Small text helpers ------------------------------------------------------------------------

def decode_ansi(body):
    """The text of a $'…' word: its backslash escapes decoded."""
    try:
        return body.encode("latin-1", "backslashreplace").decode("unicode_escape")
    except (UnicodeDecodeError, ValueError):
        return body


def closing_paren(text, start):
    """The index of the ) closing the ( at start, counting parentheses only (for arithmetic), or -1."""
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    return -1


def closing_backtick(text, start):
    """The index of the ` closing the one at start (escaped ones skipped), or -1."""
    i = start + 1
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == "`":
            return i
        i += 1
    return -1


def closing_ansi(text, start):
    """The index of the ' closing a $'…' whose body starts at start (\\' doesn't close it), or -1."""
    i = start
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == "'":
            return i
        i += 1
    return -1


def arithmetic_end(text, i):
    """For $(( at i: the index of its closing )) when it is arithmetic, or -1 when it is a command
    substitution of a sub-shell, such as $((cd x) ) (bash's own rule: the (( must close with ))."""
    inner = closing_paren(text, i + 2)
    return inner + 1 if inner > 0 and text.startswith(")", inner + 1) else -1


def without_continuations(text):
    """text with its line continuations (an odd run of \\ before a new line) removed."""
    return re.sub(r"(?<!\\)((?:\\\\)*)\\\n", r"\1", text)


def logical(text, start, stop_at_newline):
    """(text from start with continuations removed, up to the end of the logical line or
    MARKER_CHARS characters, and the raw index for each character of it)."""
    out, where, i = [], [], start
    while i < len(text) and (stop_at_newline or len(out) < MARKER_CHARS):
        if text.startswith("\\\n", i):
            i += 2
            continue
        if stop_at_newline and text[i] == "\n":
            break
        out.append(text[i])
        where.append(i)
        i += 1
    where.append(i)
    return "".join(out), where


def substitutions_in(body):
    """The $(…) and `…` of an unquoted here-document body: the shell runs them, quotes or not."""
    found, i = [], 0
    while i < len(body):
        if body[i] == "\\":
            i += 2
            continue
        if body.startswith("$((", i) and arithmetic_end(body, i) > 0:
            i = arithmetic_end(body, i) + 1
            continue
        if body.startswith("$(", i) or body[i] == "`":
            end = closing_paren(body, i + 1) if body[i] == "$" else closing_backtick(body, i)
            if end < 0:
                found.append(body[i + (2 if body[i] == "$" else 1):])
                break
            found.append(body[i + 2:end] if body[i] == "$" else body[i + 1:end])
            i = end + 1
            continue
        i += 1
    return found


# --- Reading one text --------------------------------------------------------------------------

class Scanner:
    """One pass over a text that reads quotes as a shell does. Builds the text with comments,
    line continuations, here-document bodies and substitutions taken out (punctuation in quotes
    hidden as stand-ins), and collects the texts run inside it. With closing=True it reads the
    inside of a $( … ) and stops at its closing parenthesis (end is then its index, or -1)."""

    def __init__(self, text, start=0, closing=False, nesting=0):
        if nesting > NESTING_LIMIT:
            raise TooLarge
        self.text, self.out, self.inner, self.pending = text, [], [], []
        self.documents = []   # (the command before the marker, the rest of its line, the body) of each here-document
        self.i, self.quote, self.word_start, self.segment = start, None, True, 0
        self.closing, self.nesting, self.parens, self.end, self.cases = closing, nesting, 0, -1, 0
        self.judged = (-1, False, "")
        self.piped = (-1, False, "")

    def run(self):
        text = self.text
        while self.i < len(text) and self.end < 0:
            if self.quote == "'":
                self.quoted("'")
            elif text.startswith("\\\n", self.i):   # a line continuation: gone, outside single quotes
                self.i += 2
            elif text[self.i] == "\\" and self.i + 1 < len(text):
                self.emit("\\" + text[self.i + 1].translate(HIDE))
                self.i += 2
            elif self.substitution():
                continue
            elif self.quote == '"':
                self.quoted('"')
            else:
                self.unquoted()
        return "".join(self.out), self.inner

    def emit(self, piece, word_start=False):
        self.out.append(piece)
        self.word_start = word_start

    def quoted(self, quote):
        c = self.text[self.i]
        self.emit(c.translate(HIDE) if c != quote else c)
        if c == quote:
            self.quote = None
        self.i += 1

    def substitution(self):
        """$((…)) arithmetic as one word; $(…), `…`, <(…), >(…) read on their own, SUB in their place."""
        text, i = self.text, self.i
        if text.startswith("$((", i):
            end = arithmetic_end(text, i)
            if end > 0:   # arithmetic: one word, and its << is a shift
                self.inner.extend(substitutions_in(text[i + 3:end - 1]))
                self.emit(ARITHMETIC)
                self.i = end + 1
                return True
        process = self.quote is None and text.startswith(("<(", ">("), i)
        if text[i] == "`":
            end = closing_backtick(text, i)
            if end < 0:
                raise Unclosed
            self.inner.append(text[i + 1:end])
        elif process or text.startswith("$(", i):
            inside = Scanner(text, i + 2, closing=True, nesting=self.nesting + 1)
            inside.run()
            end = inside.end
            if end < 0:
                raise Unclosed
            self.inner.append(text[i + 2:end])
        else:
            return False
        self.emit(" " + SUB + " " if process else SUB)
        self.i = end + 1
        return True

    def unquoted(self):
        text, i, c = self.text, self.i, self.text[self.i]
        if c in "'\"":
            self.quote = c
            self.emit(c)
            self.i += 1
        elif text.startswith("$'", i):   # $'…': decoded, and kept as one quoted word
            end = closing_ansi(text, i + 2)
            end = len(text) if end < 0 else end
            self.emit(shlex.quote(decode_ansi(text[i + 2:end]).translate(HIDE)))
            self.i = end + 1
        elif c == "#" and self.word_start:
            end = text.find("\n", i)
            self.i = len(text) if end < 0 else end
        elif text.startswith("<<<", i):   # a here-string: one piece, never a here-document
            self.emit("<<<", word_start=True)
            self.i += 3
        elif text.startswith("<<", i) and self.heredoc_marker():
            pass
        elif c == "\n" and self.pending:
            self.emit("\n", word_start=True)
            self.i += 1
            self.heredoc_bodies()
            self.segment = len(self.out)
        elif self.closing and c in "()" and not (c == ")" and self.cases):
            self.parens += 1 if c == "(" else -1
            if self.parens < 0:   # the parenthesis that closes the substitution
                self.end = i
                return
            self.emit(c, word_start=True)
            self.segment = len(self.out)
            self.i += 1
        elif self.closing and self.at_command_start() and re.match(r"(?:case|esac)(?![\w-])", text[i:i + 5]):
            self.cases += 1 if text.startswith("case", i) else -1   # a case pattern's ) closes nothing
            self.emit(text[i:i + 4])
            self.i += 4
        else:
            self.emit(c, word_start=c in " \t\n;&|()<>")
            if c in SEPARATOR_CHARS:
                self.segment = len(self.out)
            self.i += 1

    def at_command_start(self):
        """Whether nothing but blanks has been written since the current simple command began."""
        return not "".join(self.out[self.segment:]).strip()

    def heredoc_marker(self):
        """A here-document marker at self.i, read across line continuations; False if none."""
        marker, where = logical(self.text, self.i, stop_at_newline=False)
        m = HEREDOC_AT.match(marker)
        if not m:
            return False
        if self.judged[0] != self.segment:   # once per simple command: is it a shell?
            head = "".join(self.out[self.segment:self.segment + HEAD_CHARS])
            self.judged = (self.segment, runs_a_shell(head.translate(RESTORE)), head.translate(RESTORE))
        after = where[m.end()]
        if after >= self.piped[0]:   # once per logical line: does the rest of it pipe into a shell?
            rest, rest_where = logical(self.text, after, stop_at_newline=True)
            self.piped = (rest_where[-1], piped_into_shell(rest), rest)
        self.pending.append((m.group(3), m.group(1) == "-", bool(m.group(2)), self.judged[1] or self.piped[1],
                             (self.judged[2], self.piped[2])))
        self.emit(self.text[self.i:after])
        self.i = after
        return True

    def heredoc_bodies(self):
        """The bodies of this line's here-documents, in order, from self.i."""
        text = self.text
        for delimiter, strip, quoted, fed, line_around in self.pending:
            start, body_end = self.i, None
            while self.i < len(text):
                line_start = self.i
                end = text.find("\n", self.i)
                end = len(text) if end < 0 else end
                while not quoted and end < len(text) and odd_backslashes(text, line_start, end):
                    end = text.find("\n", end + 1)   # a continuation joins the next line
                    end = len(text) if end < 0 else end
                line = text[line_start:end]
                if not quoted:
                    line = without_continuations(line)
                self.i = end + 1
                if (line.lstrip("\t") if strip else line) == delimiter:
                    body_end = line_start
                    break
            closed = body_end is not None
            body = text[start:body_end if closed else len(text)]
            self.documents.append((*line_around, re.sub(r"(?m)^\t+", "", body) if strip else body))
            if fed or not closed:   # fed to a shell, or never closed: read as commands
                self.inner.append(body)
            elif not quoted:
                self.inner.extend(substitutions_in(body))
        self.pending = []
        self.i = min(self.i, len(text))


SPLITS = {"dotenv", "xargs"}   # wrappers whose options may have a value or none: two programs, or versions, of one name
SPLIT_WORDS = 500   # how far their options are read; one whose command is still unclear there is stopped as too large
WITH_VALUE = re.compile(r"--[^=]+=|-[nPLs]\d+$|-I.")   # an option written with its value: the next word is none
JOINED = re.compile(r"&>(>?)")   # &>file and &>>file, which end no command in bash


def has_other_ways(command, cwd=None):
    """Whether a text the line reads holds what other_ways reads anew (yes where the line was not read whole)."""
    texts = texts_read(command, cwd)
    return texts is None or any("&>" in text or any(name in text for name in SPLITS) for text in texts)


def in_this_way(text):
    """A text as the reading in hand takes it (other_ways)."""
    return JOINED.sub(r">\1", text) if _mode.ways else text


def ways_of(words):
    """A command's words, and in other_ways every command its wrappers may run instead."""
    return [words, *(every_reading(words) if _mode.ways else [])]


def mode_now():
    """What a kept result of reading must be kept by."""
    return _mode.files, _mode.ways


def other_readings(words):
    """The commands that dotenv or xargs in front of them may run, whichever of its options take a value: one from each
    word that could start it."""
    at = next((i for i, word in enumerate(words) if program_name(word) in SPLITS
               and command_word([*words[:i], "probe"])[0] == "probe"), None)
    if at is None:
        at = next((i for i, word in enumerate(words) if re.fullmatch(r"-[A-Za-z]*m(?:dotenv)?", word)
                   and "dotenv" in (word[-6:], *words[i + 1:i + 2])
                   and command_word(words)[0].startswith("python")), None)   # python3 -u -m dotenv run <command>
    if at is None:
        return []
    found, after_option = [], False
    for k in range(at + 1, len(words)):
        if k > at + SPLIT_WORDS:
            raise TooLarge
        if words[k] == "--":
            return [*found, words[k + 1:]]
        if words[k].startswith("-"):
            after_option = not WITH_VALUE.match(words[k])
            continue
        found.append(words[k:])
        if words[k] in ("run", "dotenv"):   # python-dotenv's own word before the command
            after_option = False
            continue
        if words[k].startswith("$") or SUB in words[k]:   # $OPTS: options, perhaps, and the command comes after them
            after_option = True
            continue
        if not after_option:
            break
        after_option = False
    return found


def every_reading(words):
    """other_readings, and those of the commands found there."""
    found, waiting = [], [words]
    while waiting:
        for reading in other_readings(waiting.pop()):
            if reading and reading not in found:
                found.append(reading)
                waiting.append(reading)
    return found


def written_plainly(text):
    return len(text) <= PLAIN_LIMIT and PLAIN.fullmatch(DISCARDED.sub(" ", text)) is not None


# Kept for the whole process, which judges one call: each check of a stage reads the same texts, and a limit would let
# the hundreds of small texts inside a large script push the script itself out before the next check asks for it.
def scan(text):
    """(the outer text, the texts run inside it, its here-documents) of a whole text (Scanner)."""
    return scan_once(text, _mode.ways)   # a here-document's shell may be found in one way only


@functools.cache
def scan_once(text, _ways):
    scanner = Scanner(text.replace("\0", ""))
    outer, inner = scanner.run()
    return outer, tuple(inner), tuple(scanner.documents)


def odd_backslashes(text, start, end):
    """Whether the line text[start:end] ends with an odd run of backslashes."""
    line = text[start:end]
    return (len(line) - len(line.rstrip("\\"))) % 2 == 1


def runs_a_shell(text):
    """Whether the simple command at the start of text runs a shell (or sources its input)."""
    try:
        outer, _ = Scanner(text).run()
        entries = split(outer)
    except (ValueError, Unreadable):
        return False
    first = entries[0][0] if entries else []
    for words in ways_of(first):
        name, args, _ = command_word(words)
        if name in SHELLS or (name in ("source", ".") and args[:1] != [] and args[0] in STDIN_PATHS):
            return True
    return False


def piped_into_shell(rest_of_line):
    """Whether the rest of a logical line pipes into a command that runs a shell (sudo bash, …)."""
    return any(runs_a_shell(part) for part in re.split(r"\|&?", rest_of_line)[1:])


WORD_PART = re.compile(rf"""(?P<space>[ \t\r]+)|(?P<mark>[{PUNCTUATION}]+)|(?P<plain>[^ \t\r{PUNCTUATION}'"\\]+)"""
                       r"""|'(?P<single>[^']*)'|"(?P<double>[^"\\]*(?:\\.[^"\\]*)*)"|\\(?P<escaped>.)""", re.DOTALL)
PLAIN_PART = re.compile(r"""(?P<space>[ \t\r\n]+)|(?P<plain>[^ \t\r\n'"\\]+)"""
                        r"""|'(?P<single>[^']*)'|"(?P<double>[^"\\]*(?:\\.[^"\\]*)*)"|\\(?P<escaped>.)""", re.DOTALL)
ESCAPED_IN_QUOTES = re.compile(r'\\(["\\])')


def words_of(text, parts=WORD_PART):
    """The words and the marks (runs of PUNCTUATION) of a text, quotes and backslashes taken off; ValueError for a quote
    that never closes. It splits as Python's own shlex does (posix, whitespace_split), which the tests compare it with;
    shlex adds a long word up letter by letter, so 900 KB in quotes took it most of a minute (decision 0040)."""
    found, word, at = [], None, 0
    for part in parts.finditer(text):
        if part.start() != at:
            break
        at, kind = part.end(), part.lastgroup
        if kind not in ("space", "mark"):
            given = part[kind]
            word = [] if word is None else word
            word.append(ESCAPED_IN_QUOTES.sub(r"\1", given) if kind == "double" else given)
            continue
        if word is not None:
            found.append("".join(word))
            word = None
        if kind == "mark":
            found.append(part[kind])
    if at < len(text):
        raise ValueError(text[at:at + 1])   # a quote that never closes, or a backslash at the end
    return found if word is None else [*found, "".join(word)]


ENV_TEXT = re.compile(r"""("(?:\\.|[^"\\])*"|'[^']*'|\\[^c])|(?:^|(?<=\s)|(?<=\\_))\#.*|\\c.*""", re.DOTALL)


def words_written(text, wrapper):
    """The words of a command line given to a wrapper as one word. env runs no shell: it splits at blanks alone (\\_ is
    one too), ends at a comment or \\c, and reads options of its own in that text, so it stays in front."""
    env = program_name(wrapper) == "env"
    if env:
        text = ENV_TEXT.sub(lambda m: m[1] or "", text).replace("\\_", " ").translate({11: " ", 12: " "})
    try:
        return [wrapper, *plain_words(text)] if env else words_of(text)
    except ValueError:
        return [wrapper, *text.split()] if env else text.split()


def plain_words(text):
    """The words of a text as shlex.split gives them, in a time that grows with it (words_of)."""
    return words_of(text, PLAIN_PART)


def split(text):
    """The simple commands of an already scanned text: (words, the separator after them, the
    files fed to them with <). Each caller gets its own copy of the lists."""
    return [(list(words), after, list(inputs)) for words, after, inputs in split_once(text)]


@functools.cache   # as scan
def split_once(text):
    try:
        tokens = words_of(text)
    except ValueError:   # unbalanced quotes: a plain split, line by line and at every separator
        tokens = re.findall(r"[^ \t\r]+", re.sub(r"([;&|()\n])", r" \1 ", text))
    found, words, inputs, here = [], [], [], None
    skip = False
    for token in tokens:
        punctuation = bool(token) and all(c in PUNCTUATION for c in token)
        word = token.translate(RESTORE)
        if skip:
            skip = False
            if here == "<<<":
                words.append("<<<" + word)
            elif here == "<":
                inputs.append(word)
            continue
        if not punctuation:
            words.append(word)
            continue
        at = min((token.index(c) for c in "<>" if c in token), default=len(token))
        if token[:at]:   # a separator (or the & of &>): the simple command ends
            found.append((words, token[:at].strip("\n") or token[:at], inputs))
            words, inputs = [], []
        if at < len(token):   # a redirection: dropped with its descriptor number and its target
            if words and words[-1].isdigit():
                words.pop()
            redirection = token[at:]
            here = "<<<" if redirection.startswith("<<<") else "<" if redirection == "<" else None
            skip = True
    found.append((words, "", inputs))
    return [entry for entry in found if entry[0]]


# What stands where a command could and is none: a comparison, the patterns of a case, the items of an array.
COMMAND_START = r"(?:^|[;&|({!\n]|\b(?:if|then|elif|else|while|until|do|time)\b)[ \t]*"
# [[ a > b ]], and (( a > b )) when its parentheses close together.
COMPARISON = re.compile(rf"({COMMAND_START})(?:\[\[\s(?:(?!\]\]).)*\s\]\]|\(\((?:[^()]|\([^()]*\))*\)\))", re.DOTALL)
# Punctuation in quotes ends a pattern too, so that a long quoted text is not searched over and over.
IN_A_PATTERN = rf"[^()\n;{''.join(map(chr, RESTORE))}]"
CASE_PATTERN = re.compile(rf"(\bcase\b{IN_A_PATTERN}{{1,200}}?\sin\s|;;&?|;&)(\s{{0,200}})(?!\s|esac\b)"
                          rf"\(?{IN_A_PATTERN}{{0,500}}\)")
ARRAY = re.compile(r"(\b[A-Za-z_]\w*(?:\[[^\]\n]*\])?\+?=)\((?:[^()]|\([^()]*\))*\)")


def commands_only(outer):
    """A scanned text without what stands where a command could and is none (COMPARISON, CASE_PATTERN, ARRAY)."""
    return ARRAY.sub(r"\1", CASE_PATTERN.sub(r"\1\2;", COMPARISON.sub(r"\1 : ", outer)))


def texts_read(command, cwd=None):
    """Every text the line's reading went through (its own, and each script it runs), in order, or None where it was not
    read whole. A line no longer kept is read again."""
    with contextlib.suppress(Unreadable):
        simple_commands(command, cwd)
    found = _read.get((command, cwd, *mode_now()))
    return None if found is None or found[1] is not None else [text for text, _ in found[2].seen]


# --- Which program a simple command runs -------------------------------------------------------

@functools.lru_cache(maxsize=4096)
def program_name(word):
    """A program's name from the word that starts it: no folder, and no Windows ending (git.exe)."""
    return PROGRAM_ENDING.sub("", re.split(r"[\\/]", word)[-1]) or os.path.basename(word)


def command_word(words):
    """(program base name, its arguments, the assignments made in front of it)."""
    name, args, assignments, _ = locate(words)
    return name, args, assignments


def locate(words):
    """command_word, plus the program word as written (a path, perhaps)."""
    assignments = {}
    i = 0
    while i < len(words):
        word = words[i]
        if ASSIGNMENT.match(word):
            name, _, value = word.partition("=")
            added = name.endswith("+")   # A+=x is read as A=${A}x
            assignments[name.rstrip("+")] = f"${{{name[:-1]}}}{value}" if added else value
            i += 1
        elif word == "coproc":   # coproc NAME { …; } or coproc command
            i += 2 if i + 2 < len(words) and words[i + 2] == "{" else 1
        elif word == SUB or word in KEYWORDS:
            i += 2 if word == "function" else 1
        elif program_name(word) in WRAPPERS:
            wrapper = word
            i, text = past_wrapper(words, i, assignments)
            if text is not None:   # env -S 'command', npx -c 'command': its words put in place
                words, i = [*words_written(text, wrapper), *words[i:]], 0
        else:
            return program_name(word), words[i + 1:], assignments, word
    return "", [], assignments, ""


def takes_value(option, with_value):
    """Whether an option (or a cluster of short options, as in sudo -iu) takes the next word. In a cluster, what follows
    the first letter that takes a value is that value: sudo -uroot takes none."""
    if option in with_value:
        return True
    letters = {o[1] for o in with_value if len(o) == len("-x")}
    first = next((at for at, letter in enumerate(option) if at and letter in letters), 0)
    return len(option) > len("-x") and not option.startswith("--") and first == len(option) - 1


def past_wrapper(words, i, assignments):
    """(index of the first word after a wrapper and its options, None); or, for an option whose value is itself a
    command line, (index of the first word after it, that text). The wrapper's own assignments (env A=1) are
    recorded."""
    name = program_name(words[i])
    with_value, plain = WRAPPERS[name]
    i += 1
    while i < len(words) and ((words[i].startswith("-") and (words[i] != "-" or name == "env"))   # env - is env -i
                              or sets_variable(words[i], name)):
        option = words[i]
        i += 1
        if sets_variable(option, name):
            key, _, value = option.partition("=")
            assignments[key] = value
            continue
        if option == "--":
            i += name == "env" and words[i:i + 1] == ["-"]
            while i < len(words) and name == "env" and "=" in words[i]:   # after -- env still takes settings
                key, _, value = words[i].partition("=")
                assignments[key], i = value, i + 1
            break
        runs, taken, value = env_option(option) if name == "env" else wrapper_option(option, name, with_value)
        if runs and (value is not None or i < len(words)):
            return (i, value) if value is not None else (i + 1, words[i])
        i += taken
    return i + plain, None


def sets_variable(word, name):
    """Whether a word in front of a command sets a variable; env takes any word with an = for one."""
    return bool(ASSIGNMENT.match(word)) or (name == "env" and "=" in word and not word.startswith("-"))


def wrapper_option(option, name, with_value):
    """(whether its value is a command line, how many following words it takes, the value written with it, or None)."""
    stem, equals, value = option.partition("=")
    if stem in COMMAND_OPTIONS.get(name, ()):
        return True, 0, value if equals else None
    return False, int(takes_value(option, with_value)), None


ENV_LONG = ("--split-string", "--unset", "--chdir", "--argv0", "--ignore-environment", "--null", "--debug")


def env_option(option):
    """wrapper_option for env, which reads its options as GNU programs do: short ones together (-iS 'command'), long
    ones cut short (--unse NAME)."""
    if option.startswith("--"):
        stem, equals, value = option.partition("=")
        full = next((long for long in ENV_LONG if long.startswith(stem)), "")
        return full == "--split-string", int(full in ENV_LONG[1:4] and not equals), value if equals else None
    for at, letter in enumerate(option[1:], 2):
        if letter in "SuCaP":   # the rest of the word is its value, or the next word
            rest = option[at:]
            return letter == "S", int(letter != "S" and not rest), rest or None
    return False, 0, None


def positional(args, value_options):
    """A program's plain words (its subcommands and operands), past options and their values."""
    found, i = [], 0
    while i < len(args):
        if args[i] in value_options:
            i += 2
            continue
        if not args[i].startswith("-"):
            found.append(args[i])
        i += 1
    return found


def last_value(args, shorts, longs):
    """The last value given with one of the options (curl, gh and wget use the last)."""
    value = None
    for i, arg in enumerate(args):
        following = args[i + 1] if i + 1 < len(args) else None
        if arg in shorts or arg in longs:
            value = following
        elif any(arg.startswith(long + "=") for long in longs):
            value = arg.split("=", 1)[1]
        elif arg.startswith("-") and not arg.startswith("--"):
            for short in shorts:   # in a cluster of letters (-sX POST, -XPOST, -X=POST)
                m = re.fullmatch(r"-[A-Za-z]*?" + re.escape(short[1:]) + r"(.*)", arg, re.DOTALL)
                if m:
                    value = m.group(1).lstrip("=") or following
    return value.strip().upper() if isinstance(value, str) else None


# --- Inner commands ---------------------------------------------------------------------------

def resolve(path, cwd):
    """A script path as the shell would find it: ~, $HOME and $PWD expanded, relative to cwd."""
    home, here = os.path.expanduser("~"), cwd or os.getcwd()
    path = os.path.expanduser(path)
    for name, value in (("HOME", home), ("PWD", here)):
        path = path.replace("${" + name + "}", value).replace("$" + name, value)
    return path if os.path.isabs(path) else os.path.join(here, path)


def read_file(path, cwd):
    """The text of a file the command runs, if it is a regular file now; None when it isn't there.
    Unreadable if it can't be read or is larger than FILE_LIMIT."""
    full = resolve(path, cwd)
    if not _mode.files or not os.path.isfile(full):
        return None
    try:
        with open(full, "rb") as f:
            data = f.read(FILE_LIMIT + 1)
    except OSError as error:
        raise ScriptUnreadable(path, "can't be read") from error
    if len(data) > FILE_LIMIT:
        raise ScriptUnreadable(path, f"is larger than {FILE_LIMIT // 1024} KB, too large to read")
    return data.decode("utf-8", "replace")


def files(paths, cwd):
    return [text for text in (read_file(path, cwd) for path in paths) if text is not None]


def short_group(word, following, noexec):
    """One group of a shell's short options (-euo pipefail, +n): (how many following words it takes as values,
    noexec after it, the flags it turns on). Each o or O takes the next word, in order; -o noexec and -n set
    noexec, and their + forms unset it."""
    on, taken, sets = word[0] == "-", 0, set()
    for flag in word[1:]:
        if flag in "oO":
            value = following[taken] if taken < len(following) else None
            taken += 1
            if flag == "o" and value == "noexec":
                noexec = on
        elif flag == "n":
            noexec = on
        elif on:
            sets.add(flag)
    return taken, noexec, sets


def shell_options(args):
    """How a shell's words read: (what it runs, the word, noexec). What it runs is "here" (a here-string), "command"
    (-c: the first word that isn't an option, wherever the c stood among them), "script" (the first word that isn't
    an option; after `--` or a lone `-`, the next word, even one that starts with -) or "stdin" (-s, a stdin path,
    or no script: its input is then its here-strings and files); the word is None where there is none. noexec is
    set by -n or -o noexec before it, and unset by +n or +o noexec. Each o or O in a group of short options takes
    the next word as its value, in order (-euo pipefail, -eO extglob)."""
    noexec = command = stdin = False
    i = 0
    while i < len(args):
        word = args[i]
        if word.startswith("<<<"):
            return "here", word[3:], noexec
        if word in ("-o", "+o") and args[i + 1:i + 2] == ["noexec"]:
            noexec, i = word == "-o", i + 2
            continue
        if word in SHELL_VALUE_OPTIONS:
            i += 2
            continue
        if word in ("--", "-"):
            rest = [w for w in args[i + 1:i + 2] if not w.startswith("<<<")]
            return ("command" if command else "stdin" if stdin or not rest else "script"), \
                (rest[0] if rest else None), noexec
        if word.startswith("--"):
            pass   # a long option (--norc, --login): it runs nothing
        elif word.startswith(("-", "+")):
            taken, noexec, sets = short_group(word, args[i + 1:], noexec)
            command, stdin, i = command or "c" in sets, stdin or "s" in sets, i + taken
        elif command:
            return "command", word, noexec
        elif word in STDIN_PATHS or stdin:
            return "stdin", None, noexec
        else:
            return "script", word, noexec
        i += 1
    return ("command" if command else "stdin"), None, noexec


def shell_inner(args, inputs, cwd):
    """What a shell runs: its -c text, its script file, its here-string or its input file (shell_options); nothing
    with noexec (-n, -o noexec): the shell reads the commands and runs none (POSIX sh, set -n), so `bash -n x.sh` is
    a syntax check, whatever x.sh would do."""
    kind, word, noexec = shell_options(args)
    if noexec:
        return []
    if kind in ("here", "command"):
        return [word] if word is not None else []
    if kind == "script":
        text = read_file(word, cwd)
        return [text] if text is not None else []
    return [w[3:] for w in args if w.startswith("<<<")] + files(inputs, cwd)   # its input: here-strings, files


def head_of(word, cwd):
    """The first bytes of a file run by its path, or None when it isn't one that can be read (or run)."""
    if "/" not in word or not os.path.isfile(resolve(word, cwd)):
        return None
    try:
        with open(resolve(word, cwd), "rb") as f:
            return f.read(FIRST_LINE)
    except OSError:
        return None


def script_by_path(word, cwd):
    """A text file run by its path (./deploy.sh): a script when its #! line names a shell, or when it
    has none (bash then runs it itself). Any other program run by its path (/usr/bin/git) isn't
    read beyond its first bytes."""
    head = head_of(word, cwd)
    if head is None:
        return None
    first = head.split(b"\n", 1)[0].decode("utf-8", "replace")
    if first.startswith("#!"):
        return read_file(word, cwd) if re.search(r"\b(?:" + "|".join(SHELLS) + r")\b", first) else None
    if b"\0" in head or not os.access(resolve(word, cwd), os.X_OK):
        return None   # a binary program, or a file that can't be run
    return read_file(word, cwd)


def piped_text(previous, previous_inputs, cwd):
    """What echo/printf print, or cat prints (its files, here-string or input), into a pipe."""
    name, args, _ = command_word(previous)
    plain = [a for a in args if not a.startswith(("-", "<<<"))]
    if name in ("echo", "printf"):
        text = " ".join(plain)
        return [text.replace("\\n", "\n") if name == "printf" or "-e" in args else text]
    if name == "cat":
        return [w[3:] for w in args if w.startswith("<<<")] + files(plain, cwd) + files(previous_inputs, cwd)
    return []


def find_exec(args):
    found = []
    for i, arg in enumerate(args):
        if arg in ("-exec", "-execdir", "-ok", "-okdir"):
            command = []
            for word in args[i + 1:]:
                if word in (";", "+"):
                    break
                if word != "{}":
                    command.append(word)
            if command:
                found.append(" ".join(shlex.quote(w) for w in command))
    return found


def git_runs(args):
    """The command lines git itself runs: for each submodule, in a bisect or a rebase, for each repository."""
    plain = [a for a in args if a not in ("--recursive", "--quiet", "-q")]
    quoted = " ".join
    for start in (["submodule", "foreach"], ["bisect", "run"]):
        at = next((i for i in range(len(plain)) if plain[i:i + 2] == start), None)
        if at is not None and plain[at + 2:]:
            rest = plain[at + 2:]
            return [rest[0] if len(rest) == 1 else quoted(shlex.quote(w) for w in rest)]
    found = []
    if "rebase" in args:
        for i, a in enumerate(args):
            if a in ("-x", "--exec") and i + 1 < len(args):
                found.append(args[i + 1])
            elif a.startswith("--exec="):
                found.append(a.partition("=")[2])
            elif a.startswith("-x") and len(a) > len("-x"):
                found.append(a[2:])
    if "for-each-repo" in args:
        rest = [a for a in args[args.index("for-each-repo") + 1:] if not a.startswith("--")]
        found.append("git " + quoted(shlex.quote(w) for w in rest))
    return found


def inner_texts(words, inputs, piped, cwd):
    """(texts run in the current shell, read in place; texts run in a new one, queued). piped is
    (the command piping into this one, its input files), or None."""
    name, args, _, program = locate(words)
    fed = piped_text(*piped, cwd) if piped else []
    if name in SHELLS:
        return [], shell_inner(args, inputs, cwd) + fed
    if name == "eval":
        return [" ".join(args)], []
    if name in ("source", "."):
        if args and args[0] not in STDIN_PATHS:
            text = read_file(args[0], cwd)
            return ([text] if text is not None else []), []
        return [w[3:] for w in args if w.startswith("<<<")] + files(inputs, cwd) + fed, []
    if name in ("find", "git"):
        return [], find_exec(args) if name == "find" else git_runs(args)
    text = script_by_path(program, cwd)
    return [], [text] if text is not None else []


def changed_directory(words, cwd):
    """The directory a `cd` moves to, for finding the scripts run after it."""
    name, args, _ = command_word(words)
    if name not in ("cd", "pushd") or not args or args[0].startswith("-") or SUB in args[0]:
        return cwd
    return os.path.normpath(resolve(args[0], cwd))


def with_assignments(text, assignments):
    """A shell's text, with the assignments made in front of the shell exported first."""
    if not assignments:
        return text
    exports = " ".join(shlex.quote(f"{k}={v}") for k, v in assignments.items())
    return f"export {exports}; {text}"


# --- The whole command line ---------------------------------------------------------------------

class Reader:
    def __init__(self, command, cwd):
        self.budget, self.seen, self.result, self.unreadable = Budget(command), {}, [], None   # seen: in order
        self.queue = deque([(command, cwd)])

    def read_all(self):
        try:
            while self.queue:
                text, cwd = self.queue.popleft()
                self.read(text, cwd, 0)
        except Unreadable as error:
            error.commands = list(self.result)
            raise
        if self.unreadable:
            self.unreadable.commands = list(self.result)
            raise self.unreadable
        return self.result

    def read(self, text, cwd, depth):
        if (text, cwd) in self.seen:   # each distinct text once
            return
        self.seen[text, cwd] = True
        self.budget.spend(text)
        text = in_this_way(text)
        outer, inner, _ = scan(text)
        if len(outer) > 2 * max(len(text), COMMAND_LIMIT):   # placeholders can grow a text: keep it bounded
            raise TooLarge
        self.queue.extend((t, cwd) for t in inner)
        previous = None
        for words, after, inputs in split(outer):
            self.result.append(words)
            here, queued = self.inside(words, inputs, previous, cwd)
            for other in ways_of(words)[1:]:
                self.result.append(other)
                queued = [*queued, *(text for texts in self.inside(other, inputs, previous, cwd) for text in texts)]
            for text_here in here:   # eval and source run in this shell: read them now, in order
                if depth < INLINE_DEPTH:
                    self.read(text_here, cwd, depth + 1)
                else:
                    self.queue.append((text_here, cwd))
            assignments = command_word(words)[2]
            self.queue.extend((with_assignments(t, assignments), cwd) for t in queued)
            cwd = changed_directory(words, cwd)
            previous = (words, inputs) if after in ("|", "|&") else None

    def inside(self, words, inputs, piped, cwd):
        """inner_texts; a script that can't be read is noted, and reading goes on."""
        try:
            return inner_texts(words, inputs, piped, cwd)
        except ScriptUnreadable as error:
            self.unreadable = self.unreadable or error
            return [], []


READ_KEPT = 8   # lines whose reading is kept: a hook judges one line, read by several checks
_read = {}


def simple_commands(command, cwd=None):
    """Every simple command the line runs, inner ones included; eval and source in place.
    Raises Unreadable (with the commands read so far) past a limit or on an unreadable script.
    A line is read once per process: every check of a stage asks for the same line, and a large script read
    again by each of them cost the stage several seconds. Each caller gets its own copy of the words."""
    if len(command) > COMMAND_LIMIT:
        raise TooLarge
    key = (command, cwd, *mode_now())
    if key not in _read:
        if len(_read) >= READ_KEPT:
            _read.clear()
        reader = Reader(command, cwd)
        try:
            _read[key] = (reader.read_all(), None, reader)
        except Unreadable as error:
            _read[key] = (getattr(error, "commands", []), error, reader)
    commands, error, _ = _read[key]
    copied = [list(words) for words in commands]
    if error is not None:
        error.commands = copied
        raise error
    return copied
