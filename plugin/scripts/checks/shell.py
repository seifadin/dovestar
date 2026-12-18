"""Checks of the shell stage: before a Bash command."""
import json
import os
import re

import context_cost
import plan_file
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
    if name in ("cp", "install", "ln", "rsync", "scp"):   # only the destination changes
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


def option_values(args, letter, longs=()):
    """Every value of a short option (`-o x`, `-ox`, or grouped as in `-sSLo x`) or of its long names
    (`--output x`, `--output=x`)."""
    found, i = [], 0
    while i < len(args):
        a = args[i]
        nxt = args[i + 1] if i + 1 < len(args) else None
        if a in longs:
            found += [nxt] if nxt is not None else []
            i += 1
        elif any(a.startswith(n + "=") for n in longs):
            found.append(a.partition("=")[2])
        elif a.startswith("-") and not a.startswith("--") and letter in a[1:]:
            rest = a[1:].partition(letter)[2]
            if rest:
                found.append(rest)
            elif nxt is not None:
                found.append(nxt)
                i += 1
        i += 1
    return found


def short_flags(args):
    """The letters of every single-dash group (`-czf` gives c, z, f)."""
    return "".join(a[1:] for a in args if a.startswith("-") and not a.startswith("--"))


def tar_writes(args):
    flags = short_flags(args) + (args[0] if args and not args[0].startswith("-") else "")
    if "x" in flags or "--extract" in args or "--get" in args:
        return "runs tar to extract", [(option_values(args, "C", ("--directory",)) or ["."])[-1]]
    if "c" in flags or "--create" in args:
        archive = (option_values(args, "f", ("--file",)) or [None])[0]
        if archive is None and args and not args[0].startswith("-") and "f" in args[0] and len(args) > 1:
            archive = args[1]   # old style: "tar czf ARCHIVE …"
        if archive == "-":
            return None   # the archive goes to standard output
        return "runs tar to create an archive", [archive or "-"]
    return None


def curl_writes(args):
    paths = option_values(args, "o", ("--output",))
    if "O" in short_flags(args) or "--remote-name" in args or "--remote-name-all" in args:
        paths.append(".")
    paths = [p for p in paths if p != "-"]
    return ("runs curl to save a file", paths) if paths else None


def wget_writes(args):
    out = option_values(args, "O", ("--output-document",))
    if out and all(o == "-" for o in out):
        return None
    return "runs wget", [o for o in out if o != "-"] or ["."]


def code_and_files(args, code_letters, value_letters, in_place):
    """The plain words of a perl or awk command that are files: the code (after `-e`, or the first plain word when
    no option gave it) is not one, nor the values of the options that take one."""
    files, given, i = [], False, 0
    while i < len(args):
        a = args[i]
        if a.startswith("-") and not a.startswith("--") and len(a) > 1:
            for k, ch in enumerate(a[1:]):
                rest = a[k + 2:]
                if ch in in_place:
                    break   # the rest is a backup suffix
                if ch in code_letters or ch in value_letters:
                    given = given or ch in code_letters
                    i += 0 if rest else 1   # the value is the rest of the group, or the next word
                    break
        elif not a.startswith("-") and not re.fullmatch(r"[A-Za-z_]\w*=.*", a):
            files.append(a)
        i += 1
    return files if given else files[1:]


def perl_writes(args):
    def edits(a):
        group = a[1:]
        stop = min([group.index(c) for c in "eEIMm" if c in group] or [len(group)])
        return a.startswith("-") and not a.startswith("--") and "i" in group[:stop]
    if not any(edits(a) for a in args):
        return None
    return "runs perl -i", code_and_files(args, "eE", "IMmx", "i") or ["-"]


def awk_writes(args):
    in_place = any(a in ("-iinplace", "--include=inplace") or (a in ("-i", "--include") and n == "inplace")
                   for a, n in zip(args, [*args[1:], ""]))
    if not in_place:
        return None
    rest = [a for a in args if a not in ("inplace", "-iinplace", "--include=inplace")]
    rest = [a for a in rest if a not in ("-i", "--include")]
    return "runs awk -i inplace", code_and_files(rest, "f", "vF", "") or ["-"]


# Programs whose writing depends on their options: each gives (why, the paths it writes), or None when this use
# writes nothing. An interpreter's own code (python3 -c, node -e) is not read: what it writes can't be told from
# its words.
OPTION_WRITERS = {"tar": tar_writes, "curl": curl_writes, "wget": wget_writes, "perl": perl_writes,
                  "awk": awk_writes, "gawk": awk_writes}


def find_writes(args, defaults):
    """Why find writes through a program it runs: every program -exec or -execdir runs must only read."""
    for i, a in enumerate(args):
        if a in ("-exec", "-execdir"):
            ran = os.path.basename(args[i + 1]) if i + 1 < len(args) else ""
            if ran not in defaults.get("readOnlyCommands", []):
                return f"runs find {a} {ran}".rstrip()   # what that program writes can't be told
    return None


def scratch(ctx, path):
    """A free place written out in full: a relative path never counts, whatever folder the hook runs in."""
    return bool(path) and os.path.isabs(path) and ctx.is_free_path(path)


def program_writes(name, args, ctx):
    """Why one program with its arguments is not read-only, or None. A write to a free place (the temporary
    folder, the data folder, the session's scratchpad) is not a write to the project."""
    defaults = ctx.defaults

    def into_free_places(why):
        paths = written_paths(name, args)
        return None if paths and all(scratch(ctx, p) for p in paths) else why

    if name in defaults.get("writeCommands", []):
        return into_free_places(f"runs {name}")
    if name == "sed" and any(a.startswith("-i") or a == "--in-place" for a in args):
        return into_free_places("runs sed -i")
    if name == "find" and any(a in FIND_WRITES for a in args):
        return find_writes(args, defaults) or (into_free_places("runs find -delete") if "-delete" in args else None)
    if name in OPTION_WRITERS:
        found = OPTION_WRITERS[name](args)
        return found and (None if all(p and scratch(ctx, p) for p in found[1]) else found[0])
    if name in defaults.get("packageManagers", []) and any(a in defaults.get("installCommands", []) for a in args):
        return f"runs {name} to change what is installed"
    return git_writes(args, defaults) if name == "git" else None


def writes(ctx):
    """Why the command is not read-only, or None (judged by the programs it runs and the files it redirects to). A
    scratch place counts only when written out in full: a path through a variable or a folder change is not
    followed, and a relative path never counts (decision 0024 lists why: each way of reading one had a way around
    it)."""
    redirect = next((t for t in REDIRECT.findall(unquoted(ctx.command))
                     if t != "/dev/null" and not scratch(ctx, t)), None)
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
            "fix": "report what is needed to the main session instead; for a scratch file, write it under /tmp by its "
                   "full path, written out (no variable, folder change or relative path)"}


# A command that writes a plan: a simple command the line runs (the shell reader's, so a heredoc's text or a quoted
# word is not one) whose word before "write" names the plan tool, or is a variable (P=…/plan_file.py; python3 $P write).
PLAN_TOOL = re.compile(r"plan_fil")
WRITE_WORD = re.compile(r"\bwrite\b")
FROM_FILE = re.compile(r"--from(?:=|\s+)(?:'([^']+)'|\"([^\"]+)\"|([^\s;&|<>()]+))")
PLAN_FILE_LIMIT = 1_000_000   # bytes: a plan is small; anything larger is not read
TURNS = re.compile(r"\"turns\"\s*:\s*(\d+)")
NO_SOURCE = ""   # a plan write that names no --from file
PLAN_RUNNERS = {"plan_file.py", "env", "uv", "uvx"}   # programs that run the plan tool, beside any python3.x


def plan_sources(ctx):
    """For each plan write the command runs, the --from it names (NO_SOURCE when none), in order. A line the shell
    reader can't read is judged on its text: any --from in it, when it names the tool and "write"."""
    try:
        commands = simple_commands(ctx.command, ctx.cwd)
    except Unreadable:
        if not (PLAN_TOOL.search(ctx.command) and WRITE_WORD.search(ctx.command)):
            return []
        found = list(FROM_FILE.finditer(ctx.command))
        return [next((g for g in found[-1].groups() if g), NO_SOURCE) if found else NO_SOURCE]
    sources = []
    for words in commands:
        program, _args, _ = command_word(words)
        base = os.path.basename(program or "")
        if base not in PLAN_RUNNERS and not re.fullmatch(r"python[\d.]*", base):
            continue   # an echo, a grep or a cat that only names the tool writes no plan
        at = next((i for i, w in enumerate(words) if w == "write" and i > 0
                   and (PLAN_TOOL.search(words[i - 1]) or words[i - 1].startswith("$"))), None)
        if at is None:
            continue
        rest = words[at + 1:]
        source = next((w[len("--from="):] for w in rest if w.startswith("--from=")), None)
        if source is None and "--from" in rest and rest.index("--from") + 1 < len(rest):
            source = rest[rest.index("--from") + 1]
        sources.append(source or NO_SOURCE)
    return sources


def new_plan(source, ctx):
    """The plan being written, from its --from file (a regular file of a plan's size), else None."""
    if not source or source in ("-", "/dev/stdin"):
        return None
    path = source if os.path.isabs(source) else os.path.join(ctx.cwd or ".", source)
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > PLAN_FILE_LIMIT:   # no devices, pipes or huge files
            return None
        with open(path, encoding="utf-8-sig") as f:
            plan = json.load(f)
        return plan if isinstance(plan, dict) else None
    except (OSError, ValueError, RecursionError):
        return None


def new_plan_turns(ctx, plan):
    """The turns estimate of the plan being written: from its file, else from the command's own text (a plan given
    inline), else None."""
    turns = (plan.get("estimate") or {}).get("turns") if plan and isinstance(plan.get("estimate"), dict) else None
    if isinstance(turns, int) and not isinstance(turns, bool) and turns > 0:
        return turns
    inline = TURNS.search(ctx.command)
    return int(inline.group(1)) if inline else None


def rewrites_work_in_hand(ctx, plan):
    """A rewrite of the confirmed plan's own work: the new plan keeps every file the confirmed one holds (a plan in
    hand that holds no file can't show that, so what follows it counts as new work)."""
    held = plan_file.listed_files(ctx.plan)
    return plan_file.is_confirmed(ctx.plan) and plan is not None and bool(held) and held <= plan_file.listed_files(plan)


def new_work_turns(ctx):
    """For a main-session command that writes a plan for new work: its turns estimate, or 0 when it can't be read.
    None for anything else: another command, an agent, a search that names the tool, or a rewrite that widens the
    work in hand."""
    found = new_work(ctx)
    return None if found is None else found[1]


def new_work(ctx):
    """(the new plan or None, its turns or 0) for a main-session command that writes a plan for new work; None for
    anything else (see new_work_turns)."""
    if not ctx.is_bash or ctx.agent_id:
        return None
    sources = plan_sources(ctx)
    if not sources:
        return None   # no command here writes a plan (a search, a heredoc that only mentions it)
    if sources[-1] == NO_SOURCE and not TURNS.search(ctx.command):
        return None
    plan = new_plan(sources[-1], ctx)
    if rewrites_work_in_hand(ctx, plan):
        return None
    return plan, new_plan_turns(ctx, plan) or 0


@check()
def handoff_before_new_work(ctx):
    """Before the main session writes a new plan, whether a handoff to a fresh session would cost less than going
    on with this context (context_cost.py). y lets this plan be written here once; anything else
    leaves it stopped. Without a transcript, prices or a turns estimate, it says what it can't measure and lets
    the work go on."""
    turns = new_work_turns(ctx)
    if turns is None:
        return None
    if turns == 0:
        return ctx.warn_only("the new plan's turns estimate can't be read, so the cost of a handoff can't be "
                             "weighed against staying.", "give the plan an estimate.turns")
    measured = context_cost.measure(ctx.event.get("transcript_path"))
    row = context_cost.model_row(ctx.profile.get("models"), measured["model"]) if measured else None
    verdict = context_cost.judge(measured, row, turns, ctx.defaults.get("handoffCost", {}))
    if verdict["handoff"] is None:
        return ctx.warn_only(f"whether to hand off before this new work can't be judged: {verdict['reason']}.")
    if not verdict["handoff"]:
        return None
    return {"finding": f"new work is about to start on a large context: {verdict['reason']}.",
            "fix": "write a handoff (the handoff skill) and continue in a fresh session; or the work owner can "
                   "answer y to write this plan here"}


LEVEL_ORDER = ("lite", "entry", "middle", "top")


def level_needed(plan):
    """The main session's level a plan calls for (decision 0024): middle for size M or L or any high-risk part,
    entry otherwise. Top is never called for: it runs only on the work owner's yes."""
    high = any(isinstance(p, dict) and p.get("risk") == "high" for p in plan.get("parts") or [])
    return "middle" if high or plan.get("size") in ("M", "L") else "entry"


def level_of(models, model):
    """The level whose model the session runs (its ID, or an ID it starts with), or None."""
    matches = [(len(row["model"]), level) for level, row in (models or {}).items()
               if isinstance(row, dict) and isinstance(row.get("model"), str) and row["model"]
               and isinstance(model, str) and (model == row["model"] or model.startswith(row["model"]))]
    return max(matches)[1] if matches else None   # the longest ID wins: claude-opus-5-5 before claude-opus-5


@check()
def model_fits_work(ctx):
    """Before new work starts, whether the main session's model fits it (decision 0024): a note when it runs a level
    above what the plan calls for, or below it. The model comes from the session's transcript, else from the plan's
    own mainModel. Nothing is said when either can't be told: the note is only worth showing when it is right."""
    found = new_work(ctx)
    plan = found[0] if found else None
    if not plan or plan.get("size") not in plan_file.SIZES:
        return None
    measured = context_cost.measure(ctx.event.get("transcript_path"))
    model = (measured or {}).get("model") or plan.get("mainModel")
    models = ctx.profile.get("models") or {}
    running, needed = level_of(models, model), level_needed(plan)
    if running not in LEVEL_ORDER or running == needed:   # unknown, or a level of the project's own naming
        return None
    named = (models.get(needed) or {}).get("model", needed)
    why = f"size {plan.get('size')}" + (", with a high-risk part" if needed == "middle" and plan.get("size") in
                                         ("XS", "S") else "")
    if running == "top":
        return ctx.warn_only(f"the session runs {model}, the top level, which runs only on the work owner's yes; this "
                             f"work ({why}) calls for {needed} ({named}).",
                             "ask the work owner, or start the work in a chat on the level it calls for")
    if LEVEL_ORDER.index(running) > LEVEL_ORDER.index(needed):
        return ctx.warn_only(f"the session runs {model} ({running}); this work ({why}) calls for {needed} ({named}), "
                             "which costs less per token.",
                             f"start the work in a chat on {named}, before it begins (a switch mid-chat re-reads the "
                             "whole conversation without the cache)")
    return ctx.warn_only(f"the session runs {model} ({running}); this work ({why}) calls for {needed} ({named}).",
                         f"start the work in a chat on {named}, before it begins")


def prefetch(ctx):
    """Before the lock: the fingerprints and the file list a check command's judgment needs."""
    if ctx.is_bash:
        for _run, matched in ctx.check_runs():
            ctx.fingerprint([g for g, _ in matched])
