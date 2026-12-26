"""Dovestar guard context: what one check sees and can use. Built once per hook call by guard_engine.py.

A check gets a Ctx and returns None (nothing to say), {"finding": text, "fix": text or None} (what it
found; it also may carry "warn_only": True, to be reported but never asked about), or {"note": text}
(information the hook adds to the context whatever the mode). It changes ctx.state or ctx.plan in
place (set ctx.plan_dirty when it does) and may add functions to ctx.after_allow, which run only
when the stage did not deny.
"""
import contextlib
import functools
import hashlib
import importlib
import json
import os
import re
import shlex
import subprocess
import tempfile
import time

import estimates
import guard_state
import hosts
import plan_file
import profile_snapshot
from hook_support import GIT, base_role, data_folder, glob_match, read_json, single_repository
from hosts.port import OTHER, SHELL, WRITE
from shell_commands import Unreadable, changed_directory, command_word, plain_words, simple_commands

HERE = os.path.dirname(os.path.abspath(__file__))
# A line judged for a repeated check is a plain `&&` chain: no `;`, pipe, group, substitution, new line or background
# job (a redirection such as `> out.log 2>&1` is fine: it changes no exit status).
REPEAT_UNJUDGED = re.compile(r"[;|()`\n]|\$\(|(?<![&>])&(?![&>])")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")


def content_digests(path, budget):
    """[(name under the path, content digest)] for a file ("" for itself) or each file in a folder (no .git), or
    [(name, "gone")] for a path that no longer exists; None past the budget of files."""
    if os.path.isdir(path) and not os.path.islink(path):
        found = []
        for folder, subfolders, names in os.walk(path):
            subfolders[:] = sorted(d for d in subfolders if d != ".git")
            for name in sorted(names):
                full = os.path.join(folder, name)
                found.append(("/" + os.path.relpath(full, path).replace(os.sep, "/"), file_digest(full)))
                if len(found) > budget:
                    return None
        return found
    return [("", file_digest(path))]


def file_digest(path):
    """A file's content as a digest; for one over CONTENT_LIMIT its size and time, since reading it would cost the
    stage its seconds."""
    try:
        found = os.stat(path)
        if found.st_size > CONTENT_LIMIT:
            return f"{found.st_size} {found.st_mtime_ns}"
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return "gone"
SKIPPED_FOLDERS = {".git", "node_modules", ".venv", "__pycache__"}
CONTENT_LIMIT = 16 * 1024 * 1024   # bytes read of one file for a digest
MAIN = "main"   # the main session, where a record is kept per caller
GIT_MOST, GIT_LEAST = 5, 1   # seconds one git call may take, and the least left to go on reading the tree
NO_GIT = "no repository"
TREE_NAMED = 200   # changed files a tree's record names one by one
# Inside the data folder: written only by the hooks and the CLIs.
PROTECTED = ("plans", "state", "integrity.json", "limits.json", "choices.json", "asked-for")


def guards_path():
    """guards.json beside the scripts; DOVESTAR_GUARDS_FILE names another (the tests' fixtures)."""
    return os.environ.get("DOVESTAR_GUARDS_FILE") or os.path.join(HERE, "guards.json")


class Ctx:
    def __init__(self, stage, event, plan, state, defaults):
        self.guarded = None   # set by the engine: guarded(fn, label) gives (value, None) or (None, the failure)
        self.started = time.perf_counter()   # when the stage began (the engine sets it), for the time left
        self.budget_seconds = 0.0   # what the stage may use in all (the engine sets it from defaults)
        self.can_block = True   # whether this stage's event can deny a call (stages.json: canBlock)
        self.asks = True   # whether its denial can be a question (stages.json: asks)
        self.stage, self.event, self.plan, self.state, self.defaults = stage, event, plan, state, defaults
        self.plan_dirty = False
        self.after_allow = []
        self.check_name = ""
        self.mode = "warn"
        self.cache = {}
        self.agent_id, self.session = event.agent_id, event.session
        self.cwd = event.cwd or ""
        self.project_dir = profile_snapshot.project_root(self.cwd)
        self.data_dir = data_folder()

    # ----- the profile and the plan
    @property
    def profile(self):
        if "profile" not in self.cache:
            snapshot = self.plan.get("profile") if self.plan else None
            found = snapshot or profile_snapshot.load_disk(self.cwd) or {}
            # The levels' models are Claude's: on another host no model can be judged by them.
            self.cache["profile"] = found if hosts.current().KNOWS_LEVELS else {**found, "models": {}}
        return self.cache["profile"]

    @property
    def is_bash(self):
        return self.event.kind == SHELL

    @property
    def command(self):
        value = self.event.command
        return value if isinstance(value, str) else ""

    def target(self):
        """What a pass is for: the absolute file written, the command (with its folder, where it hands work over: the
        same words elsewhere can mean another repository), or the agent's description. For any other tool, a digest
        of its whole input, so that a yes to one merge is none to the next (a tool that only sends files: none)."""
        if self.event.kind == OTHER:
            if self.event.tool in hosts.current().FILE_TOOLS:
                return ""
            return hashlib.sha256(json.dumps(self.event.raw_input, sort_keys=True, default=str).encode()).hexdigest()
        path = self.written_path()
        if path:
            return os.path.normpath(path if os.path.isabs(path) else os.path.join(self.cwd or self.project_dir, path))
        given = self.event.command or self.event.description
        given = given if isinstance(given, str) else ""
        if self.stage != "delivery":
            return given
        folder = self.cwd or self.project_dir
        with contextlib.suppress(OSError, ValueError):   # a name the system's encoding can't hold: kept as written
            folder = os.path.realpath(folder)
        return f"{folder}|{given}"

    def agent_link(self):
        """The owner and role linked to the calling agent. An agent not yet linked is linked by its first call only
        when exactly one started-and-unlinked agent has the role the hook names for it (agent_type); with more
        than one such agent, another role, or no agent_type, it stays unknown (None). A host that doesn't name an agent
        when it starts may give no role either: there the only one started and unlinked is it."""
        me = self.state.get("agents", {}).get(self.agent_id)
        if me is not None:
            return me
        kind, waiting = base_role(self.event.agent_role), self.state.get("pendingAgents", {})
        same = [key for key, found in waiting.items() if kind and found.get("role") == kind]
        if not kind and not self.event.names_agents:
            same = list(waiting)
        if len(same) != 1 or not self.agent_id:
            return None
        self.state["agents"][self.agent_id] = waiting.pop(same[0])
        return self.state["agents"][self.agent_id]

    def key(self, target=None):
        """A pass's key: the check, the tool (Edit, Write and NotebookEdit are one) and the target."""
        tool = "write" if self.event.kind == WRITE else self.event.tool
        return f"{self.check_name}|{tool}|{self.target() if target is None else target}"

    def what(self):
        """The call itself, whichever stage or check looks at it: a digest of its tool, input and folder."""
        given = json.dumps([self.event.tool, self.event.raw_input, self.cwd], sort_keys=True, default=str)
        return hashlib.sha256(given.encode(errors="replace")).hexdigest()

    def seconds_left(self):
        """What the stage may still use: its budget less what it has used and the safety margin."""
        used = time.perf_counter() - self.started
        return self.budget_seconds - used - self.defaults.get("stageMarginSeconds", 0)

    def allowance_range(self):
        """The plan's range for its size (estimates.py, stored by plan_file.py snapshot), else the built-in row's."""
        size = (self.plan or {}).get("size")
        given = (self.plan or {}).get("allowance")
        if isinstance(given, dict) and given.get("size") == size and isinstance(given.get("p90"), dict):
            return given
        return estimates.built_in(size, self.defaults)

    def range_name(self):
        """How the top of the range is named in a message: from the project's past sprints, or the built-in row."""
        found, size = self.allowance_range(), (self.plan or {}).get("size") or "unknown"
        if found and found.get("source") == "history":
            return f"the top of the range (P90 of {found['sprints']} past size-{size} sprints)"
        return f"size {size}'s built-in row"

    def limit(self, kind, top_key):
        """(cap, who) for a count: the top of the plan's range, or the plan's confirmed worst case when that is higher
        (confirmed as such), and how a message names it; (None, None) with neither."""
        top = (self.allowance() or {}).get(top_key)
        confirmed = self.plan and plan_file.was_confirmed(self.plan)
        points = estimates.three_points((self.plan.get("estimate") or {}).get(kind)) if confirmed else None
        worst = points[2] if points else None
        if top is None and worst is None:
            return None, None
        if top is None or (worst is not None and worst > top):
            return worst, "the confirmed plan's worst case"
        return top, self.range_name()

    def counts(self):
        """The plan's agent runs, check runs and rounds. A plan that follows a delivered one starts its counts when it
        is confirmed; until then what the delivered plan used is left out (`before`, noted when it is first seen)."""
        runs = {"agentRuns": self.state["agentRuns"], "checkRuns": sum(self.state["checkRuns"].values()),
                "rounds": self.state["rounds"]}
        if (self.plan or {}).get("follows") != "delivered" or plan_file.was_confirmed(self.plan):
            return runs
        last, before = self.state["confirmedAt"], self.state["before"]
        if "confirmedAt" not in before or before["confirmedAt"] != last:
            before = self.state["before"] = {"confirmedAt": last, **runs}
        return {kind: max(0, n - guard_state.count(before.get(kind))) for kind, n in runs.items()}

    def spent_so_far(self):
        """The plan's three counts, each with its limit: what one yes to go past the top covers."""
        runs = self.counts()
        said = []
        for kind, top_key, label in (("agentRuns", "agents", "agent runs"), ("checkRuns", "checkRuns", "check runs"),
                                     ("rounds", "rounds", "rounds")):
            cap = self.limit(kind, top_key)[0]
            said.append(f"{label} {runs[kind]}" + (f" of {cap}" if cap is not None else ""))
        return ", ".join(said)

    def ask_past_top(self, finding, fix):
        """A count past the top of the plan's range: the work owner is asked once for the plan, for all three counts
        together (it spends his usage). His yes (record_yes_no) is kept as pastTop["plan"], the plan it was asked for
        (plan_file.identity); from then on any count past its top gets a note instead of a question. A guard the
        owner set to deny is not opened by it (decision 0034)."""
        plan = plan_file.identity(self.plan)
        if self.mode != "deny" and plan is not None and self.state["pastTop"].get("plan") == plan:
            return self.warn_only(finding + " The work owner agreed to go past the top for this plan.")
        if self.mode == "block":
            finding += f" So far: {self.spent_so_far()}."
            modes = self.profile.get("guardModes") or {}
            shut = [g for g in ("agent_budget", "check_run_budget") if (modes.get(g) or {}).get("mode") == "deny"]
            fix = ("the work owner can answer y to go past the top for the rest of this plan, for all three counts"
                   + (f" (but {shut[0]} is set to deny, which a yes doesn't open)" if shut else "") + "; or " + fix)
        else:
            fix += "; or write the plan again at a larger size for the work owner's yes"
        return {"finding": finding, "fix": fix, "holds": {"budget": True, "plan": plan}}

    def allowance(self):
        """The top of the plan's range (P90): agents, checkRuns, rounds (None for a count the range lacks)."""
        found = self.allowance_range()
        return found["p90"] if found else None

    # ----- paths
    def relpath(self, path):
        """The project-relative path of a file inside the project, or None when it is outside. A path through a
        symbolic link is read where the link leads (the file the write changes): a link inside the project to
        another folder of it names that folder's file, and a link from outside into the project names the
        project's file."""
        if not isinstance(path, str) or not path:
            return None
        absolute = os.path.normpath(path if os.path.isabs(path) else os.path.join(self.cwd or self.project_dir, path))
        root = os.path.normpath(self.project_dir)
        real, real_root = os.path.realpath(absolute), os.path.realpath(root)
        if real != real_root and real.startswith(real_root + os.sep):
            return os.path.relpath(real, real_root).replace(os.sep, "/")
        if absolute == root or not absolute.startswith(root + os.sep):
            return None
        return os.path.relpath(absolute, root).replace(os.sep, "/")

    def plan_path(self, path):
        """The path as a plan names it. Plans name files from the root of their repository, which may sit inside
        the session's folder as its only repository (repo/scripts/x is the repository's scripts/x): the form the
        plan already holds wins, either one; otherwise the repository's. A nested repository (a submodule, a
        vendored clone) is part of the outer tree; with several repositories in the folder, the session's form is
        kept, since which repository a plan means is unknown. None outside the project."""
        rel = self.relpath(path)
        if rel is None:
            return None
        root = os.path.normpath(self.project_dir)
        repo = single_repository(root)
        repo_rel = rel
        if repo and repo != root:
            prefix = os.path.relpath(repo, root).replace(os.sep, "/") + "/"
            if rel.startswith(prefix):
                repo_rel = rel[len(prefix):]
        for form in (repo_rel, rel):
            if plan_file.owner_for_path(self.plan, form):
                return form
        return repo_rel

    def is_free_path(self, path):
        """Scratch places that need no confirmed plan: the temporary folder, the plugin's data folder and
        the session's scratchpad. A file inside the project is free only inside the last two."""
        # Links resolved on both sides: a link in /tmp to a project file is the project file.
        absolute = os.path.realpath(path if os.path.isabs(path) else os.path.join(self.cwd or self.project_dir, path))

        def inside(folder):
            if not (isinstance(folder, str) and folder):
                return False
            folder = os.path.realpath(folder)
            return absolute == folder or absolute.startswith(folder + os.sep)

        root = os.path.realpath(self.project_dir)
        if absolute == root or absolute.startswith(root + os.sep):   # the project itself, even when it lies in /tmp
            return inside(self.data_dir) or inside(self.event.scratchpad)
        return any(inside(f) for f in (tempfile.gettempdir(), "/tmp", self.data_dir, self.event.scratchpad))

    def is_protected(self, path):
        """Whether a path is inside the data folder's plans, state or integrity file: the hooks' own records,
        which only the hooks and the two command-line tools may write."""
        given = os.path.normpath(path if os.path.isabs(path) else os.path.join(self.cwd or self.project_dir, path))
        seen = {given.casefold(), os.path.realpath(given).casefold()}   # a disk that ignores case: one file, two names
        named = {os.path.normpath(os.path.join(base, name))
                 for base in {self.data_dir, os.path.realpath(self.data_dir)} for name in PROTECTED}
        roots = {r.casefold() for root in named for r in (root, os.path.realpath(root))}   # a symlinked folder too
        return any(p == root or p.startswith(root + os.sep) for p in seen for root in roots)

    def written_path(self):
        return self.event.written_path

    # ----- first use of a field that appears only when used
    def first_use(self, name, present):
        """True only the first time field `name` is checked and found missing; later calls are quiet."""
        seen = self.state.setdefault("fieldsSeen", {})
        if name in seen:
            return False
        seen[name] = bool(present)
        return not present

    # ----- hand-over, decided once and cheaply
    def handover(self):
        """Why this tool call hands work over (or None). A failure here lets the call through, with a
        warning (ctx.cache['handover_error']): this runs on every tool call, and a gate that failed
        closed would stop all work."""
        if "handover" not in self.cache:
            gate = importlib.import_module("delivery_gate")
            notes = self.cache["handover_notes"] = []
            def judge():
                return gate.delivery_reason(str(self.event.tool or ""), self.event.raw_input, self.cwd, self.profile,
                                            notes)

            value, error = self.guarded(judge, "guard delivery")
            self.cache["handover"] = value
            if error:
                self.cache["handover_error"] = (f"the hand-over check failed ({error}), so this call was let through "
                                                "unchecked.")
        return self.cache["handover"]

    # ----- the profile's check commands
    def known_commands(self):
        """(glob, command) pairs: every path rule's commands, and the full set for every file."""
        rules = [(g, c) for r in self.profile.get("commandsByPath") or [] for g in r.get("paths", [])
                 for c in r.get("commands", [])]
        return rules + [("*", c) for c in self.profile.get("fullCommands") or []]

    def run_commands(self):
        """The simple commands the Bash command runs, as one space-joined text each."""
        if "runs" not in self.cache:
            try:
                words = simple_commands(self.command, self.cwd or None)
            except Unreadable as reason:
                words = reason.commands
            runs = []
            for w in words:
                program, args, _ = command_word(w)
                if program:
                    runs.append(" ".join([program, *args]))
            self.cache["runs"] = runs
        return self.cache["runs"]

    def matched_known(self, run):
        """The (glob, command) pairs of the profile that a run of `run` is an instance of."""
        if "\0" not in run and not self.may_be_known(run):
            return []
        return [(glob, command) for glob, command in self.known_commands() if self.instance_of(run, command)]

    def may_be_known(self, run):
        """Whether a run's words start with the first word of any known command, a quick look first."""
        if "firstWords" not in self.cache:
            aliases = self.defaults.get("commandAliases") or {}
            known = [command_words(c, aliases)[:1] for _, c in self.known_commands()]
            self.cache["firstWords"] = {w for words in known for w in words}
        found = command_words(run, self.defaults.get("commandAliases"))[:1]
        return bool(found) and found[0] in self.cache["firstWords"]

    def instance_of(self, run, command):
        return instance_of(run, command, self.defaults.get("commandAliases"))

    def check_runs(self):
        """[(run text, [(glob, command), ...])] for each command of this Bash call that runs a known check."""
        if "check_runs" not in self.cache:
            self.cache["check_runs"] = [(r, m) for r in self.run_commands() if (m := self.matched_known(r))]
        return self.cache["check_runs"]

    def fingerprint(self, globs):
        """sha256 over the sorted (path, content digest) of the project's files that match the globs
        (once for each set of globs: the engine may ask before it takes the lock, and again after)."""
        memo = self.cache.setdefault("fingerprints", {})
        if tuple(globs) in memo:
            return memo[tuple(globs)]
        files = []
        for rel in self.project_files():
            if any(glob_match(g, rel) for g in globs):
                try:
                    with open(os.path.join(self.project_dir, rel), "rb") as f:
                        files.append((rel, hashlib.sha256(f.read()).hexdigest()))
                except OSError:
                    continue
        digest = hashlib.sha256()
        for rel, content in sorted(files):
            digest.update(f"{rel}\0{content}\n".encode())
        memo[tuple(globs)] = digest.hexdigest()
        return memo[tuple(globs)]

    def repeat_units(self):
        """The known checks this line runs, each as {key, files, prefix, suffix, words}, for judging and recording a
        repeat (repeat_run_reused, record_passing_code); None for a line that is more than a plain `&&` chain (its
        `cd`s followed), since what such a line runs where can't be told for sure: it is neither refused nor taken
        as a pass. The key holds the folder the check runs in and its words, environment assignments included and
        quoting kept. Where the check's command in the profile takes files ({files} or {file}) and the run fills
        that place with project files only, those files are its sub-checks: the key then holds the placeholder."""
        if "units" in self.cache:
            return self.cache["units"]
        self.cache["units"] = None
        if REPEAT_UNJUDGED.search(self.command):
            return None
        here = self.cwd or self.project_dir
        try:
            commands = simple_commands(self.command, here)
        except Unreadable:
            return None
        units = []
        for words in commands:
            program, args, _ = command_word(words)
            run = [program, *args] if program else []
            matched = self.matched_known(" ".join(run)) if program else []
            if matched:
                env = [w for w in words[:words.index(program)] if ASSIGNMENT.match(w)] if program in words else []
                folder = os.path.relpath(os.path.realpath(here), os.path.realpath(self.project_dir))
                prefix, files, suffix = self.file_place(run, matched, here)
                shape = [*prefix, "{files}", *suffix] if files else run
                units.append({"key": folder + "\0" + shlex.join([*env, *shape]), "files": files, "prefix": prefix,
                              "suffix": suffix, "words": run,
                              "inputs": self.inputs_of([c for _, c in matched]) if files else None})
            here = changed_directory(words, here)
        self.cache["units"] = units
        return units

    def inputs_of(self, commands):
        """What a file's result depends on beside the file, as globs, where the profile's rules say so for each of these
        commands (selection/port.py); None: not known, so the whole working tree."""
        named = [(r.get("inputs") or {}).get(c) for r in self.profile.get("commandsByPath") or []
                 for c in r.get("commands", []) if c in commands and ("{files}" in c or "{file}" in c)]
        if not named or any(not isinstance(n, list) for n in named):
            return None
        return sorted({glob for globs in named for glob in globs})

    def result_mark(self, unit, file=None):
        """What a passed result stands on: the whole working tree (tree_fingerprint), or, for a file of a check whose
        inputs are known, that file and those inputs. None when it can't be told."""
        if file is None or unit["inputs"] is None:
            return self.tree_fingerprint()
        inputs = self.fingerprint(unit["inputs"]) if unit["inputs"] else ""
        if self.cache.get("files_truncated"):
            return None
        return f"{file_digest(os.path.join(self.project_dir, file))}:{inputs}"

    def file_place(self, run, matched, here):
        """(words before, project files, words after) when a matched command of the profile takes files and the run
        fills that place with existing project files only; ([], [], []) otherwise."""
        root = os.path.realpath(self.project_dir)
        for _, command in matched:
            try:
                template = shlex.split(command)
            except ValueError:
                continue
            program, args, _ = command_word(template)
            shape = [program, *args] if program else []
            place = next((i for i, w in enumerate(shape) if w in ("{files}", "{file}")), None)
            if place is None:
                continue
            before, after = shape[:place], shape[place + 1:]
            if run[:len(before)] != before or (after and run[len(run) - len(after):] != after):
                continue
            middle = run[len(before):len(run) - len(after)]
            files = []
            for word in middle:
                path = os.path.realpath(os.path.join(here, word))
                if word.startswith("-") or not os.path.isfile(path) or not path.startswith(root + os.sep):
                    files = []
                    break
                files.append(os.path.relpath(path, root).replace(os.sep, "/"))
            if files:
                return before, files, after
        return [], [], []

    def tree_fingerprint(self):
        """sha256 of the whole working tree, as git sees it: the current commit, and each changed, deleted, renamed
        or new (not ignored) path with its content (a folder, such as a nested repository, by every file in it).
        Same command, same folder, same tree: same inputs, so the same result (a test cache's rule). Ignored files
        (installed packages, build output) and the environment are not in it. Outside a git repository, every
        project file's content; None when there are too many to read (nothing is then proved)."""
        if "tree" not in self.cache:
            read = self.git_state()
            if read == NO_GIT:
                whole = self.fingerprint(["**"])
                self.cache["tree"] = None if self.cache.get("files_truncated") else whole
            else:
                self.cache["tree"] = read and hashlib.sha256(f"{read['head']}\n{read['files']}".encode()).hexdigest()
        return self.cache["tree"]

    def tree_state(self):
        """The working tree in parts, to tell whether it changed: git_state(), or outside a git repository every file's
        name, size and time (its content would take seconds to read in a large folder)."""
        read = self.git_state()
        if read != NO_GIT:
            return read
        named = {}
        for rel in self.project_files():
            path = os.path.join(self.project_dir, rel)
            if not self.is_free_path(path):
                with contextlib.suppress(OSError):   # gone meanwhile: then it is not there
                    found = os.lstat(path)
                    named[rel] = f"{found.st_size} {found.st_mtime_ns}"
        if self.cache.get("files_truncated"):
            return None
        digest = hashlib.sha256(json.dumps(named, sort_keys=True).encode(errors="replace")).hexdigest()
        return {"head": "", "files": digest, "named": named if len(named) <= TREE_NAMED else {}}

    def git_state(self):
        """{head: the current commit, files: a digest of what differs from it, named: each such path with a digest of
        its content, at most TREE_NAMED of them}; None when it can't be read whole, NO_GIT outside a repository. Files
        in the free places inside the project (the scratchpad, the data folder) are not in it. It gives up (None) once
        the stage has less than GIT_LEAST seconds left."""
        patience = max(GIT_LEAST, min(GIT_MOST, self.seconds_left() / 3)) if self.budget_seconds else GIT_MOST
        try:
            top = subprocess.run([*GIT, "-C", self.project_dir, "rev-parse", "--show-toplevel"],
                                 capture_output=True, timeout=patience, check=True).stdout.strip()
            head = subprocess.run([*GIT, "-C", top, "rev-parse", "--verify", "-q", "HEAD"], capture_output=True,
                                  timeout=patience, check=False).stdout.strip() or b"no commit"
            status = subprocess.run([*GIT, "-C", top, "status", "--porcelain=v1", "-z", "--untracked-files=all"],
                                    capture_output=True, timeout=patience, check=True).stdout
        except subprocess.TimeoutExpired:
            return None
        except (OSError, subprocess.SubprocessError):
            return NO_GIT
        root = os.fsdecode(top)
        paths = []
        tokens, i = status.split(b"\0"), 0
        while i < len(tokens):
            entry = tokens[i]
            if len(entry) > len(b"XY "):   # git's two status letters and a space, then the path
                paths.append(os.fsdecode(entry[len(b"XY "):]))
                if entry[:1] in (b"R", b"C") and i + 1 < len(tokens):
                    paths.append(os.fsdecode(tokens[i + 1]))   # a rename or copy names its source next: both count
                    i += 1
            i += 1
        digest, named = hashlib.sha256(), {}
        budget = self.defaults.get("fingerprintFileLimit", 0)
        for rel in sorted(p for p in set(paths) if not self.is_free_path(os.path.join(root, p))):
            found = content_digests(os.path.join(root, rel), budget)
            if found is None or (self.budget_seconds and self.seconds_left() < GIT_LEAST):
                return None
            budget -= len(found)
            for name, content in found:
                digest.update(os.fsencode(f"{rel}{name}") + f"\0{content}\n".encode())
                if len(named) < TREE_NAMED:
                    named[os.fsencode(f"{rel}{name}").decode("utf-8", "replace")] = content
        return {"head": head.decode("ascii", "replace"), "files": digest.hexdigest(), "named": named}

    def project_files(self):
        if "files" not in self.cache:
            limit = self.defaults.get("fingerprintFileLimit", 0)   # 0 when missing: nothing is proved
            listed = None
            try:
                out = subprocess.run([*GIT, "-C", self.project_dir, "ls-files", "-z", "-co", "--exclude-standard"],
                                     capture_output=True, text=True, errors="surrogateescape", check=True, timeout=5)
                listed = [f for f in out.stdout.split("\0") if f]
            except (OSError, subprocess.SubprocessError):
                listed = None
            if listed is None:
                listed = []
                for root, folders, names in os.walk(self.project_dir):
                    folders[:] = [d for d in folders if d not in SKIPPED_FOLDERS]
                    listed += [os.path.relpath(os.path.join(root, n), self.project_dir).replace(os.sep, "/")
                               for n in names]
                    if len(listed) > limit:
                        break
            self.cache["files_truncated"] = len(listed) > limit   # a fingerprint over part of them proves nothing
            self.cache["files"] = listed[:limit]
        return self.cache["files"]

    # ----- small helpers
    def warn_only(self, finding, fix=None):
        return {"finding": finding, "fix": fix, "warn_only": True}

    def whole_output(self):
        """The text of a tool response (stdout, stderr and any other text), however it is shaped."""
        return self.event.output


def command_words(text, aliases):
    """words_compared, kept: a long script's lines are each compared with every check of the profile."""
    return words_compared(text, tuple((aliases or {}).items()))


@functools.lru_cache(maxsize=50_000)
def words_compared(text, aliases):
    """The words of a command as compared: wrappers (env, npx, …) and assignments dropped, the {files} and {file}
    placeholders dropped, and a leading alias (defaults' commandAliases) replaced by its target."""
    try:
        words = plain_words(text)
    except ValueError:
        words = text.split()
    program, args, _ = command_word(words)
    found = [w for w in ([program, *args] if program else []) if w not in ("{files}", "{file}")]
    for alias, target in aliases:
        said = alias.split()
        if said and found[:len(said)] == said:
            return target.split() + found[len(said):]
    return found


def instance_of(run, command, aliases=None):
    """Whether a run is an instance of a profile command: the run's words start with all the command's words
    (`npm run build` is not an instance of `npm run lint:docs`), both read the same way."""
    wanted = command_words(command, aliases)
    return bool(wanted) and command_words(run, aliases)[:len(wanted)] == wanted


def words_in(text, words):
    """Whether any of the words is in the text as a whole word (apostrophes of either shape alike)."""
    text = text.lower().replace("\u2019", "'")
    return any(re.search(r"(?<!\w)" + re.escape(w.lower()) + r"(?!\w)", text) for w in words)


def read_defaults():
    return read_json(os.path.join(HERE, "defaults.json"), {})
