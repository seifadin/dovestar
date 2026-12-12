"""Dovestar reminder (UserPromptSubmit): runs whenever the user sends a message, and adds a short
reminder to the context: the scope line, Ready and Done with this chat's open-points file, and
whole output. It never blocks a message: on any problem it still prints the reminder, without
the file's path.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from open_points import path_for, folder, open_points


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
    lines = [
        "Dovestar reminder:",
        "- Before acting, open your reply with one line: Scope: … · Not: … · Stop: … "
        "State your reading of any ambiguous word, or ask when a wrong reading would be costly. "
        "A reply that only answers a question needs no scope line.",
        "- Ready and Done: keep every point raised in this chat in the open-points file"
        + (f" {where}" if where else "")
        + ", one per line, '- [ ] point' while open, '- [x] point' once done, decided or set aside by the user. "
        "Start no work whose description is unsettled; finish or hand over nothing while a point is open.",
        "- Judge every check on its whole output: never shorten it, report every warning.",
    ]
    if still_open:
        lines.append(f"- Open now ({len(still_open)}): " + "; ".join(still_open[:5]) + ("; …" if len(still_open) > 5 else ""))
    print("\n".join(lines))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # a reminder must never stop the user's message
        print("Dovestar reminder: scope line first; settle open points before handing anything over; read whole outputs.")
