"""Dovestar reminder (UserPromptSubmit): runs whenever the user sends a message, and adds a short
reminder to the context: the scope line, Ready and Done with this chat's open-points file, and
whole output. It never blocks a message: on any problem it still prints the reminder, without
the file's path.
"""
import json
import os
import sys

from hook_support import record_error
from open_points import folder, open_points, path_for

SHOWN_POINTS = 5   # open points named in the reminder
# Printed when the full reminder can't be (prompt-reminder.sh prints the same line without python3).
FALLBACK = ("Dovestar reminder: scope line first (Scope: … · Not: … · Stop: …); settle open points before "
            "handing anything over; read whole outputs.")


def reminder(where, still_open):
    lines = [
        "Dovestar reminder:",
        ("- Scope line (card 0013): before acting, open your reply with one line: Scope: … · Not: … · Stop: … "
         "State your reading of any ambiguous word, or ask when a wrong reading would be costly. "
         "A reply that only answers a question needs no scope line."),
        "- Ready and Done (card 0014): keep every point raised in this chat in the open-points file"
        + (f" {where}" if where else "")
        + ", one per line, '- [ ] point' while open, '- [x] point' once done, decided or set aside by the "
        "work owner. Start nothing before the Ready checklist is met; "
        "finish or hand over nothing before Done is met or while a point is open.",
        "- Whole output (card 0012): judge every check on its whole output; never shorten it, report every warning.",
    ]
    if still_open:
        shown = "; ".join(still_open[:SHOWN_POINTS]) + ("; …" if len(still_open) > SHOWN_POINTS else "")
        lines.append(f"- Open now ({len(still_open)}): {shown}")
    return "\n".join(lines)


def main():
    try:
        data = json.loads(sys.stdin.read() or "{}")
        session = data.get("session_id") if isinstance(data, dict) else None
    except ValueError:
        session = None
    where, still_open = "", []
    if session:
        os.makedirs(folder(), exist_ok=True)
        where = path_for(session)
        still_open = open_points(session)
    print(reminder(where, still_open))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # the safety net: a reminder must never stop the user's message
        log = record_error("reminder")
        print(FALLBACK + (f" (The reminder failed; details: {log}.)" if log else ""))
