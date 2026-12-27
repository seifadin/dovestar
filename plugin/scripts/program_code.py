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
and Claude Code's sandbox, where it is on, limits what any of them reaches.

requested() finds the web requests that Python and JavaScript code on the line itself makes (`requests.put("https://…")`,
`fetch("https://…", {method: "PUT"})`), as the command http-request, for the rules about writes to the sites that keep
repositories (site_writes/). A script file's are not looked at: a project's own tests and tools hold many that this run
never makes."""
import ast
import contextlib
import copy
import functools
import itertools
import json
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
            found += [(where or code.where, asked) for asked in requested(code)]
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


# ----- web requests
ASKS = re.compile(r"requests|urllib|httpx|aiohttp|http\.client|fetch|axios|\b(?:got|ky)\b|octokit|\.request\b",
                  re.IGNORECASE)
WRITES = ("put", "post", "patch", "delete")
ADDRESS = re.compile(r"(?:https?:)?//|https?:")
URL_NAMES = ("url", "uri")
DATA_NAMES = ("data", "json", "body", "content", "form")
JS_CALL = re.compile(r"(?:(?<![\w$.])(?P<plain>fetch|axios|got|ky)"
                     r"|(?P<by>[\w$]{1,60}|\))\s*\.\s*(?P<verb>put|post|patch|delete)"
                     r"|[\w$.]*\.request)\s*(?=\()")
JS_FIELD = {name: re.compile(rf"\b(?:{name})\s*:\s*")
            for name in ("url", "hostname|host", "path", "baseURL|prefixUrl", "method")}
JS_ROUTE = re.compile(r"(PUT|POST|PATCH|DELETE)\s+(/.*)", re.DOTALL)   # octokit.request("PUT /repos/…")
JS_NAMED = re.compile(r"(?:const|let|var)\s+([\w$]{1,60})\s*=\s*")
JS_AS_TEXT = re.compile(r"(?:JSON\.stringify(?=\())?")
JS_CLIENT = re.compile(r"([\w$]{1,60})\s*=\s*(?:await\s+)?(?:axios|got|ky)\.(?:create|extend)\s*\(")
JS_NAME = re.compile(r"[\w$]{1,60}")
JS_URL = re.compile(r"new\s+URL\s*(?=\()")
JS_REQUEST = re.compile(r"new\s+Request\s*(?=\()")   # what fetch is given, read as a fetch of its own
JS_SHORT = re.compile(r"([\w$]{1,60})\s*(?=[,})]|$)")   # {body} for {body: body}
# octokit.rest.pulls.merge({…}): a method for each of GitHub's requests.
OCTOKIT = re.compile(r"(?:\.rest|(?<![\w$.])(?P<by>[\w$]{1,60}))\.(?P<what>[a-z]\w*)\.(?P<does>[a-z]\w*)\s*(?=\()"
                     r"|(?:(?<![\w$.])(?P<client>[\w$]{1,60})\.|(?<![\w$.]))graphql\s*(?=\()")
OCTOKIT_CLIENT = re.compile(r"([\w$]{1,60})\s*=\s*(?:await\s+)?"
                            r"(?:new\s+(?:[\w$]+\.)?Octokit\b|(?:[\w$]+\.)?getOctokit\s*\()")
OCTOKIT_READS = re.compile(r"(?:search|log|paginate|hook|auth|rateLimit|meta|markdown|emojis|licenses|gitignore)\..*"
                           r"|\w+\.(?:(?:get|list|check|compare|download|search)(?![a-z])\w*|endpoint|bind)")
OCTOKIT_TALK = re.compile(r"(?:issues|reactions|gists)\.\w+|repos\.\w+CommitComment"
                          r"|pulls\.(?!merge|updateBranch)(?:create|update|delete|submit|dismiss|request|remove)\w*")
THE_REPOSITORY = re.compile(r"/repos/x/(?=(?:issues|labels|milestones|pulls)\b)")   # both its halves in one name
JS_PUT_IN = re.compile(r"\$\{\s*([\w$]{1,60})\s*\}")
HELD = 200   # texts of what a name holds to be sent
TEXT = 20000   # of one name's text, in characters
PUT_IN = 2000   # of a text that is put in for ${name}
PROGRAM = 500000   # of a program with its names put in
URLS_LIMIT = 200   # of new URL(…), written out in one program
REQUESTS_LIMIT = 500   # of what looks like a request in one program
LEVELS = 4   # of a name within a name
CALL_LENGTH = 4000   # of a JavaScript call or object, in characters
GITHUB = "https://api.github.com"
CLIENTS = {"Session", "Client", "AsyncClient", "ClientSession", "PoolManager"}
# What a client is called, where the program doesn't show it made.
ITS_NAME = re.compile(r"session|client|http|requests|\bs\b", re.IGNORECASE)


def as_command(method, address, data=()):
    address = THE_REPOSITORY.sub("/repos/x/x/", address)
    if address.endswith("/graphql"):   # its query as curl would send it, the rest beside it
        query = next((d.removeprefix("query=") for d in data if d.startswith("query=")), None)
        rest = "\n".join(d for d in data if not d.startswith("query="))
        data = data if query is None else [json.dumps({"query": query, "variables": rest})]
    return joined(["http-request", "-X", method.upper(), address, *(w for d in data for w in ("--data", d))])


@functools.cache   # as scan
def requested(code):
    """The web requests a program on the line makes, each as a command line of http-request."""
    if not code.where.startswith("the program") or not ASKS.search(code.text):
        return []
    if code.family == "node":
        return js_requests(code.text)[:CALLS_LIMIT]
    if code.family != PYTHON:
        return []
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return python_requests(ast.parse(code.text))[:CALLS_LIMIT]
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []


def called(func):
    return str(getattr(func, "attr", getattr(func, "id", "")))


class NamesRead(ast.NodeTransformer):
    """Puts in the texts of names, as far as the program was read: url = f"{BASE}/merge", url += "/merge". A name that
    holds urllib's Request stands for its address, one that holds what is sent (a dict, json.dumps(…)) for that."""
    def __init__(self):
        self.known, self.later, self.sent = {}, {}, {}

    def text(self, node):
        if isinstance(node, ast.Call) and called(node.func) == "Request":
            node = next((k.value for k in node.keywords if k.arg == "url"), node.args[0] if node.args else node)
        if isinstance(node, ast.IfExp):
            return self.text(node.body) or self.text(node.orelse)
        if isinstance(node, ast.Call) and called(node.func) in ("get", "getenv") and node.args[1:]:
            node = node.args[1]   # os.environ.get("API", "https://…"): what it is where nothing is set
        return python_text(self.visit(copy.deepcopy(node)))

    def learn(self, node):
        target = node.targets[0] if isinstance(node, ast.Assign) else node.target
        if isinstance(target, ast.Subscript) and called(target.value) in self.sent:   # payload["body"] = …
            more = texts_in(self.visit(copy.deepcopy(node.value)))
            self.sent[called(target.value)] += [f"{python_text(target.slice) or ''}={one}" for one in more]
            del self.sent[called(target.value)][HELD:]
        if isinstance(target, ast.Name) and node.value is not None:
            text = self.text(node.value)
            if isinstance(node, ast.AugAssign):
                before = self.known.get(target.id)
                text = before + text if before is not None and text is not None else None
            self.known[target.id] = text = text and text[:TEXT]
            if text is None:
                self.keep(target.id, node.value)

    def keep(self, name, value):
        """What is sent, as its texts: a copy of the program's own parts would grow with every name in a name."""
        held = value
        while isinstance(held, ast.Call) and called(held.func) in ("encode", "dumps"):
            of = getattr(held.func, "value", None) if called(held.func) == "encode" else None
            held = of or (held.args[0] if held.args else None)
        self.sent.pop(name, None)
        if called(getattr(held, "func", None)) == "dict" or isinstance(held, (ast.Dict, ast.List, ast.Name)):
            self.sent[name] = [one[:TEXT] for one in texts_in(self.visit(copy.deepcopy(held)))[:HELD]]

    def visit_Name(self, node):
        text = self.known.get(node.id) if node.id in self.known else self.later.get(node.id)
        if not isinstance(node.ctx, ast.Load):
            return node
        if text is None and node.id in self.sent:
            return ast.List([ast.Constant(one) for one in self.sent[node.id]], ast.Load())
        return ast.Constant(text) if text is not None else node

    def visit_FormattedValue(self, node):
        read = self.visit(node.value)
        return read if isinstance(read, ast.Constant) and isinstance(read.value, str) else node


SETS = (ast.Assign, ast.AnnAssign, ast.AugAssign)


def python_requests(tree):
    """Read from the top: a name holds at a call what was set before it, else (in a function) what is set later."""
    names, found, base = NamesRead(), [], None
    steps = [(n.end_lineno, n.end_col_offset, n) for n in ast.walk(tree) if isinstance(n, SETS)]
    steps += [(n.end_lineno, n.end_col_offset, n) for n in ast.walk(tree) if isinstance(n, ast.Call)]
    steps = [node for _, _, node in sorted(steps, key=lambda step: step[:2])]
    for node in steps:
        if isinstance(node, SETS):
            names.learn(node)
    names.known, names.later = {}, names.known
    makes = clients_in(tree)
    for node in steps:
        if isinstance(node, SETS):
            names.learn(node)
            continue
        call = names.visit(copy.deepcopy(node))
        if called(call.func) in ("HTTPSConnection", "HTTPConnection") and call.args:
            base = f"https://{python_text(call.args[0]) or ''}"
        base = next((python_text(k.value) for k in call.keywords if k.arg == "base_url"), None) or base
        found.append(python_request(call, base, makes))
    return [line for line in found if line]


def clients_in(tree):
    """The names of the modules that make requests, of what they give (a session, a client), and of their functions."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.asname or a.name for a in node.names if a.name.split(".")[0] in ("requests", "httpx")}
        elif isinstance(node, ast.ImportFrom) and node.module in ("requests", "httpx"):
            found |= {a.asname or a.name for a in node.names}
        elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and called(node.value.func) in CLIENTS:
            found |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        elif isinstance(node, ast.withitem) and isinstance(node.context_expr, ast.Call) \
                and called(node.context_expr.func) in CLIENTS and isinstance(node.optional_vars, ast.Name):
            found.add(node.optional_vars.id)
    return found


def by_client(func, makes):
    """Whether a function called put or post is that of a client, not a queue's or another thing's."""
    of = func.value if isinstance(func, ast.Attribute) else func
    if isinstance(of, ast.Call):
        return called(of.func) in CLIENTS
    return called(of) in makes or (of is not func and bool(ITS_NAME.search(called(of))))


def python_request(node, base, makes):
    """One call as a request that writes, or None: requests.put(address, …), request("PUT", address), and urllib's
    Request(address, data, method="PUT"). base: where a client's own addresses begin."""
    name = called(node.func)
    given = {k.arg: k.value for k in node.keywords if k.arg}
    texts = [python_text(a) for a in node.args]
    address = next((python_text(given[n]) for n in URL_NAMES if n in given), None)
    data = [text for n in DATA_NAMES if n in given for text in texts_in(given[n])]
    method = python_text(given["method"]) if "method" in given else None
    if name.lower() in WRITES and by_client(node.func, makes):
        method, texts, more = name, texts[:1], node.args[1:]
    elif name in ("request", "stream") and (method or (texts and re.fullmatch(r"[A-Za-z]+", texts[0] or ""))):
        method, texts, more = (method, texts[:1], node.args[1:]) if method else (texts[0], texts[1:2], node.args[2:])
    elif name in ("Request", "urlopen"):
        sent = given.get("data", node.args[1] if node.args[1:] else None)
        sends = sent is not None and not (isinstance(sent, ast.Constant) and sent.value is None)
        method, texts, more = method or ("POST" if sends else "GET"), texts[:1], node.args[1:]
    else:
        return None
    address = address or next(filter(None, texts), None)
    if address and base and not ADDRESS.match(address):
        address = f"{base.rstrip('/')}/{address.lstrip('/')}"
    if not address or not ADDRESS.search(address) or method.upper() in ("GET", "HEAD"):
        return None
    return as_command(method, address, [*data, *(text for one in more for text in texts_in(one))])


def texts_in(node):
    """Every text written out in a value: a field's with its name before it."""
    if isinstance(node, ast.Dict):
        return [f"{python_text(key) or ''}={text}" for key, value in zip(node.keys, node.values) if key
                for text in texts_in(value)]
    if isinstance(node, ast.Call) and called(node.func) == "dict":
        return [f"{k.arg}={text}" for k in node.keywords for text in texts_in(k.value)]
    text = python_text(node)
    if text is not None:
        return [text]
    return [t for child in ast.iter_child_nodes(node) for t in texts_in(child)]


def js_text(text, i, known):
    """The text at i: strings and names set to one, joined by +; UNKNOWN for another name, None where neither stands."""
    said = None
    while True:
        i = SPACES.match(text, i).end()
        name = JS_NAME.match(text, i)
        if text[i:i + 1] and text[i] in "\"'`":
            part, i = string_at(text, i)
        elif name:
            part, i = known.get(name[0], UNKNOWN), name.end()
        else:
            return said
        said = (said or "") + (part or "")
        i = SPACES.match(text, i).end()
        if text[i:i + 1] != "+":
            return said
        i += 1


def inside(text, i):
    """What stands between the bracket at i and the one that closes it."""
    depth, j = 0, i
    while j < min(len(text), i + CALL_LENGTH):
        if text[j] in "\"'`":
            j = string_at(text, j)[1]
            continue
        depth += (text[j] in "([{") - (text[j] in ")]}")
        j += 1
        if not depth:
            return text[i + 1:j - 1]
    return text[i + 1:j]


def arguments(text):
    """The arguments of a call, from what stands between its brackets."""
    found, i, start = [], 0, 0
    while i < len(text):
        if text[i] in "\"'`":
            i = string_at(text, i)[1]
        elif text[i] in "([{":
            i += len(inside(text, i)) + 2
        else:
            if text[i] == ",":
                found.append(text[start:i])
                start = i + 1
            i += 1
    return [*found, text[start:]]


def js_names(text):
    """(the text with each ${name} of a known name and each new URL(…) written out, {name: its text}, {name: the inside
    of its object, or of the JSON.stringify(…) it is set to})."""
    known, objects = {}, {}
    declared = {named[1] for named in JS_NAMED.finditer(text)}
    for waits in [True] * LEVELS + [False] * LEVELS:   # a name within a name waits for that one, as long as it helps
        for named in JS_NAMED.finditer(text):
            template = text[named.end():named.end() + 1] == "`"
            if waits and template and any(put[1] in declared for put in JS_PUT_IN.finditer(
                    text, named.end(), string_at(text, named.end())[1])):
                continue
            at = JS_AS_TEXT.match(text, named.end()).end()
            if text[at:at + 1] in ("{", "[", "(") and (at > named.end() or text[at] != "("):
                objects[named[1]] = inside(text, at)
            else:
                known[named[1]] = js_text(text, named.end(), known)
        known = {name: said[:TEXT] for name, said in known.items() if said and said != UNKNOWN}
        short = {name: said for name, said in known.items() if len(said) < PUT_IN}
        now = JS_PUT_IN.sub(lambda put, short=short: short.get(put[1], put[0]), urls_written(text, known))
        if len(now) > PROGRAM or (now == text and not waits):
            break
        text = now
    return text, known, objects


def urls_written(text, known):
    """new URL("/path", "https://…") as the address it gives."""
    done, at = [], 0
    for url in itertools.islice(JS_URL.finditer(text), URLS_LIMIT):
        if url.start() < at:
            continue
        body = inside(text, url.end())
        said = [js_text(part, 0, known) for part in arguments(body)]
        if said[0] and said[0] != UNKNOWN:
            begins = "/".join((said[1] or "").split("/")[:3]) if said[1:] and not ADDRESS.match(said[0]) else ""
            address = f"{begins}/{said[0].lstrip('/')}" if begins else said[0]
            done += [text[at:url.start()], json.dumps(address)]
            at = url.end() + len(body) + 2
    return "".join([*done, text[at:]])


def strings_in(text):
    """[whether each character stands in a string]: what looks like a call there is only written about. What a template
    works out (${…}) is code."""
    marks, i, template, within = bytearray(len(text) + 1), 0, False, []   # within: the brackets open in each ${
    while i < len(text):
        after = i + 1
        if template and text.startswith("${", i):
            within.append(0)
            template, after = False, i + 2
        elif template or text[i] == "`":
            marks[i] = 1
            after += template and text[i] == "\\"
            template = template != (text[i] == "`")
        elif text[i] in "\"'":
            after = string_at(text, i)[1]
            marks[i:after] = b"\1" * (min(after, len(text)) - i)
        elif within and text[i] == "}" and not within[-1]:
            within.pop()
            template = True
        elif within and text[i] in "{}":
            within[-1] += 1 if text[i] == "{" else -1
        i = after
    return marks


def js_requests(text):
    """The same for JavaScript: fetch, axios, got, ky and the clients they make, http.request and octokit."""
    text, known, objects = js_names(JS_REQUEST.sub("fetch", plain_code(text, "node")))
    clients, quoted = {"axios", "got", "ky", *JS_CLIENT.findall(text)}, strings_in(text)
    base = js_field("baseURL|prefixUrl", text, known)
    found = []

    def body_of(call):
        body, named = inside(text, call.end()), set()
        for _ in range(LEVELS):   # an object by its name, and one in that
            more = [name for name in dict.fromkeys(JS_NAME.findall(body)) if name in objects and name not in named]
            named |= set(more)
            body += "".join(f", {objects[name]}" for name in more)[:CALL_LENGTH]
        return body
    if "octokit" in text.lower():
        found += octokit_requests(text, known, quoted, body_of)
    for call in itertools.islice(JS_CALL.finditer(text), REQUESTS_LIMIT):
        if quoted[call.start()]:
            continue
        body = body_of(call)
        address = js_text(body, 0, known)
        address = js_field("url", body, known) if address in (None, UNKNOWN) else address
        host = js_field("hostname|host", body, known)
        if address is None and host:
            address = f"https://{host}{js_field('path', body, known) or ''}"
        route = JS_ROUTE.fullmatch(address or "")
        if route:
            address = GITHUB + re.sub(r"\{(\w+)\}", r"\1", route[2])
        elif address and base and not ADDRESS.match(address) and (call["by"] in clients | {")"} or call["plain"]):
            address = f"{base.rstrip('/')}/{address.lstrip('/')}"
        elif call["verb"] and call["by"] not in clients:
            continue   # another thing's put or delete
        asked = route[1] if route else call["verb"] or js_field("method", body, known) or "GET"
        if address and ADDRESS.match(address) and asked.upper() not in ("GET", "HEAD", UNKNOWN.upper()):
            found.append(as_command(asked, address, js_texts(body, known)))
    return found


def octokit_requests(text, known, quoted, body_of):
    clients, found = {"octokit", "github", *OCTOKIT_CLIENT.findall(text)}, []
    for call in itertools.islice(OCTOKIT.finditer(text), REQUESTS_LIMIT):
        by, does = call["by"] or call["client"], f"{call['what']}.{call['does']}"
        if quoted[call.start()] or (by and by not in clients) or OCTOKIT_READS.fullmatch(does):
            continue
        body = body_of(call)
        said, texts = js_text(body, 0, known), js_texts(body, known)
        if call["what"]:
            place = "repos/o/r/" + ("issues/1/comments" if OCTOKIT_TALK.fullmatch(does) else f"octokit/{does}")
        else:
            place, texts = "graphql", [*([f"query={said}"] if said and said != UNKNOWN else []), *texts]
        found.append(as_command("POST", f"{GITHUB}/{place}", texts))
    return found


def js_field(name, body, known):
    at = JS_FIELD[name].search(body)
    if not at and name in known and re.search(rf"[{{,]\s*{name}\s*[,}}]", body):   # {method} for {method: method}
        return known[name]
    return js_text(body, at.end(), known) if at else None


def js_texts(body, known):
    """The texts a JavaScript call holds, those of known names too, a field's with its name before it."""
    found, i = [], 0
    field = re.compile(r"([\w$]{1,60})\s*:\s*$")
    while i < len(body):
        name, short = field.search(body, max(i - 70, 0), i), None
        if body[i] in "\"'`":
            said, after = string_at(body, i)
        else:
            word = JS_NAME.match(body, i)
            after = word.end() if word else i + 1
            said = known.get(word[0]) if word else None
            short = said and JS_SHORT.match(body, i) and re.search(r"(?:^|[{,(])\s*$", body[max(i - 70, 0):i])
        if said and (short or name):
            found.append(f"{name[1] if name else word[0]}={said}")
        elif body[i] in "\"'`":
            found.append(said or "")
        i = after
    return found
