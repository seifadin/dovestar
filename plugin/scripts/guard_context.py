"""Dovestar guard context: what one check sees and can use. Built once per hook call by guard_engine.py.

A check gets a Ctx and returns None (nothing to say), {"finding": text, "fix": text or None} (what it
found; it also may carry "warn_only": True, to be reported but never asked about), or {"note": text}
(information the hook adds to the context whatever the mode). It changes ctx.state or ctx.plan in
place (set ctx.plan_dirty when it does) and may add functions to ctx.after_allow, which run only
when the stage did not deny.
"""
import hashlib
import importlib
import os
import re
import shlex
import subprocess
import tempfile
import time

import estimates
import plan_file
import profile_snapshot
from hook_support import GIT, data_folder, glob_match, read_json, single_repository
from shell_commands import Unreadable, changed_directory, command_word, simple_commands

HERE = os.path.dirname(os.path.abspath(__file__))
# A line judged for a repeated check is a plain `&&` chain: no `;`, pipe, group, substitution, new line or background
# job (a redirection such as `> out.log 2>&1` is fine: it changes no exit status).
REPEAT_UNJUDGED = re.compile(r"[;|()`\n]|\$\(|(?<![&>])&(?![&>])")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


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
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return "gone"
SKIPPED_FOLDERS = {".git", "node_modules", ".venv", "__pycache__"}
WRITE_TOOLS = ("Edit", "Write", "NotebookEdit", "MultiEdit")   # one family for a pass's key
PROTECTED = ("plans", "state", "integrity.json")   # inside the data folder: written only by the hooks and the CLIs


def guards_path():
    """guards.json beside the scripts; DOVESTAR_GUARDS_FILE names another (the tests' fixtures)."""
    return os.environ.get("DOVESTAR_GUARDS_FILE") or os.path.join(HERE, "guards.json")


class Ctx:
    def __init__(self, stage, event, plan, state, defaults):
        self.guarded = None   # set by the engine: guarded(fn, label) gives (value, None) or (None, the failure)
        self.started = time.perf_counter()   # when the stage began (the engine sets it), for the time left
        self.budget_seconds = 0.0   # what the stage may use in all (the engine sets it from defaults)
        self.can_block = True   # whether this stage's event can deny a call (stages.json: canBlock)
        self.stage, self.event, self.plan, self.state, self.defaults = stage, event, plan, state, defaults
        self.plan_dirty = False
        self.after_allow = []
        self.check_name = ""
        self.mode = "warn"
        self.cache = {}
        self.tool = event.get("tool_name")
        raw = event.get("tool_input")
        self.tool_input = raw if isinstance(raw, dict) else {}
        self.raw_tool_input = raw
        self.agent_id = event.get("agent_id") or None
        self.session = event.get("session_id")
        cwd = event.get("cwd")
        self.cwd = cwd if isinstance(cwd, str) else ""
        self.project_dir = profile_snapshot.project_root(self.cwd)
        self.data_dir = data_folder()

    # ----- the profile and the plan
    @property
    def profile(self):
        if "profile" not in self.cache:
            snapshot = self.plan.get("profile") if self.plan else None
            self.cache["profile"] = snapshot or profile_snapshot.load_disk(self.cwd) or {}
        return self.cache["profile"]

    @property
    def is_bash(self):
        return self.tool in (None, "Bash")

    @property
    def command(self):
        value = self.tool_input.get("command")
        return value if isinstance(value, str) else ""

    def target(self):
        """What a pass is for: the absolute file written, the command, or the agent's description."""
        path = self.written_path()
        if path:
            return os.path.normpath(path if os.path.isabs(path) else os.path.join(self.cwd or self.project_dir, path))
        given = self.tool_input.get("command") or self.tool_input.get("description")
        return given if isinstance(given, str) else ""

    def key(self, target=None):
        """A pass's key: the check, the tool (Edit, Write and NotebookEdit are one) and the target."""
        tool = "write" if self.tool in WRITE_TOOLS else self.tool
        return f"{self.check_name}|{tool}|{self.target() if target is None else target}"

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

    def ask_once(self, kind, finding, fix):
        """A count past the top of the plan's range: the work owner is asked once per plan and kind (it spends his
        usage); after his yes, later counts of that kind past the top get a note instead of a question. The kind
        asked about is kept with the question (askedKind), so a yes answers that kind only."""
        if self.state.setdefault("pastTop", {}).get(kind):
            return self.warn_only(finding + " The work owner agreed to go past the top once for this plan.")
        asked = self.state.get("askedKind") or {}
        if asked.get("check") == self.check_name and asked.get("kind") == kind and \
                any(p.get("check") == self.check_name for p in self.state["passes"]):
            # His y answers the question about this count, not one command: it holds for this plan, whichever call
            # comes next (the one he was asked about may have been an agent's that never comes back); a y about
            # another count is not one about this.
            self.after_allow.append(lambda: self.state["pastTop"].__setitem__(kind, True))
            self.state["passes"] = [p for p in self.state["passes"] if p.get("check") != self.check_name]   # used
            self.state["askedKind"] = None
            return self.warn_only(finding + " The work owner agreed to go past the top for this plan.")
        self.state["askedKind"] = {"check": self.check_name, "kind": kind}   # what the question is about
        if self.mode == "block":
            fix = "the work owner can answer y to go past the top for the rest of this plan; or " + fix
        else:
            fix += "; or write the plan again at a larger size for the work owner's yes"
        return {"finding": finding, "fix": fix}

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
            return inside(self.data_dir) or inside(self.event.get("scratchpad_dir"))
        return any(inside(f) for f in (tempfile.gettempdir(), "/tmp", self.data_dir, self.event.get("scratchpad_dir")))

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
        for key in ("file_path", "notebook_path", "path"):
            if isinstance(self.tool_input.get(key), str):
                return self.tool_input[key]
        return None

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
                return gate.delivery_reason(str(self.tool or ""), self.raw_tool_input, self.cwd, self.profile, notes)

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
        return [(glob, command) for glob, command in self.known_commands() if self.instance_of(run, command)]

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
                              "suffix": suffix, "words": run})
            here = changed_directory(words, here)
        self.cache["units"] = units
        return units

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
        if "tree" in self.cache:
            return self.cache["tree"]
        try:
            top = subprocess.run([*GIT, "-C", self.project_dir, "rev-parse", "--show-toplevel"],
                                 capture_output=True, timeout=5, check=True).stdout.strip()
            head = subprocess.run([*GIT, "-C", top, "rev-parse", "--verify", "-q", "HEAD"], capture_output=True,
                                  timeout=5, check=False).stdout.strip() or b"no commit"
            status = subprocess.run([*GIT, "-C", top, "status", "--porcelain=v1", "-z", "--untracked-files=all"],
                                    capture_output=True, timeout=5, check=True).stdout
        except (OSError, subprocess.SubprocessError):
            whole = self.fingerprint(["**"])
            self.cache["tree"] = None if self.cache.get("files_truncated") else whole
            return self.cache["tree"]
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
        digest = hashlib.sha256(head + b"\n")
        budget = self.defaults.get("fingerprintFileLimit", 0)
        for rel in sorted(set(paths)):
            found = content_digests(os.path.join(root, rel), budget)
            if found is None:
                self.cache["tree"] = None
                return None
            budget -= len(found)
            for name, content in found:
                digest.update(os.fsencode(f"{rel}{name}") + f"\0{content}\n".encode())
        self.cache["tree"] = digest.hexdigest()
        return self.cache["tree"]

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
        response = self.event.get("tool_response")
        if isinstance(response, str):
            return response
        if isinstance(response, dict):
            return "\n".join(v for v in response.values() if isinstance(v, str))
        return ""


def command_words(text, aliases):
    """The words of a command as compared: wrappers (env, npx, …) and assignments dropped, the {files} and {file}
    placeholders dropped, and a leading alias (defaults' commandAliases) replaced by its target."""
    try:
        words = shlex.split(text)
    except ValueError:
        words = text.split()
    program, args, _ = command_word(words)
    found = [w for w in ([program, *args] if program else []) if w not in ("{files}", "{file}")]
    for alias, target in (aliases or {}).items():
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
