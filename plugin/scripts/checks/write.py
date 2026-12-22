"""Checks of the write stage: before an Edit, Write or NotebookEdit."""
import os
import re

import approval
import plan_file
from hook_support import base_role

from checks import check
from checks.prompt import open_lines

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATTERNS_FILE = os.path.join(HERE, "secret-patterns.txt")


def not_ready(ctx):
    """The finding when no plan is confirmed yet (shared with the agent-start stage), else None."""
    if plan_file.is_confirmed(ctx.plan):
        return None
    lines = open_lines(ctx) if ctx.plan and ctx.state.get("approvedAhead") else None
    note = approval.confirm_ahead(ctx, lines) if lines is not None else None
    if note:
        ctx.cache["approvedAheadNote"] = note   # the gate that asked says it (ahead_note)
        return None
    if not ctx.plan:
        return {"finding": "there is no plan file for this chat, so nothing is confirmed.",
                "fix": "write the plan with the plan skill and ask the work owner to confirm it"}
    if ctx.plan.get("state") == "delivered":
        return {"finding": "the plan was delivered, so it confirms no new work (a small follow-up included).",
                "fix": "size the new work by the ladder, write its plan with the plan skill and ask the work owner "
                       "to confirm it"}
    if ctx.state.get("approvedAhead"):
        why = approval.unmet(ctx.plan, ctx.state, lines) if lines is not None else \
            ["the open-points list can't be read, so nothing is known to be settled"]
        ahead = f" It can't start on the approval given ahead: {'; '.join(why)}."
    else:
        ahead = ""
    return {"finding": f"the plan is not confirmed yet.{ahead}",
            "fix": "ask the work owner to confirm the plan, then try again"}


def ahead_note(ctx, result=None):
    """A gate's result with the note of a confirmation by approval ahead, when not_ready just made one."""
    note = ctx.cache.pop("approvedAheadNote", None)
    if not note:
        return result
    if result and result.get("finding"):   # the engine says it beside the finding (approvedAheadUsed)
        return result
    ctx.cache["approvedAheadShown"] = True
    if not result:
        return {"note": note}
    return {**result, "note": f"{note} {result['note']}"} if result.get("note") else {**result, "note": note}


def start_building(ctx):
    if ctx.plan and ctx.plan.get("state") == "confirmed":
        ctx.plan["state"] = "building"
        ctx.plan_dirty = True


@check(fail_closed=True, override=False)
def guard_data_protected(ctx):
    """The hooks' own records (plans, state, the integrity file) are written only by the hooks and the two
    command-line tools, never by an edit: an edit there could confirm a plan or answer a question."""
    path = ctx.written_path()
    if path is None or not ctx.is_protected(path):
        return None
    return {"finding": f"{path} is one of the guards' own records (the plan, state or integrity file); only the hooks "
                       "and the plan_file.py and guard_state.py tools write it.",
            "fix": "use plan_file.py or guard_state.py (their commands are in the plan, run and handoff skills)"}


@check(fail_closed=True)
def ready_gate(ctx):
    path = ctx.written_path()
    if path is None:
        return {"finding": "the write names no file, so it can't be judged.", "fix": None}
    if ctx.is_free_path(path) or ctx.relpath(path) is None:
        return None
    found = not_ready(ctx)
    if found:
        return {"finding": f"writing {ctx.relpath(path)} before the work is ready: {found['finding']}",
                "fix": found["fix"]}
    ctx.after_allow.append(lambda: start_building(ctx))
    return ahead_note(ctx, outside_plan(ctx, ctx.plan_path(path)))


def writer(ctx):
    """Who is writing: the linked agent's owner, "main" for the main session, None for an agent not linked."""
    if not ctx.agent_id:
        return "main"
    me = agent_owner(ctx)
    return me.get("owner") if me else None


def grow(ctx, grown):
    """Put the grown plan in place, keeping the state the plan has by now (start_building may have moved it)."""
    state = ctx.plan.get("state")
    ctx.plan.clear()
    ctx.plan.update({**grown, "state": state})
    ctx.plan_dirty = True


def outside_plan(ctx, rel):
    """A write to a file no part of the confirmed plan holds. A plan started on approval ahead never goes past the
    files approved. Otherwise, while the plan keeps its size, the file joins the
    writer's part and the write goes on, with a note; when it would move the plan up the ladder, the scope is the
    work owner's: under block he is asked (y lets this write through once and moves the plan to the new size);
    under deny, the default, the write is stopped and the plan is written again for his yes."""
    if plan_file.owner_for_path(ctx.plan, rel):
        return None
    approved = (ctx.plan.get("confirmedBy") or {}).get("approvedPaths")
    if isinstance(approved, list) and not approval.inside(rel, approved):   # started on approval ahead (decision 0029)
        return {"finding": f"{rel} is outside the files the work owner approved ahead for this plan "
                           f"({', '.join(approved)}).",
                "fix": "keep to the files approved, or write the plan again with this file for the work owner's yes"}
    owner = writer(ctx)
    grown, size = plan_file.widened(ctx.plan, owner, rel) if owner else (None, None)
    if grown is None:
        who = owner or "an agent not linked to a part"
        return {"finding": f"{rel} is in no part of the plan, and its writer ({who}) holds no part it could join.",
                "fix": "add the file to a part by writing the plan again, and ask the work owner to confirm it"}
    old = ctx.plan.get("size")
    if plan_file.fit(ctx.plan) is None:   # a plan written before plans carried scores: its size can't be rechecked
        ctx.after_allow.append(lambda: grow(ctx, grown))
        return {"note": f"Dovestar: {rel} was not in the plan; it joins {owner}'s part. The plan carries no ladder "
                        "scores (written by an older Dovestar), so its size was not checked again."}
    if size and old in plan_file.SIZES and plan_file.SIZES.index(size) <= plan_file.SIZES.index(old):
        grown["size"] = old
        ctx.after_allow.append(lambda: grow(ctx, grown))
        return {"note": f"Dovestar: {rel} was not in the plan; it joins {owner}'s part, and the plan stays size {old}."}
    grown["size"] = size or "L"
    if ctx.mode == "block":   # moved up only on the work owner's y; a warning alone grows nothing
        ctx.after_allow.append(lambda: grow(ctx, grown))
    return {"finding": f"{rel} is in no part of the plan, and adding it moves the plan from size {old} to "
                       f"{grown['size']} on the ladder.",
            "fix": (f"the work owner can answer y to add it and move the plan to size {grown['size']}, or keep to "
                    "the plan's files" if ctx.mode == "block" else
                    f"keep to the plan's files, or write the plan again at size {grown['size']} for the work "
                    "owner's yes (the scope is his)")}


CASE_MARK = " | case"   # a line ending in it is matched with case (a format with a fixed spelling)


def secret_patterns():
    """[(label, compiled pattern)] from secret-patterns.txt (lines "label | pattern", or "label | pattern | case"
    for a pattern matched with case; the others are matched without)."""
    found = []
    with open(PATTERNS_FILE, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if line and not line.startswith("#"):
                exact = line.endswith(CASE_MARK)
                label, _, pattern = (line[:-len(CASE_MARK)] if exact else line).partition(" | ")
                found.append((label.strip(), re.compile(pattern.strip(), 0 if exact else re.IGNORECASE)))
    return found


def written_text(ctx):
    """What the call writes: Write's content, Edit's new text, a notebook cell's source, each edit of a multi-edit."""
    given = ctx.tool_input
    texts = [given.get(k) for k in ("content", "new_string", "new_source")]
    for edit in given.get("edits") or []:
        if isinstance(edit, dict):
            texts.append(edit.get("new_string"))
    return [t for t in texts if isinstance(t, str)]


@check()
def secrets_in_write(ctx):
    patterns = secret_patterns()
    for text in written_text(ctx):
        for number, line in enumerate(text.splitlines(), 1):
            for label, pattern in patterns:
                if pattern.search(line):
                    return {"finding": f"line {number} of what is written looks like a secret ({label}).",
                            "fix": "keep the value in an environment file the repository ignores, and write only "
                                   "its name here"}
    return None


def agent_owner(ctx):
    """The owner and role linked to the calling agent. An agent not yet linked is linked by its first call only
    when exactly one started-and-unlinked agent has the role the hook names for it (agent_type); with more
    than one such agent, another role, or no agent_type, it stays unknown (None)."""
    me = ctx.state.get("agents", {}).get(ctx.agent_id)
    if me is not None:
        return me
    kind = base_role(ctx.event.get("agent_type"))
    same = [(key, found) for key, found in ctx.state.get("pendingAgents", {}).items()
            if kind and found.get("role") == kind]
    if len(same) != 1:
        return None
    key, me = same[0]
    ctx.state["agents"][ctx.agent_id] = me
    del ctx.state["pendingAgents"][key]
    return me


@check()
def one_owner_per_file(ctx):
    rel = ctx.plan_path(ctx.written_path()) if ctx.agent_id else None
    owners = plan_file.owner_for_path(ctx.plan, rel) if rel else set()
    if not owners:
        return None
    me = agent_owner(ctx)
    if me is None:
        if not ctx.first_use(f"owner of {ctx.agent_id}", False):
            return None
        return ctx.warn_only("this agent's owner is unknown (no brief with an Owner line was linked to it), so "
                             "one owner per file can't be checked for it.",
                             "start each developer with an Owner line in its brief")
    if me.get("owner") in owners:
        return None
    return {"finding": f"{rel} belongs to {', '.join(sorted(owners))}, and {me.get('owner')} is writing it.",
            "fix": "report to the main session instead of touching another part's file"}
