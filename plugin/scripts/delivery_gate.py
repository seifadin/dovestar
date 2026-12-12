"""Dovestar delivery gate (PreToolUse, every tool): blocks handing work over while this chat's
open-points list still has open points (Ready and Done). Exit 2 with the reason blocks the tool.

Handing over means a tool that sends work out of the session: sending files, publishing or editing
artifacts, writing project documents, writing to GitHub. A project adds its own tools under
"## Delivery tools" in .dovestar/profile.md (one tool name or regular expression per "- " line).
Every other tool passes untouched. Input it can't read passes too, with a note: a gate on every tool
that failed closed would stop all work, and the release guard stays the hard stop for releases. Once
a tool is known to hand work over, a list that exists but can't be read blocks it.
Known gap: work handed over by a shell command (for example `gh pr create`, `curl`) isn't gated;
the release guard covers pushes, publishing and deploying only.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from open_points import open_points, path_for

# Tool names as Claude sees them; the server part may carry a prefix in other environments
# (mcp__<prefix>claude-artifacts__…), so it is matched loosely. GitHub: every tool but reads.
DELIVERY = [
    r"SendUserFile",
    r"mcp__.*claude-artifacts__(publish_files|publish_version|edit_version|create_from_type|copy_file|copy_asset|upload_asset|delete_artifact)",
    r"mcp__.*Claude_Docs__(batch|update|create|delete)",
    r"mcp__.*github__(?!(?:get|list|search)_)(?!.*_read$).+",
]
PROJECT_WRITES = {"project_write", "project_delete"}


def project_tools(cwd):
    """Extra delivery tools from the project's profile, if it has one on disk."""
    for base in filter(None, (os.environ.get("CLAUDE_PROJECT_DIR"), cwd)):
        path = os.path.join(base, ".dovestar", "profile.md")
        try:
            text = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        section = re.search(r"^## Delivery tools\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
        if section:
            return [m.strip().strip("`") for m in re.findall(r"^- (.+)$", section.group(1), re.M)]
    return []


def is_delivery(tool, tool_input, cwd):
    if tool == "Projects":
        method = tool_input.get("method") if isinstance(tool_input, dict) else None
        if isinstance(method, str):
            return method.strip().lower() in PROJECT_WRITES
        return any(w in str(tool_input).lower() for w in PROJECT_WRITES)   # malformed input: judge by its text
    for pattern in DELIVERY + project_tools(cwd):
        try:
            if re.fullmatch(pattern, tool):
                return True
        except re.error:
            sys.stderr.write(f"Dovestar delivery gate: ignored the profile's delivery tool {pattern!r}, "
                             "which isn't a valid pattern; fix it under '## Delivery tools'.\n")
    return False


def main():
    try:
        data = json.loads(sys.stdin.read())
        if not isinstance(data, dict):
            raise ValueError
    except ValueError:
        sys.stderr.write("Dovestar delivery gate: could not read the hook input; the tool was let through.\n")
        return 0
    tool = str(data.get("tool_name") or "")
    if not is_delivery(tool, data.get("tool_input"), str(data.get("cwd") or "")):
        return 0
    session = data.get("session_id")
    try:
        still_open = open_points(session)
    except OSError as error:
        sys.stderr.write(f"Dovestar: {tool} hands work over, but the open-points list {path_for(session)} "
                         f"can't be read ({error.__class__.__name__}). Fix or remove it first.\n")
        return 2
    if not still_open:
        return 0
    shown = "\n".join(f"  - {p}" for p in still_open[:8]) + ("\n  - …" if len(still_open) > 8 else "")
    sys.stderr.write(
        f"Dovestar: {tool} hands work over, but {len(still_open)} point(s) are still open in "
        f"{path_for(session)}:\n{shown}\n"
        "Settle each one with the user (done, decided, or set aside by them) and tick it ('- [x]') first.\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as error:   # never a traceback: say what happened, and let the tool through
        sys.stderr.write(f"Dovestar delivery gate: unexpected {error.__class__.__name__}; the tool was let through.\n")
        sys.exit(0)
