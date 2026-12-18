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

import profile_snapshot
from hook_support import GIT, data_folder, glob_match, read_json
from shell_commands import Unreadable, command_word, simple_commands

HERE = os.path.dirname(os.path.abspath(__file__))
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

    def allowance(self):
        size = (self.plan or {}).get("size")
        return next((r for r in self.defaults.get("allowance", []) if r["size"] == size), None)

    # ----- paths
    def relpath(self, path):
        """The project-relative path of a file inside the project, or None when it is outside."""
        if not isinstance(path, str) or not path:
            return None
        absolute = os.path.normpath(path if os.path.isabs(path) else os.path.join(self.cwd or self.project_dir, path))
        root = os.path.normpath(self.project_dir)
        if absolute == root or not absolute.startswith(root + os.sep):
            return None
        return os.path.relpath(absolute, root).replace(os.sep, "/")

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
        return [(r, m) for r in self.run_commands() if (m := self.matched_known(r))]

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

    def project_files(self):
        if "files" not in self.cache:
            limit = self.defaults.get("fingerprintFileLimit", 0)   # 0 when missing: nothing is proved
            listed = None
            try:
                out = subprocess.run([*GIT, "-C", self.project_dir, "ls-files", "-z", "-co", "--exclude-standard"],
                                     capture_output=True, text=True, check=True, timeout=5)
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
    """The words of a command as compared: wrappers (env, npx, …) and assignments dropped, the {files} placeholder
    dropped, and a leading alias (defaults' commandAliases) replaced by its target."""
    try:
        words = shlex.split(text)
    except ValueError:
        words = text.split()
    program, args, _ = command_word(words)
    found = [w for w in ([program, *args] if program else []) if w != "{files}"]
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
