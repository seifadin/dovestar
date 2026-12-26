"""Checks of the compaction stage: before the conversation is compacted (PreCompact)."""
import os
import time

import guard_state
import plan_file
from hook_support import chat_file
from open_points import later_points, open_points, path_for

from checks import check


def snapshot_path(ctx):
    return chat_file(os.path.join(ctx.data_dir, "snapshots"), ctx.session, ".md")


def points(ctx):
    try:
        return open_points(ctx.session) + later_points(ctx.session)
    except OSError:
        return []


@check()
def save_snapshot(ctx):
    plan = ctx.plan or {}
    where = f"state: {plan.get('state', 'none')}, size: {plan.get('size', '?')}"
    counts = (f"agent runs so far: {ctx.state['agentRuns']}; check runs: {sum(ctx.state['checkRuns'].values())}; "
              f"re-check rounds: {ctx.state['rounds']}")
    lines = [f"# Dovestar snapshot, {time.strftime('%Y-%m-%d %H:%M:%S')}", "",
             f"- Plan file: {plan_file.path_for(ctx.session)} ({where})",
             f"- State file: {guard_state.path_for(ctx.session)}",
             f"- Open-points file: {path_for(ctx.session)}",
             f"- Counts: {counts}"]
    if ctx.state.get("pending"):
        lines.append(f"- A question waits for the user's answer: {ctx.state['pending']['message']}")
    lines += ["", "## Parts and owners"]
    lines += [f"- {p.get('name')}: {p.get('owner')} ({p.get('risk')}): {', '.join(p.get('files', []))}"
              for p in plan.get("parts", [])]
    lines += ["", "## Open points"] + [f"- {p}" for p in points(ctx)]
    os.makedirs(os.path.dirname(snapshot_path(ctx)), exist_ok=True)
    with open(snapshot_path(ctx), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


@check()
def keep_instructions(ctx):
    still_open = points(ctx)
    text = ("Dovestar: in the summary keep, word for word where short: every open point (the list is in "
            f"{path_for(ctx.session)}), every decision and who made it, the plan file's path "
            f"({plan_file.path_for(ctx.session)}) and state ({(ctx.plan or {}).get('state', 'none')}), "
            f"each part's files and owner, and the snapshot file's path ({snapshot_path(ctx)}).")
    if still_open:
        text += " Open now: " + "; ".join(still_open[:10]) + "."
    return {"note": text}
