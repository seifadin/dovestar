"""The commands a program's own code starts, for the release guard and the data folder guard (decision 0039).

codes() finds the code a command line gives an interpreter: inline (`python3 -c`, `node -e`), in a here-document or a
here-string, piped from echo, printf or cat, or in a script file that exists now. started() finds, in that code, the
calls that start a process and whose command is written out (`subprocess.run(["git", "push"])`, `execSync("git push")`,
`system "git push"`), as command lines the guards judge like any other. Python is read by its own parser; the other
languages by a reader that knows strings and comments, so a text that only mentions a command is not a call.

What it does not see, and what stands behind it: a command put together from variables, a call made through another
library or a wrapper of the program's own, a push without git (libgit2), a module started with -m, a program over
FILE_LIMIT, a script made by the line that runs it, a file the script loads, and a test runner's files (node --test),
which start commands in worlds of their own. A push from any of them still meets git's own setting
(checks/session_start.py, pushes_turned_off), a change to the project is seen after the batch (checks/tool_batch.py),
and Claude Code's sandbox, where it is on, limits what any of them reaches."""
import ast
import contextlib
import functools
import re
import shlex
import warnings
from typing import NamedTuple

from shell_commands import (
    FILE_LIMIT,
    ScriptUnreadable,
    TooLarge,
    Unreadable,
    changed_directory,
    head_of,
    in_this_way,
    inner_texts,
    locate,
    mode_now,
    piped_text,
    positional,
    resolve,
    scan,
    simple_commands,
    split,
    takes_value,
    ways_of,
)

PYTHON, OTHER = "python", "other"
INTERPRETER = re.compile(r"^(?:(?P<python>python|pythonw|pypy|ipython|py)[\d.]*|(?P<other>node|nodejs|deno|bun|perl"
                         r"|ruby|php|tsx|ts-node|osascript|[gmn]?awk)[\d.]*)$")
CODE_FILE = re.compile(r"\.(?:(?P<python>pyw?)|(?P<other>[cm]?[jt]sx?|pl|rb|php))$")
STARTERS = {"uv", "poetry", "pipenv", "pdm", "hatch", "rye", "npx", "bunx", "pnpm", "yarn", "npm"}   # run a program
# The options that give code, and those that take the next word, by family. Perl's and Ruby's may stand in a cluster
# (-ne), where a letter that takes the rest of it (-MModule) ends the search.
CODE_OPTION = {PYTHON: re.compile(r"^-[bBdEhiIOPqsSuvx]*c(.*)$", re.DOTALL),
               "node": re.compile(r"^(?:-e|-p|-pe|--eval|--print)(?:=(.*))?$", re.DOTALL),
               "perl": re.compile(r"^-[acfgilnpsStTuUwWX0-9]*[eE](.*)$", re.DOTALL),
               "ruby": re.compile(r"^-[acdhlnpsSuvwWy0-9]*e(.*)$", re.DOTALL),
               "osascript": re.compile(r"^-e(.*)$", re.DOTALL),
               "php": re.compile(r"^-[nq]*r(.*)$", re.DOTALL)}
VALUE_OPTIONS = {PYTHON: {"-W", "-X", "--check-hash-based-pycs"}, "perl": {"-I"}, "ruby": {"-I", "-r", "-C"},
                 "node": {"-r", "--require", "--import", "--loader", "--experimental-loader", "-C", "--conditions",
                          "--env-file", "--preload", "--input-type", "--title", "--stack-size"},
                 "php": {"-d", "-c", "-z", "-B", "-R", "-F", "-E", "-S", "-t"}, "osascript": {"-l", "-s"},
                 "awk": {"-F", "-v", "-f"}}
FAMILY = {"gawk": "awk", "mawk": "awk", "nawk": "awk", "nodejs": "node", "deno": "node", "bun": "node", "tsx": "node",
          "ts-node": "node"}
RUNS_BACKTICKS = {"perl", "ruby", "php"}   # elsewhere a backtick opens a text; JavaScript runs one after $ (zx, Bun)
BY_ENDING = {"pl": "perl", "rb": "ruby", "php": "php"}
TESTS = {"--test"}   # a test runner's files start commands in worlds of their own (node --test)
UNKNOWN = "x"        # stands for a word the code works out
CAN_START = re.compile(r"subprocess|system|popen|spawn|exec|eval|getoutput|\bcommands\b")   # else it isn't parsed
RUNS_MODULE = {"runpy", "pdb", "cProfile", "profile", "trace"}   # python -m of these runs the script after it
SHELL_CALLS = {"system", "popen", "getoutput", "getstatusoutput", "create_subprocess_shell"}
LIST_CALLS = {"run", "call", "check_call", "check_output", "Popen", "create_subprocess_exec"}
WORD_CALLS = re.compile(r"^(?:exec[lv]p?e?|spawn[lv]p?e?|posix_spawnp?)$")
# Outside Python: the calls that start a process. A receiver longer than that is no name.
STARTS = re.compile(r"(?<![\w$.])(?:(?P<receiver>[\w$.\])]{0,80}[\w$\])])\s*\??\.\s*)?"
                    r"(?P<name>exec|execSync|execFile|execFileSync|spawn"
                    r"|spawnSync|fork|execa|execaSync|execaCommand|execaCommandSync|system|shell_exec|passthru"
                    r"|proc_open|popen|popen2e?|popen3|capture2e?|capture3|Command|sh|check_call|check_output|call|run|Popen"
                    r"|getoutput|getstatusoutput)\s*(?P<open>\()?\s*(?=[\[\"'`])")
UNPARSED = "unparsed python"   # a Python program this Python can't parse (an older or newer one), read like the others
ONLY_THERE = {"check_call", "check_output", "call", "run", "Popen", "getoutput", "getstatusoutput"}
DOUBLE, SINGLE_OR_BACKTICK = r"\"(?:\\.|[^\"\\\n])*\"", r"'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`"
STRING = f"{DOUBLE}|{SINGLE_OR_BACKTICK}"
RUBY_STRING = r"\"(?:\\.|#\{[^{}]*\}|[^\"\\\n])*\"|" + SINGLE_OR_BACKTICK
SLASHES = r"//[^\n]*|/\*.*?(?:\*/|\Z)"
HASH = r"(?:(?<=\s)|^)\#[^\n]*"
# A pattern between slashes, where an operand can stand (after one of these, a / divides nothing).
PATTERN = (r"(?:^|(?<=[(,=:\[!&|?{};+\-*%<>~^\n])|(?<=\breturn)|(?<=\bcase))[ \t]*"
           r"/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n]){0,200}\]|[^/\\\[\n]){1,300}/[a-z]*")
LEAVES_OUT = {"node": f"(?P<kept>{STRING})|{SLASHES}|{PATTERN}", "php": f"(?P<kept>{STRING})|{SLASHES}|{HASH}",
              "ruby": f"(?P<kept>{RUBY_STRING})|{HASH}|{PATTERN}", "perl": f"(?P<kept>{STRING})|{HASH}|{PATTERN}",
              "awk": f"(?P<kept>{STRING})|{HASH}|{PATTERN}", UNPARSED: f"(?P<kept>{STRING})|{HASH}"}
LEAVES_OUT = {family: re.compile(p, re.DOTALL | re.MULTILINE) for family, p in LEAVES_OUT.items()}
# Perl's and Ruby's other ways to write a string: qx(…) and %x(…) run it, q(…) and qq(…) are one, %w(…) is a list.
CLOSES = r"(?:\((?P<a>[^()]*)\)|\[(?P<b>[^\[\]]*)\]|\{(?P<c>[^{}]*)\}|(?P<d>[|/!])(?P<e>[^|/!]*)(?P=d))"
OTHER_STRINGS = {"perl": re.compile(rf"(?<![\w$@%&])(?P<how>q[xq]?)\s*{CLOSES}"),
                 "ruby": re.compile(rf"%(?P<how>[xwWqQ])\s*{CLOSES}")}
# JavaScript: the names a program gives the module and its functions.
CHILD = r"""['"](?:node:)?child_process['"]"""
MODULE_NAME = re.compile(rf"(?:import\s+(?:\*\s*as\s+)?([\w$]{{1,60}})\s+from\s*{CHILD}"
                         rf"|(?<![\w$])([\w$]{{1,60}})\s*=\s*(?:await\s+)?(?:require|import)\(\s*{CHILD}\s*\)(?!\s*\.))")
FUNCTION_NAME = re.compile(rf"(?<![\w$])([\w$]{{1,60}})\s*=\s*require\(\s*{CHILD}\s*\)\s*\.\s*(?:exec|spawn)\w*"
                           r"|(?:exec|spawn)(?:File)?(?:Sync)?\s*(?::|\bas\b)\s*([\w$]{1,60})"
                           r"|(?<![\w$])([\w$]{1,60})\s*=\s*(?:[\w$]{1,60}\.)?promisify\(\s*(?:[\w$]{1,60}\.)?(?:exec|spawn)\w*\s*\)")
# A function of the program's own that hands its first word to one: const run = (cmd) => execSync(cmd).
OWN_FUNCTION = re.compile(r"(?:function\s+|(?:const|let|var)\s+)([\w$]{1,60})\s*(?:=\s*(?:async\s*)?(?:function\s*)?)?"
                          r"\(?\s*([\w$]{1,60})[^{};]{0,80}?(?:=>|\{)[^}]{0,300}?(?:exec|spawn)\w*\(\s*\2\b")
NEEDS_CHILD = re.compile(r"child_process|execa|shelljs|\bzx\b|\bBun\b|\bDeno\b")
RUNS_EXEC = re.compile(r"^(?:Kernel|Process|Open3|Deno|Bun|shell|shelljs|.*\))$")   # whose .exec starts a process
OPTIONS_ARGS = re.compile(r"\{[^{}\[\]]*?\bargs\s*:\s*(?=\[)")
SPACED = {"system", "exec", "spawn"}   # Perl and Ruby call them without brackets
CALLS_LIMIT = 5000      # calls judged of one program
FIRST_LINE = 200
STARTING = {"subprocess", "os", "asyncio", "pty", "commands"}   # Python's modules that start processes
NESTED = 3              # programs started by programs, this deep


class Code(NamedTuple):
    family: str   # python, node, perl, ruby, php or osascript
    text: str
    where: str   # how a message names it


def interpreter(name):
    """The family of an interpreter's name, or None."""
    found = INTERPRETER.match(name)
    if not found:
        return None
    base = found.group("other")
    return FAMILY.get(base, base) if base else PYTHON


def file_family(path, text):
    """The family of a script: its first line's interpreter, else its name's ending; None for neither."""
    first = text[:FIRST_LINE].split("\n", 1)[0]
    if first.startswith("#!"):
        words = re.split(r"[\s/]+", first)
        found = next((f for f in map(interpreter, reversed(words)) if f), None)
        return found or (PYTHON if {"uv", "uvx", "pipx"} & set(words) else None)
    ending = CODE_FILE.search(path)
    return None if not ending else PYTHON if ending.group("python") else BY_ENDING.get(ending.group("other"), "node")


def program_text(path, cwd):
    """The text of a program's file; None when it isn't there, can't be read or is over FILE_LIMIT (a bundle, which
    nobody wrote for this line: stopping it would stop ordinary work)."""
    try:
        with open(resolve(path, cwd), "rb") as f:
            data = f.read(FILE_LIMIT + 1)
    except (OSError, ValueError):
        return None
    return None if len(data) > FILE_LIMIT else data.decode("utf-8-sig", "replace")


def options_of(name, args):
    """(inline codes, the script or None, whether it reads its input) of an interpreter's words."""
    family = interpreter(name)
    if family == "awk":
        return options_of_awk(args)
    pattern, values, found, i = CODE_OPTION.get(family), VALUE_OPTIONS[family], [], 0
    if name in ("deno", "bun") and args[:1] in (["eval"], ["test"]):   # deno eval "code"; a test runner's files
        args = ["-e", *args[1:2]] if args[0] == "eval" else ["--test"]
    elif name in ("deno", "bun") and args[:1] == ["run"]:
        i = 1
    while i < len(args):
        word = args[i]
        given = pattern.match(word) if pattern else None
        if given:
            attached = given.group(1)
            found.append(attached or "".join(args[i + 1:i + 2]))
            if family == PYTHON:   # what follows is the program's own
                return found, None, False
            i += 1 if attached else 2
        elif family == PYTHON and word == "-m" and RUNS_MODULE & set(args[i + 1:i + 2]):
            i += 2
        elif word in TESTS or word == "-" or (family == PYTHON and word.startswith("-m")):
            return found, None, word == "-"
        elif word.startswith("<<<"):
            return [*found, word[3:]], None, False
        elif takes_value(word, values):
            i += 2
        elif word.startswith("-"):
            i += 1
        else:
            return found, None if found else word, False
    return found, None, not found


def options_of_awk(args):
    """awk's first plain word is the program, unless -f names a file that holds it."""
    if "-f" in args[:-1]:
        return [], args[args.index("-f") + 1], False
    return positional(args, VALUE_OPTIONS["awk"])[:1], None, False


def names_of(script, family):
    """The files a script's name may stand for: node looks for push.js when told push."""
    if family != "node" or CODE_FILE.search(script):
        return [script]
    return [script, *(script + end for end in (".js", ".mjs", ".cjs", ".ts", "/index.js"))]


def fed_program(text):
    """The family of the program that a command, or the first one after a pipe, feeds its input to; None for none."""
    try:
        words = split(scan(text)[0])[-1][0]
    except (Unreadable, IndexError):
        return None
    for name, args in map(program_of, ways_of(words)):
        family = interpreter(name)
        if family:
            inline, script, reads = options_of(name, args)
            if reads and not inline and not script:
                return family
    return None


def of_document(before, rest, body):
    """The code of a here-document fed to an interpreter: straight, or through cat (cat <<E | python3)."""
    family = fed_program(before)
    if not family and before.split()[:1] == ["cat"] and "|" in rest:
        family = fed_program(re.split(r"\|&?", rest)[1])
    return [Code(family, body, "the program in the here-document")] if family else []


def program_of(words):
    """(name, arguments) of the program a command really runs, past a runner (uv run python x.py, npx tsx x.ts)."""
    name, args, _, _ = locate(words)
    if name in STARTERS:
        for i, word in enumerate(args):
            if interpreter(word.rsplit("/", 1)[-1]):
                return word.rsplit("/", 1)[-1], args[i + 1:]
            if name in ("uv", "npx", "bunx") and CODE_FILE.search(word):
                return "python3" if CODE_FILE.search(word).group("python") else "node", args[i:]
    return name, args


def codes(command, cwd):
    """Every program text the line gives an interpreter, in the texts its shells and substitutions run too."""
    return codes_once(command, cwd, mode_now())


@functools.cache   # as scan: the release guard and the data folder guard ask about the same lines
def codes_once(command, cwd, _mode):
    found, texts, seen = [], [(command, cwd)], set()
    while texts:
        here = texts.pop()
        if here in seen or len(seen) > CALLS_LIMIT:
            continue
        seen.add(here)
        text, folder = here
        outer, inner, documents = scan(in_this_way(text))
        found += [c for document in documents for c in of_document(*document)]
        texts += [(t, folder) for t in inner]
        previous = None
        for words, after, inputs in split(outer):
            for reading in ways_of(words):
                found += of_command(reading, inputs, previous, folder)
                now, queued = inner_texts(reading, inputs, previous, folder)
                texts += [(t, folder) for t in now + queued]
            folder = changed_directory(words, folder)
            previous = (words, inputs) if after in ("|", "|&") else None
    return tuple(found)


def of_command(words, inputs, piped, cwd):
    name, args = program_of(words)
    family = interpreter(name)
    if family:
        inline, script, reads = options_of(name, args)
        found = [Code(family, text, "the program on the command line") for text in inline if text]
        if script:
            text = next((x for x in (program_text(p, cwd) for p in names_of(script, family)) if x), None)
            found += [Code(family, text, script)] if text else []
        elif reads:
            fed = piped_text(*piped, cwd) if piped else []
            fed += [t for t in (program_text(p, cwd) for p in inputs) if t]
            found += [Code(family, text, "the program piped in") for text in fed]
        return found
    path = locate(words)[3]
    if words[:1] and words[0] in ("npx", "bunx") and "/" not in path:   # a package's own program
        path = f"./node_modules/.bin/{path}"
    if (head_of(path, cwd) or b"").startswith(b"#!"):   # a script run by its own path
        text = program_text(path, cwd)
        family = file_family(path, text) if text else None
        return [Code(family, text, path)] if family else []
    return []


@functools.cache   # as scan
def started(code):
    """The command lines a program's text starts, as one shell line each (words quoted), the command written out."""
    if code.family == PYTHON:
        if not CAN_START.search(code.text):
            return []
        try:
            with warnings.catch_warnings():   # what Python says about the program's own text is not the guard's to say
                warnings.simplefilter("ignore")
                tree = ast.parse(code.text)
            return python_calls(tree)[:CALLS_LIMIT]
        except (SyntaxError, ValueError, RecursionError, MemoryError):   # another Python may run it
            return other_calls(code.text, UNPARSED)[:CALLS_LIMIT]
    return other_calls(code.text, code.family)[:CALLS_LIMIT]


def lines_started(command, cwd):
    """[(where, command line)] of everything the programs on a line start, programs started by them included. Raises
    Unreadable where the shell reader does (a line it refuses as too large is not read again here)."""
    simple_commands(command, cwd)   # kept from the caller's own reading
    found, waiting, seen = [], [(command, None, 0)], set()
    while waiting:
        line, where, depth = waiting.pop()
        if line in seen or depth > NESTED:
            continue
        seen.add(line)
        try:
            found_here = codes(line, cwd)
        except (ScriptUnreadable, TooLarge):
            raise   # stopped, as the same line is when it stands alone
        except Unreadable:
            continue   # a text no shell would read: it starts nothing
        for code in found_here:
            for inner in started(code):
                found.append((where or code.where, inner))
                waiting.append((inner, where or code.where, depth + 1))
    return found


def commands_started(command, cwd):
    """[(where, words)] of the simple commands in those lines; one that is no command line is left out."""
    found = []
    for where, line in lines_started(command, cwd):
        try:
            found += [(where, words) for words in simple_commands(line, cwd)]
        except (ScriptUnreadable, TooLarge):
            raise
        except Unreadable:
            continue   # a text no shell would read: it starts nothing
    return found


def joined(words):
    return " ".join(shlex.quote(w) for w in words)


def python_text(node):
    """The text of a literal, whatever puts it together ("a" + b, f"…", "…" % x, "…".format(x), " ".join([…])); a
    worked-out part, like any other value, is UNKNOWN."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else UNKNOWN for v in node.values)
    if isinstance(node, ast.BinOp):
        left, right = python_text(node.left), python_text(node.right)
        if isinstance(node.op, ast.Mod):
            return left and re.sub(r"%[sdr]", UNKNOWN, left)
        return None if left is None and right is None else (left or UNKNOWN) + (right or UNKNOWN)
    return text_of_call(node) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) else None


def text_of_call(node):
    said = python_text(node.func.value)
    if node.func.attr == "format":
        return said and re.sub(r"\{[^{}]*\}", UNKNOWN, said)
    words = python_words(node.args[0]) if node.func.attr == "join" and node.args else None
    return said.join(words) if said is not None and words else None


def python_words(node):
    """The words of a list of a call, of "a b c".split() or of shlex.split("a b c"); None when none is written out."""
    if isinstance(node, (ast.List, ast.Tuple)):
        words = []
        for e in node.elts:
            words += (python_words(e.value) or [UNKNOWN]) if isinstance(e, ast.Starred) else [python_text(e) or UNKNOWN]
        first = node.elts[0] if node.elts else None
        return words if words and (isinstance(first, ast.Starred) or python_text(first)) else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = python_words(node.left)
        return left + (python_words(node.right) or [UNKNOWN]) if left else None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "split":
        given = node.func.value
        shlexed = isinstance(given, ast.Name) and given.id == "shlex" and node.args
        text = python_text(node.args[0] if shlexed else given)
        return text.split() if text else None
    return None


def starters_in(tree):
    """(names the modules that start processes go by, names their functions go by) in a program."""
    modules, functions = set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {(a.asname or a.name).split(".")[0] for a in node.names if a.name.split(".")[0] in STARTING}
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in STARTING:
            functions.update({a.asname or a.name: a.name for a in node.names})
    return modules, functions


def of_module(func, modules, functions):
    """(the name a call has in the module that starts processes, whether it is that module's) of a called thing."""
    if isinstance(func, ast.Name):
        return functions.get(func.id, func.id), func.id in functions
    if not isinstance(func, ast.Attribute):
        return "", False
    direct = isinstance(func.value, ast.Name) and func.value.id in modules
    return func.attr, direct or (isinstance(func.value, ast.Call) and "__import__" in ast.dump(func.value.func))


def own_starters(tree, modules, functions):
    """The program's own functions that hand their first word to one of those (def run(cmd): subprocess.run(cmd))."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and (node.args.args or node.args.vararg):
            first = {a.arg for a in node.args.args[:2]} | ({node.args.vararg.arg} if node.args.vararg else set())
            for call in (n for n in ast.walk(node) if isinstance(n, ast.Call) and n.args):
                given = call.args[0].value if isinstance(call.args[0], ast.Starred) else call.args[0]
                if of_module(call.func, modules, functions)[1] and isinstance(given, ast.Name) and given.id in first:
                    found.add(node.name)
    return found


def python_calls(tree):
    """The commands a Python program starts: calls of the modules that start processes, by the names the program gives
    them, and of its own functions that hand their first word on to one. A function or method of something else is not
    one (mock.call(["git", "push"])). Whatever has to be true for a call to be reached is not looked at."""
    modules, functions = starters_in(tree)
    own, found = own_starters(tree, modules, functions), []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name, known = of_module(node.func, modules, functions)
        if name in ("exec", "eval") and isinstance(node.func, ast.Name) and node.args:
            text = python_text(node.args[0])   # code inside code
            with contextlib.suppress(SyntaxError, ValueError, RecursionError):
                found += python_calls(ast.parse(text)) if text else []
        elif name in own:   # a list, one text, or its words one by one (run("git", "push"))
            several = joined([python_text(a) or UNKNOWN for a in node.args]) if len(node.args) > 1 else None
            found.append(one_call("run", node, True) or several)
            found.append(several)
        else:
            found.append(one_call(name, node, known))
    return [line for line in found if line]


def one_call(name, node, known):
    """The command line one call starts, or None. known: whether it is a call that starts processes."""
    given = node.args or [k.value for k in node.keywords if k.arg in ("args", "cmd")]
    if not given or not known:
        return None
    if name in LIST_CALLS or name in SHELL_CALLS:
        words = python_words(given[0])
        if words:
            return joined(words)
        text = python_text(given[0])
        if text and name == "create_subprocess_exec":
            return joined([text, *(python_text(a) or UNKNOWN for a in node.args[1:])])
        return text
    if WORD_CALLS.match(name):
        given = node.args[1 if name.startswith("spawn") else 0:]
        words = (python_words(given[1]) if len(given) > 1 else None) or \
            [w for w in map(python_text, given[1:]) if w is not None]
        program = python_text(given[0]) if given else None
        return joined([program, *words[1:]]) if program and words else None
    return None


def string_at(text, i):
    """(the string that opens at i, the index past it). A template's or Ruby's worked-out part is UNKNOWN."""
    quote, out, j = text[i], [], i + 1
    while j < len(text) and text[j] != quote:
        if text[j] == "\\" and j + 1 < len(text):
            out.append({"n": "\n", "t": "\t"}.get(text[j + 1], text[j + 1]))
            j += 2
        elif quote != "'" and text.startswith(("${", "#{"), j):
            end = text.find("}", j)
            out.append(UNKNOWN)
            j = end + 1 if end >= 0 else len(text)
        elif text[j] == "\n" and quote != "`":
            return None, i + 1   # not a string after all (an apostrophe in a text)
        else:
            out.append(text[j])
            j += 1
    return "".join(out), j + 1


SPACES = re.compile(r"\s*")
OPERAND = re.compile(r"[^+,\])};\n]*")


def value_at(text, i):
    """(the text that starts at i with a string and goes on with +, the index past it): "cd " + dir + " && git push"."""
    word, i = string_at(text, i)
    while word is not None:
        after = SPACES.match(text, i).end()
        if text[after:after + 1] != "+":
            break
        after = SPACES.match(text, after + 1).end()
        if text[after:after + 1] and text[after] in "\"'`":
            more, i = string_at(text, after)
        else:
            more, i = UNKNOWN, OPERAND.match(text, after).end()
        word += more or ""
    return word, i


def literals(text, i):
    """The words written out from i on: strings, inside brackets or not, separated by commas; anything else is UNKNOWN
    and ends at the next comma or bracket."""
    words, listed = [], False
    while i < len(text) and len(words) < CALLS_LIMIT:
        c = text[i]
        if c in "\"'`":
            word, i = value_at(text, i)
            if word is None:
                break
            words.append(word)
        elif c == "[":
            listed, i = True, i + 1
        elif c == "{" and OPTIONS_ARGS.match(text, i):   # Deno: new Deno.Command("git", {args: ["push"]})
            i = OPTIONS_ARGS.match(text, i).end()
        elif c in " \t\r\n,":
            i += 1
        elif c in ")]};{" or not words:
            break
        else:
            words.append(UNKNOWN)
            i = max(i + 1, OPERAND.match(text, i).end())
    return words, listed


def is_start(found, family, modules):
    """Whether a match is a call that starts a process: `.exec(` is also a pattern's or a page's method in JavaScript,
    and `run(` a function of many programs."""
    name, receiver = found.group("name"), found.group("receiver") or ""
    if name in ONLY_THERE or name == "sh":
        return bool(receiver) if name != "sh" and family == UNPARSED else name == "sh" and family == "ruby"
    if name in ("exec", "fork", "Command") and receiver:
        return receiver in modules or bool(RUNS_EXEC.match(receiver))
    return bool(found.group("open")) or name in SPACED


def plain_code(text, family):
    """A program's text with its comments and patterns taken out, and its other ways to write a string as quotes."""
    text = LEAVES_OUT[family].sub(lambda m: m.group("kept") or " ", text)

    def quoted(m):
        body = next((m.group(g) for g in "abce" if m.group(g) is not None), "")
        if m.group("how") in ("w", "W"):
            return "[" + ", ".join(f"'{w}'" for w in body.split()) + "]"
        mark = "`" if m.group("how") in ("x", "qx") else "'"
        return mark + body.replace(mark, "\\" + mark) + mark
    return OTHER_STRINGS[family].sub(quoted, text) if family in OTHER_STRINGS else text


WORD_AT = re.compile(r"[\w$]+")


def other_calls(text, family):
    if family == "osascript":
        return [string_at(text, m.end())[0] or "" for m in re.finditer(r"do\s+shell\s+script\s+(?=\")", text)]
    text = plain_code(text, family)

    def names(pattern):
        return {n for groups in pattern.findall(text) for n in groups if n}
    starts_any = family != "node" or bool(NEEDS_CHILD.search(text))   # a page's own exec(…) is none
    if not starts_any:
        return []
    modules, functions = (names(MODULE_NAME), names(FUNCTION_NAME)) if family == "node" else (set(), set())
    if family == "node":
        functions |= {name for name, _ in OWN_FUNCTION.findall(text)}
    found, i = [], 0
    while i < len(text) and len(found) < CALLS_LIMIT:
        if text[i] in "\"'`":
            line, after = string_at(text, i)
            if text[i] == "`" and line and (family in RUNS_BACKTICKS or text[i - 1:i] == "$"):
                found.append(line)
            i = after
            continue
        call, word = STARTS.match(text, i), WORD_AT.match(text, i)
        if call and is_start(call, family, modules):
            at = call.end()
        elif word and word.group() in functions and text[word.end():word.end() + 1] == "(":
            at = SPACES.match(text, word.end() + 1).end()   # a name the program gave one of them
        else:
            i = word.end() if word else i + 1
            continue
        words, listed = literals(text, at)
        if words:
            several = listed or (len(words) > 1 and " " not in words[0].strip())
            found.append(joined(words) if several else words[0])
        i = max(at, i + 1)   # its strings are read again, harmlessly: a string alone is no call
    return found
