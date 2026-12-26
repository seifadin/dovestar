"""Dovestar hooks' shared support: the plugin's data folder, and the error log the hooks' safety
nets write to, so that a bug is never hidden behind a one-line note.

The data folder is $CLAUDE_PLUGIN_DATA (or ~/.dovestar without it), never a project or a
repository. errors.log holds the most recent full error reports, at most LOG_LIMIT bytes: the
oldest reports are dropped first.
"""
import contextlib
import errno
import functools
import hashlib
import itertools
import json
import math
import os
import re
import time
import traceback

try:
    import fcntl
except ImportError:   # Windows: no file locks here, and hooks rarely run side by side on one file
    fcntl = None

LOG_LIMIT = 64 * 1024
SEPARATOR = "\n=== "
NAME_LIMIT, NAME_KEPT = 100, 80   # file names have a length limit; long chat ids keep a digest
# git as every script calls it: names are not \-escaped, and a repository's own setting can't have a read run a program
GIT = ["git", "-c", "core.quotePath=false", "-c", "core.fsmonitor=false"]


def now():
    """The time, in seconds since the epoch, for every timestamp the guards store and compare: the one place the
    hooks read the clock, so a test can fix it with DOVESTAR_NOW (a number of seconds) instead of depending on how
    fast its machine runs. Durations measured inside one hook (time.perf_counter) are real time and don't use it.
    The variable is read from the hooks' own environment: an agent's shell command can't set it, but the
    environment Claude Code starts with (its settings' env, the launching shell) can. The review guards compare
    with > so that a fixed clock, which gives an edit and a later review the same time, blocks instead of passing."""
    fixed = fixed_time()
    return time.time() if fixed is None else fixed


def fixed_time():
    """The time DOVESTAR_NOW fixes, in seconds, or None when it is unset or not a number (then the clock is real)."""
    try:
        value = float(os.environ.get("DOVESTAR_NOW", "").strip() or "nan")
    except ValueError:
        return None
    return value if math.isfinite(value) else None   # nan or infinite: none


def data_folder():
    return os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(os.path.expanduser("~"), ".dovestar")


def record_error(hook):
    """Append the current exception's full report to errors.log; returns the log's path, or None
    when even that fails (the hook's note still goes out). Hooks run side by side, so the file is
    locked while it is rewritten."""
    path = os.path.join(data_folder(), "errors.log")
    report = f"{SEPARATOR}{time.strftime('%Y-%m-%d %H:%M:%S')} {hook}\n{traceback.format_exc()}"
    try:
        os.makedirs(data_folder(), exist_ok=True)
        with open(path, "a+", encoding="utf-8", errors="replace") as f:
            lock(f)
            f.seek(0)
            text = trimmed(f.read() + report)
            f.seek(0)
            f.truncate()
            f.write(text)
    except OSError:
        return None
    return path


def why_unwritten(error):
    """An error's text for the command-line tools; where a sandbox may be the reason, how to run the tool outside it."""
    text = f"{error.__class__.__name__}: {error}"
    if getattr(error, "errno", None) in (errno.EROFS, errno.EPERM):
        text += (" (in Claude Code's sandbox, run this tool as a command of its own, with nothing before or after it, "
                 "once the setup skill's sandbox lines are in the settings)")
    return text


PLUGIN_PREFIX = "dovestar:"


def base_role(name):
    """A role name without this plugin's prefix: the host names a plugin's agent `dovestar:reviewer`. Another
    plugin's agent (`other:reviewer`) keeps its whole name, so it is never taken for a role of Dovestar's: it starts
    as any other agent does, and its review is not the independent one. A name with no prefix is the role's (a
    project's own agent file may carry it). Anything that is not a text is returned as it is."""
    return name.removeprefix(PLUGIN_PREFIX) if isinstance(name, str) else name


def trimmed(text):
    """At most LOG_LIMIT bytes: whole reports dropped from the oldest, then a cut if one alone is longer."""
    while len(text.encode("utf-8")) > LOG_LIMIT and SEPARATOR in text[len(SEPARATOR):]:
        text = text[text.index(SEPARATOR, len(SEPARATOR)):]
    return text.encode("utf-8")[-LOG_LIMIT:].decode("utf-8", "ignore")


def lock(f):
    if fcntl is not None:
        fcntl.flock(f, fcntl.LOCK_EX)


def chat_file(folder, session_id, ext):
    """The per-chat file for a session id inside folder: the id made safe as a file name, a long id cut
    to a digest, a missing or odd id a shared "unknown-session"."""
    name = session_id if isinstance(session_id, str) and session_id.strip(".") else "unknown-session"
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if len(safe) > NAME_LIMIT:
        safe = safe[:NAME_KEPT] + "-" + hashlib.sha256(name.encode()).hexdigest()[:16]
    return os.path.join(folder, safe + ext)


def read_json(path, default=None):
    """The JSON in a file; default when the file doesn't exist. Raises ValueError for text that isn't
    JSON and OSError when the file can't be read."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write_json(path, data):
    """Write JSON through a temporary file, so a reader never sees half a file."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    temporary = f"{path}.{os.getpid()}.tmp"
    with open(temporary, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(temporary, path)


@contextlib.contextmanager
def locked(path):
    """Hold an exclusive lock for path (a sibling .lock file) while the caller reads and rewrites it."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path + ".lock", "a", encoding="utf-8") as f:
        lock(f)
        yield


def glob_regex(glob):
    """A glob as a regular expression: ** crosses folders, * and ? stay inside one; a glob without a
    slash matches in any folder (by file name), and a leading slash anchors it at the project's root."""
    anchored = glob.startswith("/")
    glob = glob.lstrip("/") if anchored else glob
    out, i = "", 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif glob.startswith("**", i):
            out, i = out + ".*", i + 2
        elif glob[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif glob[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(glob[i]), i + 1
    return ("" if anchored or "/" in glob else "(?:.*/)?") + out


@functools.lru_cache(maxsize=1024)   # a plan's globs are each judged against many paths
def glob_pattern(glob):
    return re.compile(glob_regex(glob))


def glob_match(glob, path):
    """Whether a project-relative path matches a glob ("*" alone matches every file)."""
    glob = glob.strip()
    if glob == "*":
        return True
    if "*" not in glob and "?" not in glob and "\n" not in path:   # a plain name, as most of a plan's are
        name = glob.lstrip("/")
        return path == name or (name == glob and "/" not in name and path.endswith("/" + name))
    return glob_pattern(glob).fullmatch(path) is not None


WHOLE_MACHINE = {os.path.realpath(p) for p in ("/", "~") for p in (os.path.expanduser(p),)}   # no project's folder
FOLDERS_LOOKED_IN = 50   # how many folders are looked in for a repository two folders below


ENTRIES_LOOKED_AT = 1000   # entries of one such folder: one with more is no folder of projects


def folders_in(folder, most=None):
    """The folders in a folder; None when it holds more entries than are looked at."""
    try:
        with os.scandir(folder) as entries:
            found = list(itertools.islice(entries, None if most is None else most + 1))
            return None if most is not None and len(found) > most else sorted(e.path for e in found if e.is_dir())
    except OSError:
        return []


def single_repository(folder):
    """The repository a folder stands for: the folder itself when it is one (a .git entry in it), else its one
    child that is, when exactly one child is, else the one a folder further down (owner/project), when no child is;
    None otherwise (no repository, or several: which is meant is unknown)."""
    if not folder or not os.path.isdir(folder):
        return None
    if os.path.exists(os.path.join(folder, ".git")):
        return folder
    children = folders_in(folder)
    found = [c for c in children if os.path.exists(os.path.join(c, ".git"))]
    if not found:   # one folder further down: hidden folders hold tools' copies, and a link can lead anywhere
        owners = [c for c in children if not os.path.basename(c).startswith(".") and not os.path.islink(c)]
        below = [] if len(owners) > FOLDERS_LOOKED_IN or os.path.realpath(folder) in WHOLE_MACHINE \
            else [folders_in(owner, ENTRIES_LOOKED_AT) for owner in owners]
        if None in below:   # not all was looked at, so one found may not be the only one
            return None
        found = [c for inside in below for c in inside
                 if not os.path.islink(c) and os.path.exists(os.path.join(c, ".git"))]
    return found[0] if len(found) == 1 else None
