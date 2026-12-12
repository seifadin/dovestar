"""Dovestar open points: where a chat's list lives, and what is still open in it.

One file per chat (session), in the plugin's own data folder, never in a project or a repository:
    $CLAUDE_PLUGIN_DATA/open-points/<session id>.md      (or ~/.dovestar/open-points/ without it)
One point per line: "- [ ] point" while open; "- [x] point" once it is done, decided, or set aside
by the user. Used by prompt_reminder.py (which names the file) and delivery_gate.py (which reads it).
"""
import hashlib
import os
import re

# An unticked box in any list style ("-", "*", "+", "1.", "1)", quoted with ">"), any indent and
# spacing; linear, so a very long line stays fast.
OPEN = re.compile(r"[ \t>]*(?:[-*+]|\d+[.)])[ \t]*\[[ \t]?\]")


def folder():
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(os.path.expanduser("~"), ".dovestar")
    return os.path.join(base, "open-points")


def path_for(session_id):
    name = session_id if isinstance(session_id, str) and session_id.strip(".") else "unknown-session"
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if len(safe) > 100:   # file names have a length limit; keep long ids distinct with a digest
        safe = safe[:80] + "-" + hashlib.sha256(name.encode()).hexdigest()[:16]
    return os.path.join(folder(), safe + ".md")


def open_points(session_id):
    """The points still open in this chat's list; none when the file doesn't exist.
    Raises OSError when the list exists but can't be read."""
    try:
        with open(path_for(session_id), encoding="utf-8-sig", errors="replace") as f:
            found = []
            for line in f:
                m = OPEN.match(line)
                if m:
                    found.append(line[m.end():].strip() or "(a point with no text)")
            return found
    except FileNotFoundError:
        return []
