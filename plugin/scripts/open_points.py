"""Dovestar open points: where a chat's list lives, and what is still open in it.

One file per chat (session), in the plugin's own data folder, never in a project or a repository:
    <the plugin's data folder>/open-points/<session id>.md      (hook_support.data_folder)
One point per line while open: "- [ ] Question: ..." for what waits on the user's answer, "- [ ] Task: ..." for work to
do (one with neither mark counts as a question); "- [ ] Later: ..." for one the user himself put off: it stays on the
list and holds nothing up; "- [x] ..." once it is done, decided, or set aside by the user. Used by
prompt_reminder.py (which names the file) and the gates (conditions.py).
"""
import os
import re

from hook_support import chat_file, data_folder

# An unticked box in any list style ("-", "*", "+", "1.", "1)", quoted with ">"), any indent and
# spacing; linear, so a very long line stays fast.
MARKS = "\u200e\u200f\u061c\u202a-\u202e\u2066-\u2069"   # direction marks an editor may put in front
OPEN = re.compile(rf"[\s>{MARKS}]*(?:(?:[-*+•\u2013\u2014]|\d+[.)])[\s{MARKS}]*){{0,3}}\[\s*\](?!\()")


TASK = re.compile(rf"[*_`{MARKS}]*(?:tasks?|(?:ال)?مهمّ?ة)\b[*_`]*\s*(?:\([^)]{{0,40}}\))?\s*:", re.IGNORECASE)


LATER = re.compile(rf"[*_`{MARKS}]*(?:later|لاحق(?:\u064b?\u0627\u064b?)?)[*_`]*\s*(?:\([^)]{{0,80}}\))?\s*:",
                   re.IGNORECASE)


def is_question(point):
    """Whether an open point waits on the user: every one not marked as a task (card 0014)."""
    return not TASK.match(point)


def folder():
    return os.path.join(data_folder(), "open-points")


def path_for(session_id):
    return chat_file(folder(), session_id, ".md")


def open_points(session_id):
    """The points still open in this chat's list, without those put off; none when the file doesn't exist.
    Raises OSError when the list exists but can't be read."""
    return [p for p in unticked(session_id) if not LATER.match(p)]


def later_points(session_id):
    """The points the user put off, each still on the list."""
    return [p for p in unticked(session_id) if LATER.match(p)]


def unticked(session_id):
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
