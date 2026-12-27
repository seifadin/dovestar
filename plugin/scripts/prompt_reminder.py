"""Dovestar reminder text (the prompt stage's working_reminder): added to the context whenever the user
sends a message: the scope line on three lines, Ready and Done with this chat's open-points file, whole
output, and the paths of this chat's plan file and state file. The reminder itself never blocks a message.
"""

SHOWN_POINTS = 5   # open points named in the reminder
# Printed when the full reminder can't be (guard.sh prints the same line without python3).
FALLBACK = ("Dovestar reminder: open your reply with three lines, • Scope: … • Not: … • Stop: …; settle open points "
            "before handing anything over; read whole outputs.")


def reminder(where, still_open, files=(None, None), later=0, unseen=None):
    """files: the paths of the plan file and the state file; unseen: what the guards don't see in this host."""
    plan_path, state_path = files
    lines = [
        "Dovestar reminder:",
        ("- Scope line: before acting, open your reply with exactly these three lines (a reply that only answers "
         "a question needs none). State your reading of any ambiguous word, or ask when a wrong reading would be "
         "costly."),
        "• Scope: <what will be done>",
        "• Not: <what won't be done>",
        "• Stop: <where the work stops>",
        "- Ready and Done: keep every point raised in this chat in the open-points file"
        + (f" {where}" if where else "")
        + ", one per line, '- [ ] Question: ...' (waits on the work owner; stops the work) or '- [ ] Task: ...' while "
        "open, '- [ ] Later: ...' when the work owner himself put it off (it then holds nothing up), '- [x] ...' once "
        "done, decided or set aside by the work owner. Start nothing before the Ready checklist is met; finish or "
        "hand over nothing before Done is met or while a point is open.",
        "- Whole output: judge every check on its whole output; never shorten it, report every warning.",
    ]
    if still_open:
        shown = "; ".join(still_open[:SHOWN_POINTS]) + ("; …" if len(still_open) > SHOWN_POINTS else "")
        lines.append(f"- Open now ({len(still_open)}): {shown}")
    if later:
        lines.append(f"- Put off by the work owner, still on the list: {later}. Name them when the work ends.")
    if unseen:
        lines.append(f"- The guards don't see everything in this tool: {unseen}. Keep the rules there yourself: no "
                     "push or release, and no change before the yes.")
    if plan_path:
        lines.append(f"Dovestar plan file: {plan_path}")
    if state_path:
        lines.append(f"Dovestar state file: {state_path}")
    return "\n".join(lines)
