"""Checks of the shell stage: before a Bash command."""
import os
import re

import release_guard as judge_module
from data_guard import REDIRECT, DataGuard
from hook_support import base_role, data_folder
from shell_commands import PUNCTUATION, RESTORE, SHELLS, Scanner, Unreadable, command_word, simple_commands, words_of

from checks import check

QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")
PIPED = 2   # a pipeline has at least a command and one that reads its output
INNER_SHELL_DEPTH = 2   # `bash -c '…'` inside `bash -c '…'`


def unquoted(command):
    return QUOTED.sub("''", command)


@check(fail_closed=True, override=False)
def release_guard(ctx):
    reason = judge_module.judge(ctx.event)
    return {"finding": reason, "fix": None} if reason else None


@check(fail_closed=True, override=False)
def guard_data_protected_shell(ctx):
    """A command may not name the plugin's data folder, where the guards keep their own records, except to run
    plan_file.py or guard_state.py (by their real path in the scripts folder), to read (a read-only command), or to
    keep a named open-points or errors.log path: a redirect, rm, find, rsync or an interpreter could confirm a plan
    or answer a question. data_guard.py says what it reads and what it can't."""
    if not ctx.is_bash:
        return None
    default = (os.path.normpath(ctx.data_dir) == os.path.normpath(data_folder())
               and not os.environ.get("CLAUDE_PLUGIN_DATA"))
    guard = DataGuard(ctx.data_dir, ctx.defaults, os.path.dirname(os.path.dirname(os.path.abspath(__file__))), default)
    why = guard.judge(ctx.command, ctx.cwd or ctx.project_dir)
    if not why:
        return None
    return {"finding": f"{why}; the guards' own records (the plans, the state files, the integrity file) are written "
                       "only by the hooks and the plan_file.py and guard_state.py tools.",
            "fix": guard.fix or ("use plan_file.py or guard_state.py for the plan and the counts; read with cat or "
                                 "grep; keep the open-points list by a named file inside open-points/")}


SEPARATORS = re.compile(r"\|\||&&|\|&|\||&|;;|;|\(|\)|\n")


class Walk:
    """A command line read into pipelines. A pipeline is a list of stages, a stage the simple commands of one
    side of a `|`: one command, or a group `( … )` or `{ … ; }` holding several."""

    def __init__(self):
        self.pipelines = []
        self.frames = [self.frame()]

    @staticmethod
    def frame():
        return {"stages": [], "stage": [], "cmd": [], "done": []}

    def end_command(self):
        top = self.frames[-1]
        if top["cmd"]:
            top["stage"].append(top["cmd"])
            top["cmd"] = []

    def end_stage(self):
        self.end_command()
        top = self.frames[-1]
        top["stages"].append(top["stage"])
        top["stage"] = []

    def end_pipeline(self):
        self.end_stage()
        top = self.frames[-1]
        if len(top["stages"]) >= PIPED:
            self.pipelines.append(top["stages"])
        top["done"] += [c for st in top["stages"] for c in st]
        top["stages"] = []

    def open_group(self):
        self.end_command()
        self.frames.append(self.frame())

    def close_group(self):
        if len(self.frames) == 1:
            return
        self.end_pipeline()
        inner = self.frames.pop()
        self.frames[-1]["stage"].extend(inner["done"])   # the group is one stage holding all its commands

    def separator(self, text):
        for part in SEPARATORS.findall(text):
            if part == "(":
                self.open_group()
            elif part == ")":
                self.close_group()
            elif part in ("|", "|&"):
                self.end_stage()
            else:
                self.end_pipeline()

    def feed(self, tokens):
        skip = False
        for token in tokens:
            punctuation = bool(token) and all(c in PUNCTUATION for c in token)
            if skip:   # the target of a redirection
                skip = False
                continue
            word = token.translate(RESTORE)
            if not punctuation:
                top = self.frames[-1]
                if word == "{" and not top["cmd"]:
                    self.open_group()
                elif word == "}" and not top["cmd"]:
                    self.close_group()
                else:
                    top["cmd"].append(word)
                continue
            at = min((token.index(c) for c in "<>" if c in token), default=len(token))
            self.separator(token[:at])
            if at < len(token):
                top = self.frames[-1]
                if top["cmd"] and top["cmd"][-1].isdigit():   # the descriptor number of `2>&1`
                    top["cmd"].pop()
                skip = True
        while len(self.frames) > 1:
            self.close_group()
        self.end_pipeline()
        return self


def read_walk(command):
    """The command line read into pipelines (a Walk), or None when it can't be read."""
    try:
        outer, _ = Scanner(command.replace("\0", "")).run()
    except Unreadable:
        return None
    try:
        tokens = words_of(outer)
    except ValueError:   # unbalanced quotes: a plain split at every separator
        tokens = re.findall(r"[^ \t\r]+", re.sub(r"([;&|()\n])", r" \1 ", outer))
    return Walk().feed(tokens)


def shell_text(words, depth):
    """The text a `bash -c '…'` command runs (INNER_SHELL_DEPTH levels deep), else None."""
    program, args, _ = command_word(words)
    if depth < INNER_SHELL_DEPTH and program in SHELLS and "-c" in args and args.index("-c") + 1 < len(args):
        return args[args.index("-c") + 1]
    return None


def pipelines(command, depth=0):
    """Each pipe of a command line as a chain: one command that feeds it (a `bash -c '…'` feeds through the commands
    inside it), then every command of the later stages. A group `( … )` or `{ … ; }` before the pipe feeds with each
    of its commands; `bash -c '…'` is read inside. A line that can't be read has none."""
    walk = read_walk(command)
    if walk is None:
        return []
    found = []
    for stages in walk.pipelines:
        later = [c for stage in stages[1:] for c in stage]
        for first in stages[0]:
            text = shell_text(first, depth)
            inner = read_walk(text).frames[0]["done"] if text and read_walk(text) else []
            found += [[feeder, *later] for feeder in [first, *inner]]
    for words in walk.frames[0]["done"]:
        text = shell_text(words, depth)
        if text:
            found += pipelines(text, depth + 1)
    return found


def run_text(words):
    program, args, _ = command_word(words)
    return " ".join([program, *args]) if program else ""


@check()
def pipes_hide_output(ctx):
    if not ctx.is_bash or not ctx.check_runs():
        return None
    cutters = set(ctx.defaults.get("truncatingCommands", []))
    for chain in pipelines(ctx.command):
        first = run_text(chain[0])
        if len(chain) < PIPED or not first or not ctx.matched_known(first):
            continue
        for later in chain[1:]:
            program = command_word(later)[0]
            if program in cutters:
                return {"finding": f"`{first}` is piped into `{program}`, which hides part of its output.",
                        "fix": "run it without the pipe, or send its output to a file and read the whole file"}
    return None


@check()
def full_set_once(ctx):
    """The profile's full set of checks runs once, at delivery; before that only what the selector prints for the
    changed files. A command that is in the full set and in no Checks-by-path rule is the full set's own."""
    if not ctx.is_bash or not ctx.plan or ctx.plan.get("state") == "delivering":
        return None
    rules = [c for r in ctx.profile.get("commandsByPath") or [] for c in r.get("commands", [])]
    if not rules:
        return None   # a profile with no map has nothing to select from
    full = ctx.profile.get("fullCommands") or []
    for run in ctx.run_commands():
        if any(ctx.instance_of(run, c) for c in full) and not any(ctx.instance_of(run, c) for c in rules):
            return {"finding": f"`{run}` belongs to the full set, which runs once, at delivery; no Checks-by-path rule "
                               "names it.",
                    "fix": "run the commands check_selector.py prints for the changed files; the full set runs in "
                           "the delivery rehearsal"}
    return None


def count_run(ctx, run):
    ctx.state["checkRuns"][run] = ctx.state["checkRuns"].get(run, 0) + 1


@check()
def check_run_budget(ctx):
    if not ctx.is_bash:
        return None
    runs = ctx.check_runs()
    if not runs:
        return None
    problems = []
    delivering = (ctx.plan or {}).get("state") == "delivering"   # the full set runs once more, at delivery
    for run, matched in runs:
        passed = ctx.state["passed"].get(run)
        if not delivering and passed:
            same = passed == ctx.fingerprint([g for g, _ in matched])
            if same and not ctx.cache.get("files_truncated"):   # a fingerprint of part of the files proves nothing
                problems.append(f"`{run}` already passed on these exact files")
        ctx.after_allow.append(lambda r=run: count_run(ctx, r))
    row = ctx.allowance()
    total = sum(ctx.state["checkRuns"].values()) + len(runs)
    if row and total > row["checkRuns"]:
        problems.append(f"this would be check run {total}; the plan's size allows {row['checkRuns']}")
    if row and ctx.state["rounds"] > row["rounds"]:
        problems.append(f"{ctx.state['rounds']} re-check rounds have run; the plan's size allows {row['rounds']}")
    if not problems:
        return None
    size = (ctx.plan or {}).get("size") or "unknown"
    return {"finding": "; ".join(problems) + ".",
            "fix": "run only the commands the selector prints for the files that changed; or the work owner can answer "
                   f"y to pass this one, or move the plan to a larger row of the ladder's Allowance table (size {size} "
                   "now)"}


FIND_WRITES = ("-delete", "-exec", "-execdir")


def git_writes(args, defaults):
    try:
        sub = args[judge_module.git_options(args, {})] if args else ""
    except (judge_module.Blocked, IndexError):
        return "runs git with options that change its set-up"
    return f"runs git {sub}" if sub in defaults.get("gitWriteVerbs", []) else None


def plain_words(args):
    return [a for a in args if not a.startswith("-")]


def target_directory(args):
    """The folder named by `-t DIR`, `-tDIR`, `-rt DIR`, `--target-directory DIR` or `--target-directory=DIR`."""
    for i, arg in enumerate(args):
        if arg.startswith("--target-directory="):
            return arg.partition("=")[2]
        if arg == "--target-directory" or re.fullmatch(r"-[A-Za-z]*t", arg):
            return args[i + 1] if i + 1 < len(args) else None
        if re.match(r"-[A-Za-z]*t.", arg) and not arg.startswith("--"):
            return arg.partition("t")[2]
    return None


def written_paths(name, args):
    """The paths a write command changes, as far as its words show them (None: can't tell, so not free)."""
    words = plain_words(args)
    if name in ("chmod", "chown"):
        return words[1:]
    if name in ("cp", "install", "ln"):   # only the destination changes
        return [target_directory(args)] if target_directory(args) else words[-1:]
    if name == "dd":
        return [w[3:] for w in words if w.startswith("of=")]
    if name == "sed":
        return words if any(a in ("-e", "-f", "--expression", "--file") for a in args) else words[1:]
    if name == "find":
        start = []
        for a in args:
            if a.startswith(("-", "(", "!")):
                break
            start.append(a)
        return start
    return words


def program_writes(name, args, ctx):
    """Why one program with its arguments is not read-only, or None. A write to a free place (the temporary
    folder, the data folder, the session's scratchpad) is not a write to the project."""
    defaults = ctx.defaults

    def into_free_places(why):
        paths = written_paths(name, args)
        return None if paths and all(ctx.is_free_path(p) for p in paths) else why

    if name in defaults.get("writeCommands", []):
        return into_free_places(f"runs {name}")
    if name == "sed" and any(a.startswith("-i") or a == "--in-place" for a in args):
        return into_free_places("runs sed -i")
    if name == "find" and any(a in FIND_WRITES for a in args):
        return into_free_places(f"runs find {next(a for a in args if a in FIND_WRITES)}")
    if name in defaults.get("packageManagers", []) and any(a in defaults.get("installCommands", []) for a in args):
        return f"runs {name} to change what is installed"
    return git_writes(args, defaults) if name == "git" else None


def writes(ctx):
    """Why the command is not read-only, or None (judged by the programs it runs and the files it redirects to)."""
    redirect = next((t for t in REDIRECT.findall(unquoted(ctx.command))
                     if t != "/dev/null" and not ctx.is_free_path(t)), None)
    if redirect:
        return f"redirects output into {redirect}"
    try:
        commands = simple_commands(ctx.command, ctx.cwd or None)
    except Unreadable as reason:
        commands = reason.commands
    for words in commands:
        program, args, _ = command_word(words)
        why = program_writes(os.path.basename(program or ""), args, ctx)
        if why:
            return why
    return None


@check()
def read_only_roles(ctx):
    if not ctx.is_bash or not ctx.agent_id:
        return None
    given = ctx.event.get("agent_type")
    if ctx.first_use("agent_type", given):
        note = ctx.warn_only("the hook input names no agent_type for a subagent's call, so its role is read from the "
                             "brief's link when there is one.")
        if not given and not ctx.state["agents"].get(ctx.agent_id):
            return note
    name = base_role(given or ctx.state["agents"].get(ctx.agent_id, {}).get("role"))
    if name not in ctx.defaults.get("readOnlyRoles", []):
        return None
    why = writes(ctx)
    if not why:
        return None
    return {"finding": f"the {name} may only read, and this command {why}.",
            "fix": "report what is needed to the main session instead"}


def prefetch(ctx):
    """Before the lock: the fingerprints and the file list a check command's judgment needs."""
    if ctx.is_bash:
        for _run, matched in ctx.check_runs():
            ctx.fingerprint([g for g, _ in matched])
