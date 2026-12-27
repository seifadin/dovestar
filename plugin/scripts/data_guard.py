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
`find` only with -delete or an -exec that runs more than a read-only command), or a relative word after a `cd` into it.
A `case` pattern such as `/*` is read as a path too: reading can't tell it from one safely (decision 0046). Where only
a pattern in a script the line runs could stand for the folder, the work owner is asked
(in_doubt). Paths are compared without regard to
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
The hooks' own entry (guard.sh, guard_engine.py) is never run by a command, whatever folder it is in: a stage run by
hand could record an answer the work owner never gave. A trial passes when a data
folder of its own stands directly in front of the very command that runs the stage; one set in another way is stopped
too, since something may take it away again, and the message names the form that passes. Not seen: a stage started by a
program this reader does not know to start others (setpriv, su), through words built while the line runs, or fed to a
shell from its file.
The plugin's own tool doesn't count on a line that sets or exports a PYTHON… variable. What it can't know: a path
built from variables the line doesn't name, names that come from a pipe, a here-document or a here-string, a quoted
value with a line break in it, a brace list, and what an interpreter does with text.
"""
import fnmatch
import itertools
import os
import re
from collections import Counter

from guard_context import PROTECTED
from shell_commands import (
    SHELLS,
    SUB,
    Unreadable,
    command_word,
    locate,
    simple_commands,
    texts_read,
    typed_only,
)

GLOB = re.compile(r"[*?\[\]{}]")
HOOK_ENTRIES = ("guard.sh", "guard_engine.py")   # what the host runs for each stage
DATA_VARIABLE = "CLAUDE_PLUGIN_DATA"
FED_ENTRY = re.compile(r"\bpython[\d.]*\b[^;&|\n]*<\s*[^\s;&|<>]*guard_engine\.py\b")   # its code on standard input
# A sed script that only prints, deletes from its output, counts or stops: addresses (a line, $, a pattern) and one of
# p, d, q or =. A $ in a pattern that a shell could have filled in is not read as one.
SED_ADDRESS = r"(?:\d+|\$|\+\d+|/(?:[^/\\$]|\\.|\$(?=/))*/)"
SED_STEP = rf"(?:{SED_ADDRESS}(?:,{SED_ADDRESS})?)?\s{{0,9}}!?\s{{0,9}}[pdq=]\s{{0,9}}"
SED_READS = re.compile(rf"^\s{{0,9}}{SED_STEP}(?:;\s{{0,9}}{SED_STEP})*$")
SED_OPTIONS = re.compile(r"^-[nErsuz]+$")
REDIRECT = re.compile(r"\d?>[>|]?(?!&)[ \t]*([^\s;&|<>()]+)")
# A stage of the hooks run by hand in a way the words of one command don't show: a module, a link, a pattern of names.
ENTRY_NAMED = re.compile(r"(?:(?<!\w)|^-[a-zA-Z]*m)guard_engine|(?<![\w-])guard\.sh")
OTHER_USERS = ("sudo", "su", "doas", "setpriv", "runuser")   # they start their command with other variables
REWRITES = ("xargs", "parallel")   # they put their input in place of a word of the command
CAN_RUN = re.compile(rf"^(?:{'|'.join(map(re.escape, sorted(SHELLS)))}"
                     r"|source|\.|python[\d.]*|pypy[\d.]*|uvx?|ln|cp|find)$")
# The hooks' entry run by a program's code: inside the program itself, or as a command it starts.
ENTRY_LOADED = re.compile(r"(?:^|[\n;:])\s{0,99}(?:import\s[^\n;#'\"()]{0,200}\bguard_engine\b|from\s+guard_engine\b)"
                          r"|(?:import_module|__import__)\(\s{0,9}['\"]guard_engine|run_(?:path|module)\([^)\n]*guard_engine|exec\(open\([^)\n]*guard_engine")
RUNS_TEXT = re.compile(r"(?<![.\w])(?:exec|eval)\s{0,9}\(|\btimeit\b")   # code that runs a text as code
ENTRY_STARTED = re.compile(r"(?:subprocess|os|sp)\.\w+\([^)\n]*(?:guard_engine|guard\.sh)")
OWN_TOOLS = ("plan_file.py", "guard_state.py")
MOVES = ("cd", "pushd", "popd")
LONGEST_WORD = 1024   # a longer word is text (code, a message), not a path
PYTHON_CODE_OPTION = re.compile(r"^-[A-Za-z]*[cm]")   # -c, -m, or a cluster holding one (python -Bc …)
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
VARIABLE = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")
EXPORTS = re.compile(r"(?:^|[;&|(\s])(?:export|(?:declare|typeset)\s+-[A-Za-z]*x"
                     r"|set\s+(?:-[A-Za-z]*a|-o\s+allexport))\b")
PYTHON_SET = re.compile(r"(?:^|[;&|(\s])(?:export\s+|declare\s+-x\s+)?PYTHON[A-Z_]*\+?=")


def fold(path):
    return os.path.normpath(path).casefold()


def strip_quotes(word):
    return word.strip("'\"")


LONGEST_PATH = 4096
_real = {"/": "/"}   # what each folder of a path leads to, kept for the process, which judges one call


def real_path(path):
    """os.path.realpath, which looks up every folder of a path on disk each time; here each is looked up once. A script
    that changes folder on every line would otherwise take a time that grows with the square of its length."""
    if os.sep != "/" or not path.startswith("/") or path.startswith("//") or "\0" in path or ".." in path.split("/"):
        return os.path.realpath(path)
    path = os.path.normpath(path)
    if len(path) > LONGEST_PATH:   # no disk knows a longer name: only what it can hold is looked up, and kept
        cut = path.rfind("/", 1, LONGEST_PATH)
        return real_path(path[:cut]) + path[cut:] if cut > 0 else path
    waiting, known = [], path
    while known not in _real:
        waiting.append(known)
        known = os.path.dirname(known)
    for folder in reversed(waiting):
        here = os.path.join(_real[os.path.dirname(folder)], os.path.basename(folder))
        _real[folder] = os.path.realpath(here) if os.path.islink(here) else here
    return _real[path]


class DataGuard:
    def __init__(self, data_dir, defaults, scripts_dir, default_folder, root_dir=None):
        self.defaults, self.judged, self.default_folder = defaults, {}, default_folder
        self.scripts = real_path(scripts_dir)
        self.plugin_root = os.environ.get("CLAUDE_PLUGIN_ROOT") or root_dir or os.path.dirname(self.scripts)
        self.data = os.path.normpath(data_dir)
        self.roots = {fold(self.data), fold(real_path(self.data))}
        self.roots |= {fold(real_path(os.path.join(self.data, n))) for n in PROTECTED}   # symlinked records
        names = {re.escape(self.data), re.escape(real_path(self.data)), r"\$\{?CLAUDE_PLUGIN_DATA\}?"}
        if default_folder:   # the folder is the default one: its shorthands name it too
            names |= {r"~/\.dovestar", r"\$\{?HOME\}?/\.dovestar"}
        self.pattern = re.compile("(?:" + "|".join(sorted(names)) + ")", re.IGNORECASE)
        self.kept = {fold(os.path.join(self.data, k)) for k in defaults.get("dataKeptByShell", [])}
        self.kept |= {fold(os.path.join(real_path(self.data), k)) for k in defaults.get("dataKeptByShell", [])}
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
            seen = {fold(path), fold(real_path(path))}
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
        if base != "find":
            return base in self.destroying
        for i, arg in enumerate(args):
            if arg in ("-exec", "-execdir", "-ok", "-okdir"):
                runs = list(itertools.takewhile(lambda a: a not in (";", "+"), args[i + 1:]))
                if not runs or not self.reads_only(os.path.basename(runs[0]), runs[1:]):
                    return True
        return "-delete" in args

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
            real = {fold(absolute), fold(real_path(absolute))}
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
            real = real_path(self.absolute(arg, here))
            return os.path.basename(real) in OWN_TOOLS and os.path.dirname(real).casefold() == self.scripts.casefold()
        return False

    def foreign_tool(self, program, args, here):
        """The real path of a plan_file.py or guard_state.py run from outside the scripts folder, or None."""
        if not os.path.basename(program or "").startswith("python"):
            return None
        arg = next((a for a in args if not a.startswith("-")), None)
        if not arg or any(PYTHON_CODE_OPTION.match(a) for a in args):
            return None
        real = real_path(self.absolute(arg, here))
        if os.path.basename(real) in OWN_TOOLS and os.path.dirname(real).casefold() != self.scripts.casefold():
            return real
        return None

    def reads_only(self, base, args):
        """A read-only command, or sed with only plain options and one script that writes nothing (its `$` is a line's
        address, not a variable)."""
        if base != "sed":
            return base in self.read_only
        script = next((i for i, a in enumerate(args) if not a.startswith("-")), None)
        return (script is not None and all(SED_OPTIONS.match(a) for a in args if a.startswith("-"))
                and bool(SED_READS.match(args[script])))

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
        """Keep the literal values the line sets (`f=…`, `export f=…`, `f+=…`), known variables written out in them; a
        built value is forgotten, and one that grows longer than a path can be."""
        pairs = list(assignments.items()) + [a.split("=", 1) for a in export_args if ASSIGNMENT.match(a)]
        for written, raw in pairs:
            name, own = written.rstrip("+"), strip_quotes(raw)
            value = self.substitute(own if name == written else f"${{{name}}}{own}", known)
            if self.built(value) or (len(value) > LONGEST_PATH and value != own):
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
        if not refs and not inside and (not program or base == "export"):
            return True   # sets a variable, whose value names nothing here: a later word that uses it is suspect itself
        if (not program and self.plain_assignment and not any(self.built(w) or self.set_twice(w) for w in words)
                and self.harmless_after(later, python_set)):
            return True   # only sets variables to literal values: writes nothing
        if (not python_set and self.own_tool(program, args, where, words)) or self.reads_only(base, args):
            return True
        return bool(refs and not inside and not suspect and all(self.keeps(w, where) for w in refs))

    @staticmethod
    def started(program, args):
        """The program file a command starts: itself, or the script (or module) an interpreter is given. None for a
        shell that only checks a script's syntax (-n)."""
        base = os.path.basename(program or "")
        shell = base in SHELLS or base in ("source", ".")
        if not shell and not base.startswith("python") and base not in ("uv", "uvx", "pypy3"):
            return program or ""
        rest = iter(args)
        for arg in rest:
            if shell and re.match(r"^-[A-Za-z]*n", arg):
                return None
            if base.startswith("python") and arg == "-m":
                return next(rest, "") + ".py"
            if arg in ("-o", "-O", "+o", "+O", "-W", "-X"):
                next(rest, None)
            elif not arg.startswith(("-", "+")) and arg != "run":
                return arg
        return ""

    @staticmethod
    def handed_folder(words):
        """The data folder written directly in front of the program a simple command runs, or "". Plain on purpose: one
        set earlier on the line, or with an option or another user's shell after it, is not counted, since something may
        take it away again (env -i, unset, a sub-shell). The advice the guard gives names the form that is."""
        if os.path.basename(words[0]) == "find":   # what -exec runs, by the same rule
            at = next((i for i, w in enumerate(words) if w in ("-exec", "-execdir")), len(words) - 1)
            words = words[at + 1:]
        _program, args, assignments, word = locate(words)
        front = words[:max(len(words) - len(args) - 1, 0)]
        if any(os.path.basename(w) in REWRITES for w in front):
            return ""
        if words[len(front):] != [word, *args]:   # env -S 'command': its words were put in place
            return ""
        last = max((i for i, w in enumerate(front) if w.startswith(DATA_VARIABLE + "=")), default=None)
        if last is None or assignments.get(DATA_VARIABLE) != front[last].partition("=")[2]:   # or an option's value
            return ""
        after = front[last + 1:]
        taken = any(w.startswith("-") or os.path.basename(w) in OTHER_USERS for w in after)
        return "" if taken else strip_quotes(front[last].partition("=")[2])

    def on_trial(self, folder, where):
        """Whether a data folder handed to a stage makes it a trial: one of its own, written out."""
        return (os.path.isabs(folder) and not self.built(folder) and not GLOB.search(folder)
                and not self.inside(self.absolute(folder, where)) and not self.holds(self.absolute(folder, where)))

    def runs_a_stage(self, step, folder):
        """Whether a simple command runs the hooks' own entry: a stage run by hand could record an answer the work owner
        never gave. A trial passes, with a data folder of its own directly in front of it; so does --registry."""
        _words, program, args, _base, where, _inside, _refs = step
        if "--registry" in args or os.path.basename(self.started(program, args) or "") not in HOOK_ENTRIES:
            return False
        return not self.on_trial(folder, where)

    def hides_a_stage(self, command, steps, folders):
        """Whether a line runs the prompt stage in a roundabout way: among the commands that can run or link a file (a
        shell, Python, uv, find -exec, ln, cp), one names the hooks' entry (as a module, a pattern of names, a file it
        links) and one names the stage. A data folder of its own for each that names the stage makes it a trial."""
        if "--registry" in command:
            return False
        can_run = [(s[0], s[4], folder) for s, folder in zip(steps, folders) if CAN_RUN.match(s[3] or "")
                   and (s[3] != "find" or {"-exec", "-execdir"} & set(s[0]))]
        def names_entry(word):   # by its name, or by a pattern of names that takes it in
            last = strip_quotes(word).split("/")[-1]
            return bool(ENTRY_NAMED.search(word)) or (last[:1] == "g" and bool(GLOB.search(last))
                                                      and any(fnmatch.fnmatch(e, last) for e in HOOK_ENTRIES))
        return any(names_entry(w) for words, _where, _folder in can_run for w in words if len(w) < LONGEST_WORD) \
            and any("prompt" in words and not self.on_trial(folder, where) for words, where, folder in can_run)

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

    def outright(self, word, here, base, args):
        """Whether a word that names the folder leaves no doubt: the target of a deletion, or a name with no pattern in
        it (the brackets of a[0]=… are none, nor are those of the folder the line runs in)."""
        return self.destroys(base, args) or any(
            text and not GLOB.search(self.expand(text, "")) and self.refers(text, here)
            for text in (word, word.partition("=")[2]))

    def in_doubt(self, command, cwd):
        """After judge found something: the texts of the scripts the line runs, when only they raise a doubt no reading
        can settle, else None. The line as typed is clean, everything was read, and a pattern in a script could stand
        for the folder, no more: nothing names it without one, runs in it, or gives it to a deletion."""
        texts = texts_read(command, cwd or None) if self.only_named and not self.fix else None
        if texts is None or any(self.pattern.search(text) for text in texts):
            return None
        with typed_only():
            typed = DataGuard(self.data, self.defaults, self.scripts, self.default_folder).judge(command, cwd)
        return texts if typed is None else None

    def judge(self, command, cwd):
        """The text of what is wrong with the command, or None. A line that can't be read and names the folder is
        wrong too: it can't be judged."""
        self.fix, self.repeated, self.plain_assignment, self.judged = None, set(), False, {}
        self.only_named = False   # whether what is wrong is no more than a pattern that could stand for the folder
        try:
            commands, unreadable = simple_commands(command, cwd or None), None
        except Unreadable as reason:
            commands, unreadable = reason.commands, reason
        here = os.path.normpath(cwd or os.getcwd())
        places, in_data, steps, folders, known = [here], self.inside(here), [], [], {}
        for raw in commands:   # first pass: where each command runs, and which of its words name the folder
            words = [self.substitute(w, known) for w in raw]
            program, args, assignments = command_word(words)
            base = os.path.basename(program or "")
            self.learn(known, assignments if not program else {}, args if base == "export" else [])
            folders.append(self.handed_folder(words) if words else "")
            ruins = self.destroys(base, args)
            steps.append((words, program, args, base, here, in_data, [w for w in words if self.refers(w, here, ruins)]))
            if base in MOVES:
                target = next((a for a in args if not a.startswith("-")), None)
                where = real_path(self.absolute(target, here)) if target and base != "popd" else None
                if where and not (GLOB.search(where) or "$" in where or SUB in where or "`" in where):
                    here = where
                    in_data = self.inside(here)
                    places.append(here)
        named = any(s[6] or s[5] for s in steps)
        python_set = bool(PYTHON_SET.search(command))
        counts = Counter(w.partition("=")[0].rstrip("+") for s in steps for w in s[0] if ASSIGNMENT.match(w))
        self.repeated = {n for n, c in counts.items() if c > 1}
        self.plain_assignment = not EXPORTS.search(command)
        ran = next((s for s, folder in zip(steps, folders) if self.runs_a_stage(s, folder)), None)
        if ran or FED_ENTRY.search(command) or self.hides_a_stage(command, steps, folders):
            self.fix = ("the host runs the hooks; to try one by hand, give it a data folder of its own in front of the "
                        f"very command that runs it (env {DATA_VARIABLE}=/tmp/... bash .../guard.sh <stage>), inside a "
                        "program too")
            shown = " ".join(ran[0]) if ran else command
            return f"`{shown[:80]}` runs a hook stage by hand, which could record an answer nobody gave"
        for i, step in enumerate(steps):
            if not self.allowed(step, named, python_set, (steps, i + 1)):
                self.only_named = not any(s[5] or any(self.outright(w, s[4], s[3], s[2]) for w in s[6]) for s in steps)
                return self.denied(step[0], step[1], step[2], step[4])
        for target in (self.substitute(strip_quotes(t), known) for t in REDIRECT.findall(command)):
            if named and self.built(target):
                return f"a redirect into {target[:80]}, a path built on a line that names the data folder"
            if any(self.refers(target, p) and not self.keeps(target, p) for p in places):
                return f"a redirect into {target[:80]} names the data folder"
        if unreadable is not None and self.pattern.search(command):
            return f"a command naming the data folder can't be read ({unreadable}), so it can't be judged"
        return None
