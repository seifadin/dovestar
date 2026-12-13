"""Dovestar hooks' shared support: the plugin's data folder, and the error log the hooks' safety
nets write to, so that a bug is never hidden behind a one-line note.

The data folder is $CLAUDE_PLUGIN_DATA (or ~/.dovestar without it), never a project or a
repository. errors.log holds the most recent full error reports, at most LOG_LIMIT bytes: the
oldest reports are dropped first.
"""
import os
import time
import traceback

try:
    import fcntl
except ImportError:   # Windows: no file locks here, and hooks rarely run side by side on one file
    fcntl = None

LOG_LIMIT = 64 * 1024
SEPARATOR = "\n=== "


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


def trimmed(text):
    """At most LOG_LIMIT bytes: whole reports dropped from the oldest, then a cut if one alone is longer."""
    while len(text.encode("utf-8")) > LOG_LIMIT and SEPARATOR in text[len(SEPARATOR):]:
        text = text[text.index(SEPARATOR, len(SEPARATOR)):]
    return text.encode("utf-8")[-LOG_LIMIT:].decode("utf-8", "ignore")


def lock(f):
    if fcntl is not None:
        fcntl.flock(f, fcntl.LOCK_EX)
