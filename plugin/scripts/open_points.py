"""Dovestar open points: where a chat's list lives, and what is still open in it.

One file per chat (session), in the plugin's own data folder, never in a project or a repository:
    <the plugin's data folder>/open-points/<session id>.md      (hook_support.data_folder)
One point per line: "- [ ] point" while open; "- [x] point" once it is done, decided, or set aside
by the user. Used by prompt_reminder.py (which names the file) and delivery_gate.py (which reads it).
"""
import os
import re

from hook_support import chat_file, data_folder

# An unticked box in any list style ("-", "*", "+", "1.", "1)", quoted with ">"), any indent and
# spacing; linear, so a very long line stays fast.
OPEN = re.compile(r"[ \t>]*(?:[-*+]|\d+[.)])[ \t]*\[[ \t]?\]")


def folder():
    return os.path.join(data_folder(), "open-points")


def path_for(session_id):
    return chat_file(folder(), session_id, ".md")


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
