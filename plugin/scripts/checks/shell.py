"""Checks of the shell stage: before a shell command (Bash, or Monitor, which runs one in the background). A PowerShell
command is judged by the release guard and the data folder guard only (powershell.py)."""
import contextlib
import hashlib
import json
import os
import re
import shlex

import approval
import conditions
import context_cost
import estimates
import hosts
import levels
import limits
import plan_file
import powershell
import program_code
import reading
import release_guard as judge_module
import team_sizing
from data_guard import DATA_VARIABLE, ENTRY_LOADED, ENTRY_STARTED, HOOK_ENTRIES, RUNS_TEXT, DataGuard
from guard_context import MAIN, PROTECTED
from hook_support import base_role, data_folder
from hosts.port import POWERSHELL
from shell_commands import (
    SUB,
    Unreadable,
    command_word,
    has_other_ways,
    other_ways,
    plain_words,
    simple_commands,
    texts_read,
)
from shell_pipelines import PIPED, pipelines, run_text
from shell_writes import DOUBT, RAW, shell_targets, writes

from checks import check
from checks.prompt import open_lines
from checks.write import ahead_note, start_building


@check(fail_closed=True, override=False)
def release_guard(ctx):
    reason = judge_module.judge(ctx.event)
    return {"finding": reason, "fix": None} if reason else start_missed(ctx)


def by_reader(ctx):
    return bool(ctx.agent_id) and base_role(ctx.event.agent_role) == reading.ROLE


@check(fail_closed=True, override=False)
def reader_only_answers(ctx):
    """The reader of the work owner's answer runs the one command that gives its verdict."""
    if not by_reader(ctx) or reading.SAID.fullmatch(ctx.command.strip()):
        return None
    return {"finding": "the reader only gives its verdict.", "fix": "run one of the three commands in the brief"}


@check()
def confirm_by_reading(ctx):
    """The plan is confirmed when the reader's own command says that the work owner's message approves it. The host
    names the agent that runs a command, so no other caller can say it; the message, the plan and any question must
    still be the ones it was started for, and the first verdict is the only one."""
    said = reading.SAID.fullmatch(ctx.command.strip()) if by_reader(ctx) else None
    given = ctx.state["reading"]
    if not said or not given or ctx.event.agent_role != reading.AGENT or \
            ctx.agent_id in ctx.state["readers"].get("ended", []):   # one that ended can be spoken to again
        return None
    ctx.state["reading"] = {}
    last, pending = ctx.state["lastWords"], ctx.state.get("pending")
    same = ctx.plan and ctx.plan.get("state") == "planned" and given.get("plan") == reading.plan_digest(ctx.plan) and \
        last.get("prompt") == given.get("prompt") and reading.digest(str(last.get("text"))) == given.get("words")
    if said.group(1) != "approves" or not same or \
            (pending and pending.get("check") not in ctx.defaults.get("readyChecks", [])):
        return {"note": "Dovestar: nothing is confirmed by this reading."}
    approval.confirm(ctx, given["prompt"], open_lines(ctx) or ())
    ctx.plan["confirmedBy"]["reading"] = given["words"]
    ctx.state["pending"] = None
    return {"note": "Dovestar: the plan is recorded as confirmed by the work owner's message, as a separate reader "
                    "read it."}


def start_missed(ctx):
    """A note when no finished run of the start hook is recorded for the host's process: git's own setting that turns
    pushes off may then be missing from its commands (decision 0043). Said to whoever runs the first command, once, but
    again at each change between two processes open on one chat. Said here and not at the message, whose hook can end
    before the start hook has written its lines. Nothing is said where the last recorded start wrote none (none was
    ever recorded, pushes are on, or the host gave no file), or where the host's process can't be told."""
    known = ctx.state["hostProcess"]
    running = hosts.current().process() if known and os.environ.get("DOVESTAR_ALLOW_PUSH") != "1" else None
    if running in (None, known):
        return None
    ctx.after_allow.append(lambda: ctx.state.__setitem__("hostProcess", running))
    return {"note": "Dovestar: no finished run of the start hook is recorded since Claude Code last started, so git's "
                    "own 'pushes are off' setting may be missing from this session's commands. The release guard still "
                    "reads each command, but a push hidden in a program can get past it: run no program that might "
                    "push."}


CODE_WRITES = re.compile(r"\bopen\s*\([^)]*['\"][rb+]*[wax]|write_(?:text|bytes)|json\.dump\(|unlink|rmtree|shutil"
                         r"|\bos\.(?:remove|rename|replace)|(?:write|append|copy|rename|rm)(?:File)?(?:Sync)?\(|\brm\b")


def may_not_write(ctx):
    """Whether this caller may not change the project now: a read-only role never, anyone else before the plan's yes."""
    return reads_only(ctx) or not plan_file.is_confirmed(ctx.plan)


def reads_only(ctx):
    """The caller's role when it is one that only reads (defaults' readOnlyRoles), else None. The role is the hook
    input's agent type, else the one recorded when the agent was started: an agent started with no Owner line has no
    record. Such a role's check runs are its own exploration, counted apart from the sprint's (state roleRuns)."""
    if not ctx.agent_id:
        return None
    name = base_role(ctx.event.agent_role or (ctx.agent_link() or {}).get("role"))
    return name if name in ctx.defaults.get("readOnlyRoles", []) else None


def program_touches(ctx, guard):
    """Why a program on the line may not run: it starts a command the folder's guard stops (a hook's stage run by
    hand, say), or its code names the records' own path and holds a call that writes. One that only reads passes."""
    here = ctx.cwd or ctx.project_dir
    try:
        for where, line in program_code.lines_started(ctx.command, here):
            why = guard.judge(line, here)
            if why:
                return f"{where} starts a command that may not run: {why}"
        for code in program_code.codes(ctx.command, here):
            loads = ENTRY_LOADED.search(code.text) or ("guard_engine" in code.text and RUNS_TEXT.search(code.text))
            loaded = loads and (DATA_VARIABLE in code.text or not python_on_trial(ctx, guard))
            if loaded or (ENTRY_STARTED.search(code.text) and DATA_VARIABLE not in code.text + ctx.command):
                guard.fix = (f"the host runs the hooks; to try one from a program, write {DATA_VARIABLE}=/tmp/... "
                             "out directly in front of every python command on the line, and leave that variable out "
                             "of the code")
                return f"{code.where} runs the hooks' own entry, which could record an answer nobody gave"
            named = next((p for p in protected_paths(ctx) if p in code.text), None)
            if named and CODE_WRITES.search(code.text):
                return f"{code.where} names {named} and writes"
    except Unreadable:
        return None   # the release guard stops a line that can't be read
    return None


def python_on_trial(ctx, guard):
    """Whether each Python the line runs (a script by its own path too) has a data folder directly in front of it."""
    here = ctx.cwd or ctx.project_dir
    runs = [words for words in simple_commands(ctx.command, here)
            if re.match(r"(?:python|pypy|uvx?$)", command_word(words)[0])
            or program_code.interpreter(program_code.program_of(words)[0]) == program_code.PYTHON
            or any(c.family == program_code.PYTHON for c in program_code.of_command(words, [], None, here))]
    return bool(runs) and all(guard.on_trial(guard.handed_folder(words), here) for words in runs)


def protected_paths(ctx):
    return [os.path.join(base, name) for base in {ctx.data_dir, os.path.realpath(ctx.data_dir)} for name in PROTECTED]


def doubt(ctx, held):
    """The question about a script's doubt (decision 0046). His yes covers what was read (held: the scripts and the code
    of the programs they run, in each way the line can be read), in the folder it runs in; one given for anything else
    is dropped."""
    read = hashlib.sha256(json.dumps([ctx.cwd or ctx.project_dir, *held]).encode()).hexdigest()
    ctx.state["passes"] = [p for p in ctx.state["passes"]
                           if p.get("check") != ctx.check_name or p.get("scripts") == read]
    return {"ask": True, "holds": {"scripts": read},
            "covers": "this command once, while the scripts that could be read stay as they are",
            "finding": "a script this command runs holds a pattern that could stand for the folder of the guards' own "
                       "records. Reading it can't tell whether it touches them, and it may change or delete them. "
                       "A file it finds only while it runs is not read.",
            "fix": "answer y only if you trust the script; or leave it out"}


def read_one_way(ctx, guard, where):
    """The line judged as the reading in hand takes it: (why it is refused, or None; its fix; whether a doubt stays)."""
    why = guard.judge(ctx.command, where)
    doubted, fix = bool(why) and guard.in_doubt(ctx.command, where) is not None, guard.fix
    if why and not doubted:
        return why, fix, False
    harder = program_touches(ctx, guard)
    if harder:
        return harder, guard.fix, False
    return None, None, doubted


def everything_read(command, where):
    """The scripts' texts a line runs, the code of its programs, and the same for each line those programs start."""
    lines, held = [command], []
    with contextlib.suppress(Unreadable):
        lines += [line for _, line in program_code.lines_started(command, where)]
    for line in lines:
        held.append(line)
        with contextlib.suppress(Unreadable):
            held += texts_read(line, where) or []
            held += [code.text for code in program_code.codes(line, where)]
    return held


@check(fail_closed=True, override=False)
def guard_data_protected_shell(ctx):
    """A command may not name the plugin's data folder, where the guards keep their own records, except to run
    plan_file.py or guard_state.py (by their real path in the scripts folder), to read (a read-only command), or to
    keep a named open-points or errors.log path: a redirect, rm, find, rsync or an interpreter could confirm a plan
    or answer a question. data_guard.py says what it reads and what it can't."""
    if ctx.event.kind == POWERSHELL:
        entry = powershell.names_entry(ctx.command, HOOK_ENTRIES)
        if entry:
            return {"finding": f"this PowerShell command names the hooks' own entry ({entry}): a stage run by hand "
                               "could record an answer nobody gave.",
                    "fix": "the host runs the hooks; read the file with Bash"}
        named = powershell.names_folder(ctx.command, (ctx.data_dir, os.path.realpath(ctx.data_dir)))
        return {"finding": f"this PowerShell command names the plugin's data folder ({named}), which it may not touch.",
                "fix": "run the plugin's own tools, or read the file, through the Bash tool"} if named else None
    if not ctx.is_bash:
        return None
    default = (os.path.normpath(ctx.data_dir) == os.path.normpath(data_folder())
               and not os.environ.get("CLAUDE_PLUGIN_DATA"))
    guard = DataGuard(ctx.data_dir, ctx.defaults, os.path.dirname(os.path.dirname(os.path.abspath(__file__))), default)
    where = ctx.cwd or ctx.project_dir
    why, fix, doubted = read_one_way(ctx, guard, where)
    if not why and has_other_ways(ctx.command, where):   # a second reading can only stop more, or add a doubt
        with other_ways():
            why, fix, also = read_one_way(ctx, guard, where)
        doubted = doubted or also
    if not why and doubted:
        held = everything_read(ctx.command, where)
        with other_ways():
            held += everything_read(ctx.command, where)
        return doubt(ctx, held)
    if not why:
        return None
    return {"finding": f"{why}; the guards' own records (the plans, the state files, the integrity file) are written "
                       "only by the hooks and the plan_file.py and guard_state.py tools.",
            "fix": fix or (
                "use plan_file.py or guard_state.py for the plan and the counts; read with cat or grep; keep the "
                "open-points list by a named file inside open-points/")}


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


def inside(folder, root):
    folder, root = os.path.realpath(folder), os.path.realpath(root)
    return folder == root or folder.startswith(root + os.sep)


REHEARSAL_LINE = re.compile(r"^\s*cd\s+(\S+)\s*&&(.*)$", re.DOTALL)
# What makes a rehearsal line doubtful: another command separator, a substitution, a background job, a parent
# folder, or anything that moves to another folder (a cd, or a program's own folder option, joined or not).
OTHER_CONTROL = re.compile(r"[;|()`\n]|\$\(|(?<!&)&(?!&)|\.\.|\b(?:cd|pushd|popd)\b"
                           r"|(?:^|\s)(?:--(?:chdir|directory|dir|cwd|prefix|git-dir|work-tree|root)\b|-C)")


def names_path(command, path):
    """Whether a line names a path as a whole: followed by a separator, a quote or its end, not as the start of a
    longer name (a clone beside the project, named after it with a suffix)."""
    return re.search(re.escape(path) + r"(?=$|[/\s'\";&|)])", command) is not None


def rehearsal_line(ctx):
    """Whether the whole line is the delivery rehearsal's, in its fresh clone: the plan is delivering, and the line
    runs in one folder outside the project, either from its start (no `cd` in it) or after one leading `cd <folder>
    &&` whose folder exists, followed only by `&&`-joined commands that name nothing of the project and move nowhere
    else. Anything else is judged as a run here: a doubtful line is counted, never let through."""
    if (ctx.plan or {}).get("state") != "delivering":
        return False
    root = os.path.realpath(ctx.project_dir)
    if names_path(ctx.command, root) or names_path(ctx.command, os.path.normpath(ctx.project_dir)):
        return False
    start = ctx.cwd or ctx.project_dir
    found = REHEARSAL_LINE.match(ctx.command)
    if found is None:
        return not inside(start, ctx.project_dir) and not OTHER_CONTROL.search(ctx.command)
    folder, rest = found.group(1), found.group(2)
    if OTHER_CONTROL.search(rest) or any(c in folder for c in "$`~\\'\""):
        return False
    target = os.path.normpath(os.path.join(start, folder))
    return os.path.isdir(target) and not inside(target, ctx.project_dir)


@check()
def full_set_once(ctx):
    """The profile's full set of checks runs once, at delivery; before that only what the selector prints for the
    changed files. A command that is in the full set and in no Checks-by-path rule is the full set's own. The plan
    is delivering before the rehearsal runs (the run skill), so the rehearsal's own full set is not flagged."""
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


def count_run(ctx, run, role=None):
    if role:
        ctx.state["roleRuns"][role] = ctx.state["roleRuns"].get(role, 0) + 1
    else:
        ctx.state["checkRuns"][run] = ctx.state["checkRuns"].get(run, 0) + 1


def one_check(matched):
    """The key a run is counted under: a command that takes one file per run ({file}) counts once per line for all
    its files, as the selector prints one such command per changed file for one check."""
    return next((c for _, c in matched if "{file}" in c), None)


def past_estimate(ctx, kind, value):
    """The plan's own likely estimate for a count, when the value goes past it (a note, inside the range)."""
    points = estimates.three_points((ctx.plan.get("estimate") or {}).get(kind)) if ctx.plan else None
    return points[1] if points and value > points[1] else None


def against_top(ctx, total):
    """(past the top, notes) for this many check runs and the rounds run so far."""
    over, notes = [], []
    cap, who = ctx.limit("checkRuns", "checkRuns")
    if cap is not None and total > cap:
        over.append(f"this would be check run {total}; {who} is {cap}")
    elif past_estimate(ctx, "checkRuns", total) is not None:
        notes.append(f"check run {total} goes past the plan's estimate of {past_estimate(ctx, 'checkRuns', total)}")
    cap, who = ctx.limit("rounds", "rounds")
    rounds = ctx.counts()["rounds"]
    if cap is not None and rounds > cap:
        over.append(f"{rounds} re-check rounds have run; {who} is {cap}")
    return over, notes


@check()
def check_run_budget(ctx):
    """Check runs and rounds against the top of the plan's range (estimates.py), or the confirmed worst case when
    that is higher: inside it, a run past the plan's own estimate gets a note; past it, the work owner is asked
    once for the plan. (A run that repeats a pass is refused before this: repeat_run_reused.) A read-only role's own
    runs are counted apart and not judged: running checks is its work. So is the delivery rehearsal's line, in its
    fresh clone while the plan is delivering: one delivery step, however many checks it runs."""
    runs = ctx.check_runs() if ctx.is_bash else []
    if not runs:
        return None
    if rehearsal_line(ctx):
        ctx.after_allow.append(lambda: ctx.state.__setitem__("rehearsalRuns", ctx.state.get("rehearsalRuns", 0) + 1))
        return None
    role = reads_only(ctx)
    keys = []
    for run, matched in runs:
        key = one_check(matched) or run
        if key not in keys:
            keys.append(key)
    for key in keys:
        ctx.after_allow.append(lambda k=key: count_run(ctx, k, role))
    if role:
        return None
    over, notes = against_top(ctx, ctx.counts()["checkRuns"] + len(keys))
    fix = "run only the commands the selector prints for the files that changed"
    if over:
        return ctx.ask_past_top("; ".join(over) + ".", fix)
    return ctx.warn_only("; ".join(notes) + ".") if notes else None


@check()
def repeat_run_reused(ctx):
    """A check that already passed in the same folder on this exact working tree is not run again: its result
    stands, as a test cache reuses a result whose inputs haven't changed (decision 0026). The tree is the whole
    working tree as git sees it (guard_context.tree_fingerprint); the check is its words, environment assignments
    included. Where the profile's command takes files, each file is a sub-check: a run naming files already passed
    is refused with the command for the rest; where the profile says exactly what a file's result depends on (inputs,
    decision 0038), it stands until that file or one of those changes, whatever else did. Not judged: a line that is
    more than a plain `&&` chain, what one command runs inside (npm run check, the tests inside one file), files git
    ignores (installed packages) and the environment beyond the line's own assignments; a run that must go again for
    those is the tester's, whose runs aren't judged, or the delivery rehearsal's. Denied with no question: Claude reuses
    the result."""
    units = ctx.repeat_units() if ctx.is_bash else None
    if not units or reads_only(ctx) or (ctx.plan or {}).get("state") == "delivering" or rehearsal_line(ctx):
        return None
    for unit in units:
        shown = shlex.join(unit["words"])
        if not unit["files"]:
            tree = ctx.result_mark(unit)
            if tree is not None and ctx.state["passed"].get(unit["key"]) == tree:
                return {"finding": f"`{shown}` already passed here on this exact working tree, so its result stands.",
                        "fix": "reuse that result; run a check again only after something it checks changed"}
            continue
        done = ctx.state.setdefault("passedFiles", {}).get(unit["key"], {})
        marks = {f: ctx.result_mark(unit, f) for f in unit["files"]}
        already = [f for f in unit["files"] if marks[f] is not None and done.get(f) == marks[f]]
        if already:
            rest = [f for f in unit["files"] if f not in already]
            command = shlex.join([*unit["prefix"], *rest, *unit["suffix"]])
            same = "exact working tree" if unit["inputs"] is None else "same file and settings"
            return {"finding": f"`{shown}` names {', '.join(already)}, already passed by this check here on this "
                               f"{same}.",
                    "fix": f"run only `{command}`" if rest else
                           "reuse those results; run a check again only after something it checks changed"}
    return None


@check(fail_closed=True)
def ready_gate_shell(ctx):
    """The write gates for a command line (decision 0029): a file in the project that the line writes, by a redirect
    or a write program, waits for the plan's confirmation as an edit does, and a plan started on approval ahead
    keeps to the files approved. Free places (the temporary folder, the scratchpad) are not the project. A target
    whose name can't be read whole (a quoted name the reader cut at a space, a variable or a command's output) is
    judged as a project file, and so is the project folder itself, a folder above it, or a target left in doubt by a
    folder change, a link made on the same line, or xargs (shell_writes.shell_targets)."""
    if not ctx.is_bash:
        return None
    targets = shell_targets(ctx)
    doubts = [t for t, how in targets if how == DOUBT]
    paths, unread, whole = [], [], []   # absolute, so each is read once from the call's folder
    root = os.path.realpath(ctx.project_dir)
    for target, how in (t for t in targets if t[1] != DOUBT):
        word = target
        if how == RAW:   # a redirect's target as written: its quotes come off here
            try:
                words = plain_words(target)
            except ValueError:   # a quoted name cut at a space: what it names can't be told
                words = []
            word = words[0] if len(words) == 1 else None
        if word is None or "\0" in word or any(m in word for m in ("$", "`", SUB)):   # unreadable, or a value
            unread.append(target)
            continue
        path = os.path.normpath(os.path.join(ctx.cwd or ctx.project_dir, os.path.expanduser(word)))
        real = os.path.realpath(path)
        if real == root or root.startswith(real.rstrip(os.sep) + os.sep):   # the project folder, or one above it
            whole.append(word)
        elif not ctx.is_free_path(path) and ctx.relpath(path):
            paths.append(path)
    rels = [ctx.relpath(p) for p in paths] + [f"{t} (a name that can't be read whole)" for t in unread] + \
        [f"{w} (the project folder, or a folder above it)" for w in whole] + doubts
    if not rels:
        return None
    ctx.cache["staysInSize"] = lambda: outside_approved(ctx, paths, unread, whole, doubts)
    found = conditions.run(ctx, "ready_gate_shell")
    if found and found.get("finding"):
        return {**found, "finding": f"this command writes {rels[0]} before the work is ready: {found['finding']}"}
    if paths:
        ctx.after_allow.append(lambda: start_building(ctx))
    return ahead_note(ctx, found)


def outside_approved(ctx, paths, unread, whole, doubts):
    """A plan started on approval ahead keeps to the files approved: the finding for a line that writes others."""
    approved = (ctx.plan.get("confirmedBy") or {}).get("approvedPaths")
    outside = [ctx.relpath(p) for p in paths
               if isinstance(approved, list) and not approval.inside(ctx.plan_path(p) or ctx.relpath(p), approved)]
    if isinstance(approved, list):
        outside += [f"{t} (a name that can't be read whole)" for t in unread]
        outside += [f"{w} (the project folder, or a folder above it)" for w in whole] + doubts
    if outside:
        return {"finding": f"this command writes {outside[0]}, outside the files the work owner approved ahead for "
                           f"this plan ({', '.join(approved)}).",
                "fix": "keep to the files approved, or write the plan again with this file for the work owner's yes"}
    return None


@check()
def read_only_roles(ctx):
    if not ctx.is_bash or not ctx.agent_id:
        return None
    given = ctx.event.agent_role
    if ctx.first_use("agent_type", given):
        note = ctx.warn_only("the hook input names no agent_type for a subagent's call, so its role is read from the "
                             "brief's link when there is one.")
        if not given and not ctx.agent_link():
            return note
    name = reads_only(ctx)
    why = writes(ctx) if name else None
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
    on with this context (context_cost.py). Where the context, the prices or the turns can't be read, nothing is
    said: a guess would be a false alarm."""
    turns = new_work_turns(ctx)
    if not turns:
        return None
    measured = context_cost.measure(ctx.event.transcript)
    row = levels.row_of(ctx.profile.get("models"), measured["model"])[1] if measured else None
    verdict = context_cost.judge(measured, row, turns, ctx.defaults.get("handoffCost", {}))
    if not verdict["handoff"]:
        return None
    return {"finding": f"before this new work, a handoff to a fresh session would cost less: {verdict['reason']}.",
            "fix": "write a handoff (the handoff skill) and continue in a fresh session; or tell the work owner why "
                   "this work needs this conversation's evidence"}


@check()
def housekeeping_in_plan(ctx):
    """A plan is written only with its housekeeping review (the explorer's map, step 8): the findings, or an empty
    list when the review found none, each with its source, reason and route. Denied with no question: Claude adds
    the review."""
    found = plan_lacks(ctx, plan_file.housekeeping_problems)
    return {"finding": "the plan has no complete housekeeping review: " + "; ".join(found) + ".",
            "fix": "do the review (the explorer's map, step 8) and add its findings as housekeeping in the plan; [] "
                   "when it found none"} if found else None


@check()
def assumptions_in_plan(ctx):
    """A plan is written only with its assumptions: what it relies on outside its own code, each with where it must
    hold and how it was checked there, or the risk that stays open; an empty list when there is nothing. Denied with no
    question: Claude adds the list. It can't tell whether the list is complete, or whether a check was really made."""
    found = plan_lacks(ctx, plan_file.assumption_problems)
    return {"finding": "the plan has no complete list of its assumptions: " + "; ".join(found) + ".",
            "fix": "list what the plan relies on outside its own code (a host, a tool, a service), check each in the "
                   "place it must hold, and add them as assumptions in the plan; [] when there is nothing"} \
        if found else None


LACKS_SHOWN = 8


def plan_lacks(ctx, problems):
    """What a plan the main session is about to write lacks; [] when no plan is written, or when the line runs anything
    else too: it may be putting the file right first, and plan_file.py refuses an incomplete plan itself."""
    if not ctx.is_bash or ctx.agent_id:
        return []
    sources = plan_sources(ctx)
    try:
        alone = all(PLAN_TOOL.search(" ".join(words)) or command_word(words)[0] in ("", "cd")
                    for words in simple_commands(ctx.command, ctx.cwd))
    except Unreadable:
        alone = False
    if not sources or not alone:
        return []
    plans = (new_plan(source, ctx) for source in sources)
    found = next((found for plan in plans if plan is not None and (found := problems(plan))), [])
    return found[:LACKS_SHOWN] + ([f"and {len(found) - LACKS_SHOWN} more"] if len(found) > LACKS_SHOWN else [])


def level_needed(plan):
    """The main session's level a plan calls for (decision 0024): middle for size M or L or any high-risk part,
    entry otherwise. Top is never called for: it runs only on the work owner's yes."""
    high = any(isinstance(p, dict) and p.get("risk") == "high" for p in plan.get("parts") or [])
    return "middle" if high or plan.get("size") in ("M", "L") else "entry"


@check()
def model_fits_work(ctx):
    """Before new work starts, whether the main session's model fits it (decision 0024): a note when it runs a level
    above what the plan calls for, or below it. The model comes from the hook's own field, else from the session's
    transcript, never from what the plan says; its effort from the hook. Nothing is said when either can't be told:
    the note is only worth showing when it is right."""
    found = new_work(ctx)
    plan = found[0] if found else None
    if not plan or plan.get("size") not in plan_file.SIZES:
        return None
    measured = context_cost.measure(ctx.event.transcript)
    model = ctx.event.model or (measured or {}).get("model")
    models = ctx.profile.get("models") or {}
    running, needed = levels.level_of(models, model, ctx.event.effort), level_needed(plan)
    if running not in levels.ORDER or running == needed:   # unknown, or a level of the project's own naming
        return None
    named = (models.get(needed) or {}).get("model", needed)
    why = f"size {plan.get('size')}" + (", with a high-risk part" if needed == "middle" and plan.get("size") in
                                         ("XS", "S") else "")
    if running == "top":
        return ctx.warn_only(f"the session runs {model}, the top level, which runs only on the work owner's yes; this "
                             f"work ({why}) calls for {needed} ({named}).",
                             "ask the work owner, or start the work in a chat on the level it calls for")
    if levels.ORDER.index(running) > levels.ORDER.index(needed):
        return ctx.warn_only(f"the session runs {model} ({running}); this work ({why}) calls for {needed} ({named}), "
                             "which costs less per token.",
                             f"start the work in a chat on {named}, before it begins (a switch mid-chat re-reads the "
                             "whole conversation without the cache)")
    return ctx.warn_only(f"the session runs {model} ({running}); this work ({why}) calls for {needed} ({named}).",
                         f"start the work in a chat on {named}, before it begins")


@check()
def team_fits_budget(ctx):
    """When a new plan is written, whether its team stays within the budget (what the project's Caps set, and what is
    left of the usage window as learned from past limits: limits.py) and uses only levels that are allowed and offered.
    Nothing is said of a measure while either side of it is unknown."""
    found = new_work(ctx)
    plan = found[0] if found else None
    if not plan or not isinstance(plan.get("team"), list):
        return None
    said = team_sizing.judge(plan, ctx.profile, limits.known(ctx.profile, ctx.defaults, ctx.event.transcript))
    if not said["problems"]:
        return None
    return ctx.warn_only(f"the plan's team doesn't fit: {'; '.join(said['problems'])}.",
                         f"{said['advice']}; the work owner decides")


IN_FOLDER = " in "


def tree_key(ctx):
    """What the tree of this folder is kept under: the caller, and for each further folder the caller with it."""
    who = ctx.agent_id or MAIN
    first = ctx.state["trees"].get(who) or {}
    return who if first.get("folder") in (None, ctx.project_dir) else f"{who}{IN_FOLDER}{ctx.project_dir}"


def prefetch(ctx):
    """Before the lock: the fingerprints and the file list a check command's judgment needs; and, once per caller since
    the work owner's last message, the project's tree before a command that may not change it (checks/tool_batch.py)."""
    key = tree_key(ctx)
    if key not in ctx.state["trees"] and may_not_write(ctx):
        # one too large or slow to read is noted as unknown, so that it isn't tried again before every command
        ctx.cache["treeBefore"] = {**(ctx.tree_state() or {"head": None, "files": None, "named": {}}),
                                   "folder": ctx.project_dir, "key": key}
    if ctx.is_bash:
        for _run, matched in ctx.check_runs():
            ctx.fingerprint([g for g, _ in matched])
