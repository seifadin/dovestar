"""Dovestar data guard: whether a shell command touches the plugin's data folder, where the guards keep their own
records (the plans, the state files, the integrity file). A command that names the folder is allowed only when
each of its simple commands is one of

  - the plugin's own plan_file.py or guard_state.py, run by a path whose real path is inside the scripts folder;
  - a read-only command (defaults' readOnlyCommands) that redirects nothing into the folder;
  - `cd`, `pushd`, `popd`;
  - any command whose every reference to the folder is a path named literally, with no glob or variable left in
    it, inside one of defaults' dataKeptByShell (the open-points list and errors.log, which a person keeps by
    shell).

A reference is the folder's path, `$CLAUDE_PLUGIN_DATA` or `${CLAUDE_PLUGIN_DATA}`, `~/.dovestar` when that is
the folder, a word that resolves into it (symlinks, `..`, a glob that can select it, the part after an `=`), a
path to a folder that holds it given to a command that can delete or move it (defaults' parentDestroyingCommands;
`find` only with -delete or -exec), or a relative word after a `cd` into it. Paths are compared without regard to
case (a case-insensitive disk). A line that names the folder also makes suspect the commands whose words are
built (`$`, a substitution; a glob is judged by what it can select), and makes `xargs` and `parallel` suspect
(what they run comes from a pipe).
A variable set earlier on the line to a literal value (`f=…`, `export f=…`) is read as that value, in words and
in redirect targets. The words an output command prints (defaults' textCommands: echo, printf) are text, not
paths, so quotes, brackets or backticks in them make nothing suspect; where they write is judged by the redirect.
A step that only sets variables to literal values (`f=…`, with no command after it) writes nothing, so it is not
judged, but only when every later step on the line is the plugin's own tool or another such assignment (a variable
the shell already exports, like HOME, TMPDIR or LESSOPEN, reaches any later program, even a read-only one; `cd`,
`.`, `source` and `eval` read variables too), the line exports nothing (`export`, `declare -x`, `set -a`), and each
of those variables is set once (redirects are judged with each variable's last value). Variables kept from one shell
call to the next are out of its sight. A plan_file.py or guard_state.py run from any other folder (an old copy, a
path from before the plugin was reinstalled) is named as such, with the folder expected.
The plugin's own tool doesn't count on a line that sets or exports a PYTHON… variable. What it can't know: a path
built from variables the line doesn't name, a loop that reads names from a pipe, and what an interpreter does with
text.
"""
import fnmatch
import itertools
import os
import re
from collections import Counter

from guard_context import PROTECTED
from shell_commands import SUB, Unreadable, command_word, simple_commands

GLOB = re.compile(r"[*?\[\]{}]")
REDIRECT = re.compile(r"\d?>[>|]?(?!&)[ \t]*([^\s;&|<>()]+)")
OWN_TOOLS = ("plan_file.py", "guard_state.py")
MOVES = ("cd", "pushd", "popd")
LONGEST_WORD = 1024   # a longer word is text (code, a message), not a path
PYTHON_CODE_OPTION = re.compile(r"^-[A-Za-z]*[cm]")   # -c, -m, or a cluster holding one (python -Bc …)
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
VARIABLE = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")
EXPORTS = re.compile(r"(?:^|[;&|(\s])(?:export|(?:declare|typeset)\s+-[A-Za-z]*x"
                     r"|set\s+(?:-[A-Za-z]*a|-o\s+allexport))\b")
PYTHON_SET = re.compile(r"(?:^|[;&|(\s])(?:export\s+|declare\s+-x\s+)?PYTHON[A-Z_]*=")


def fold(path):
    return os.path.normpath(path).casefold()


def strip_quotes(word):
    return word.strip("'\"")


class DataGuard:
    def __init__(self, data_dir, defaults, scripts_dir, default_folder, root_dir=None):
        self.defaults, self.judged = defaults, {}
        self.scripts = os.path.realpath(scripts_dir)
        self.plugin_root = os.environ.get("CLAUDE_PLUGIN_ROOT") or root_dir or os.path.dirname(self.scripts)
        self.data = os.path.normpath(data_dir)
        self.roots = {fold(self.data), fold(os.path.realpath(self.data))}
        self.roots |= {fold(os.path.realpath(os.path.join(self.data, n))) for n in PROTECTED}   # symlinked records
        names = {re.escape(self.data), re.escape(os.path.realpath(self.data)), r"\$\{?CLAUDE_PLUGIN_DATA\}?"}
        if default_folder:   # the folder is the default one: its shorthands name it too
            names |= {r"~/\.dovestar", r"\$\{?HOME\}?/\.dovestar"}
        self.pattern = re.compile("(?:" + "|".join(sorted(names)) + ")", re.IGNORECASE)
        self.kept = {fold(os.path.join(self.data, k)) for k in defaults.get("dataKeptByShell", [])}
        self.kept |= {fold(os.path.join(os.path.realpath(self.data), k)) for k in defaults.get("dataKeptByShell", [])}
        self.read_only = set(defaults.get("readOnlyCommands", []))
        self.destroying = set(defaults.get("parentDestroyingCommands", []))
        self.fed = set(defaults.get("pipeFedCommands", []))
        self.text = set(defaults.get("textCommands", []))

    # ----- paths
    def expand(self, text, here):
        text = re.sub(r"\$\{?CLAUDE_PLUGIN_DATA\}?", lambda _m: self.data, text)
        text = re.sub(r"\$\{?CLAUDE_PLUGIN_ROOT\}?", lambda _m: self.plugin_root, text)
        text = re.sub(r"\$\{?PWD\}?", lambda _m: here, text)
        text = re.sub(r"\$\{?HOME\}?", lambda _m: os.path.expanduser("~"), text)
        return os.path.expanduser(text) if text.startswith("~") else text

    def absolute(self, text, here):
        expanded = self.expand(text, here)
        return expanded if os.path.isabs(expanded) else os.path.join(here, expanded)

    def inside(self, path, roots=None):
        """Whether a path (as written, and with its symlinks followed) is a root or inside one."""
        roots = roots or self.roots
        try:
            seen = {fold(path), fold(os.path.realpath(path))}
        except (ValueError, OSError):
            return False
        return any(p == r or p.startswith(r + os.sep) for p in seen for r in roots)

    def glob_hits(self, pattern):
        """Whether a glob can select the folder, something inside it, or a folder that holds it."""
        segments = [s for s in fold(pattern).split(os.sep) if s]
        before = []
        for segment in segments:
            if GLOB.search(segment):
                break
            before.append(segment)
        if before and self.inside(os.sep + os.sep.join(before)):
            return True
        for root in self.roots:
            parts = [s for s in root.split(os.sep) if s]
            if all(fnmatch.fnmatchcase(p, s) for p, s in zip(parts, segments)):
                return True
        return False

    def destroys(self, base, args):
        """Whether a command can delete or move a folder that holds the data folder."""
        if base == "find":
            return any(a in ("-delete", "-exec", "-execdir", "-ok", "-okdir") for a in args)
        return base in self.destroying

    def refers(self, word, here, destroys=False):
        """Whether one word names the folder, in any of the ways listed above. A long script repeats the same
        words many times: each (word, place) is judged once per line."""
        key = (word, here, destroys)
        if key not in self.judged:
            self.judged[key] = self.refers_now(word, here, destroys)
        return self.judged[key]

    def refers_now(self, word, here, destroys):
        if len(word) > LONGEST_WORD:
            return bool(self.pattern.search(word))
        for text in (word, word.partition("=")[2]):
            if not text:
                continue
            if self.pattern.search(text):
                return True
            path = self.absolute(text, here)
            if GLOB.search(path):
                if self.glob_hits(path):
                    return True
            elif self.inside(path) or (destroys and self.holds(path)):
                return True
        return False

    def keeps(self, word, here):
        """Whether a reference is a path named literally inside a place the shell may keep (no glob, no variable)."""
        text = word.partition("=")[2] if "=" in word and not os.path.isabs(word) else word
        absolute = self.absolute(text, here)
        if GLOB.search(absolute) or "$" in absolute or "`" in absolute or SUB in absolute or "~" in absolute:
            return False
        try:
            real = {fold(absolute), fold(os.path.realpath(absolute))}
        except (ValueError, OSError):
            return False
        return all(any(p == k or p.startswith(k + os.sep) for k in self.kept) for p in real)

    # ----- commands
    def own_tool(self, program, args, here, words=()):
        if not os.path.basename(program or "").startswith("python"):
            return False
        if any(ASSIGNMENT.match(w) for w in words[:words.index(program)] if program in words) or "env" in words[:1]:
            return False   # PYTHONPATH=… or env …: the interpreter could load other code first
        for arg in args:
            if PYTHON_CODE_OPTION.match(arg):
                return False
            if arg.startswith("-"):
                continue
            real = os.path.realpath(self.absolute(arg, here))
            return os.path.basename(real) in OWN_TOOLS and os.path.dirname(real).casefold() == self.scripts.casefold()
        return False

    def foreign_tool(self, program, args, here):
        """The real path of a plan_file.py or guard_state.py run from outside the scripts folder, or None."""
        if not os.path.basename(program or "").startswith("python"):
            return None
        arg = next((a for a in args if not a.startswith("-")), None)
        if not arg or any(PYTHON_CODE_OPTION.match(a) for a in args):
            return None
        real = os.path.realpath(self.absolute(arg, here))
        if os.path.basename(real) in OWN_TOOLS and os.path.dirname(real).casefold() != self.scripts.casefold():
            return real
        return None

    def reads_only(self, base, _args):
        return base in self.read_only

    def holds(self, path):
        """Whether a path is a folder that holds the data folder (deleting or moving it takes the records too)."""
        folded = fold(path).rstrip(os.sep) + os.sep
        return any(root.startswith(folded) for root in self.roots)

    @staticmethod
    def substitute(word, known):
        """A word with the variables set earlier on the line to a literal value read as that value."""
        if not known or "$" not in word:
            return word
        return VARIABLE.sub(lambda m: known.get(m.group(1) or m.group(2), m.group(0)), word)

    def learn(self, known, assignments, export_args):
        """Keep the literal values the line sets (`f=…`, `export f=…`); a built value is forgotten."""
        pairs = list(assignments.items()) + [a.split("=", 1) for a in export_args if ASSIGNMENT.match(a)]
        for name, raw in pairs:
            value = strip_quotes(raw)
            if self.built(value):
                known.pop(name, None)
            else:
                known[name] = value

    @staticmethod
    def built(word):
        return SUB in word or "$" in word or "`" in word   # a glob is judged by what it can select (refers)

    def harmless_after(self, later, python_set):
        """Whether every step after an assignment only runs the plugin's own tool or assigns again (later: the
        line's steps and the index of the first one after it, so that a long line isn't copied per step)."""
        steps, start = later
        for words, program, args, base, where, _inside, _refs in itertools.islice(steps, start, None):
            if base in MOVES or base in (".", "source", "eval"):
                return False
            if program and (python_set or not self.own_tool(program, args, where, words)):
                return False
        return True

    def allowed(self, step, named, python_set, later=((), 0)):
        """Whether one simple command of a line may run (the rules in the module's note)."""
        words, program, args, base, where, inside, refs = step
        fed = base in self.fed or any(os.path.basename(w) in self.fed for w in words if w != program)
        judged = words if base not in self.text else [w for w in words if w not in args]
        suspect = named and (any(self.built(w) for w in judged) or fed)
        if base in MOVES or not (refs or inside or suspect):
            return True
        if (not program and self.plain_assignment and not any(self.built(w) or self.set_twice(w) for w in words)
                and self.harmless_after(later, python_set)):
            return True   # only sets variables to literal values: writes nothing
        if (not python_set and self.own_tool(program, args, where, words)) or self.reads_only(base, args):
            return True
        return bool(refs and not inside and not suspect and all(self.keeps(w, where) for w in refs))

    def set_twice(self, word):
        return word.partition("=")[0] in self.repeated

    def denied(self, words, program, args, where):
        """The finding for a simple command that may not run; a plugin tool from another folder is named as such."""
        foreign = self.foreign_tool(program, args, where)
        if not foreign:
            return f"`{' '.join(words)[:80]}` names the data folder"
        name = os.path.basename(foreign)
        self.fix = (f"run {name} by its path in the plugin's scripts folder, {self.scripts} (a chat started before "
                    "the plugin was reinstalled can still name the old folder)")
        return (f"`{' '.join(words)[:80]}` names the data folder: {foreign} is not the plugin's own {name}, which is "
                f"in {self.scripts}")

    def judge(self, command, cwd):
        """The text of what is wrong with the command, or None. A line that can't be read and names the folder is
        wrong too: it can't be judged."""
        self.fix, self.repeated, self.plain_assignment, self.judged = None, set(), False, {}
        try:
            commands, unreadable = simple_commands(command, cwd or None), None
        except Unreadable as reason:
            commands, unreadable = reason.commands, reason
        here = os.path.normpath(cwd or os.getcwd())
        places, in_data, steps, known = [here], self.inside(here), [], {}
        for raw in commands:   # first pass: where each command runs, and which of its words name the folder
            words = [self.substitute(w, known) for w in raw]
            program, args, assignments = command_word(words)
            base = os.path.basename(program or "")
            self.learn(known, assignments if not program else {}, args if base == "export" else [])
            ruins = self.destroys(base, args)
            steps.append((words, program, args, base, here, in_data, [w for w in words if self.refers(w, here, ruins)]))
            if base in MOVES:
                target = next((a for a in args if not a.startswith("-")), None)
                where = os.path.realpath(self.absolute(target, here)) if target and base != "popd" else None
                if where and not (GLOB.search(where) or "$" in where or SUB in where or "`" in where):
                    here = where
                    in_data = self.inside(here)
                    places.append(here)
        named = any(s[6] or s[5] for s in steps)
        python_set = bool(PYTHON_SET.search(command))
        counts = Counter(w.partition("=")[0] for s in steps for w in s[0] if ASSIGNMENT.match(w))
        self.repeated = {n for n, c in counts.items() if c > 1}
        self.plain_assignment = not EXPORTS.search(command)
        for i, step in enumerate(steps):
            if not self.allowed(step, named, python_set, (steps, i + 1)):
                return self.denied(step[0], step[1], step[2], step[4])
        for target in (self.substitute(strip_quotes(t), known) for t in REDIRECT.findall(command)):
            if named and self.built(target):
                return f"a redirect into {target[:80]}, a path built on a line that names the data folder"
            if any(self.refers(target, p) and not self.keeps(target, p) for p in places):
                return f"a redirect into {target[:80]} names the data folder"
        if unreadable is not None and self.pattern.search(command):
            return f"a command naming the data folder can't be read ({unreadable}), so it can't be judged"
        return None
