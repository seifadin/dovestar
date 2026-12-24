"""Dovestar approval: how a plan becomes confirmed (decision 0029).

Three ways, each from the work owner's own message, never from Claude's own words:

- **His answer:** a bare yes (defaults "yes"), or for a plan a bare go-ahead word (defaults "goAhead"), alone or with
  only courtesy words and plain punctuation (bare). A y/N question is answered by a bare yes alone: its stakes are
  higher, and its words are fewer on purpose.
- **His own words:** any other message, where a separate reader finds a clear approval (reading.py).
- **Approval ahead:** a plan may list the work that follows it (`then`); his own confirmation of that plan approves
  those too, within their limits, and the ready gates confirm the next plan of that name with no question while
  every criterion of decision 0029 holds (unmet reads them). A plan started this way keeps the files approved
  (`confirmedBy.approvedPaths`), and a write outside them stops (checks/write.py, outside_plan).
"""
import hashlib
import re

import estimates
import guard_state
import plan_file
from hook_support import glob_match, now

COUNTS = plan_file.ESTIMATE_COUNTS   # agentRuns, checkRuns, rounds, minutes
POLITE_MARKS = ".,!…،؛ \t\n"   # what may sit around an answer; a question mark may not (a question is no yes)
GLOB_MARKS = set("*?[")


def bare(text, words, courtesy):
    """Whether the text is one of the words exactly as listed, alone or with only courtesy words (any case) and plain
    punctuation around it: the one rule for a yes and a go-ahead word."""
    for word in sorted(courtesy, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", " ", text, flags=re.IGNORECASE)
    return text.strip(POLITE_MARKS) in words


def _line_key(line):
    return hashlib.sha256(line.encode("utf-8")).hexdigest()[:16]


def _granted(plan, confirmed_at, open_lines):
    """The entries a plan approves ahead, as the hooks keep them: each tied to the confirmation that granted it (its
    time) and to the open points of that moment (their digests)."""
    if plan_file.ahead_problems(plan):
        return []
    opened = sorted({_line_key(line) for line in open_lines})
    return [{"name": item["name"].strip(), "maxSize": item["maxSize"], "worst": {k: item["worst"][k] for k in COUNTS},
             "paths": list(item["paths"]), "from": plan.get("title") or "the plan before", "grantedAt": confirmed_at,
             "openAtGrant": opened}
            for item in plan.get("then") or []]


def _worst_case(plan):
    estimate = plan.get("estimate") if isinstance(plan.get("estimate"), dict) else {}
    found = {}
    for key in COUNTS:
        points = estimates.three_points(estimate.get(key))
        found[key] = points[2] if points else None
    return found


def _entry_for(plan, standing):
    name = plan.get("name").strip() if isinstance(plan.get("name"), str) else None
    if not name or not isinstance(standing, list):
        return None
    return next((e for e in standing if isinstance(e, dict) and e.get("name") == name), None)


def inside(path, approved):
    """Whether a file (or a part's glob) lies inside the approved globs: a plain file must match one; a glob must sit
    under an approved folder glob ("folder/**") that holds its fixed start, or the approval covers every file ("**"
    or "*"). A path that climbs ("..") is outside."""
    if ".." in path.replace("\\", "/").split("/"):
        return False
    if {g.strip().removeprefix("./").lstrip("/") for g in approved} & {"**", "*"}:
        return True
    if not GLOB_MARKS & set(path):
        return any(glob_match(g.strip().removeprefix("./"), path) for g in approved)
    fixed = re.split(r"[*?\[{]", path, maxsplit=1)[0].removeprefix("./").lstrip("/")
    folders = [g.strip().removeprefix("./").lstrip("/") for g in approved]
    return any(g.endswith("/**") and not GLOB_MARKS & set(g[:-3]) and fixed.startswith(g[:-2]) for g in folders)


def _entry_problems(entry):
    worst = entry.get("worst")
    if entry.get("maxSize") not in plan_file.SIZES or not isinstance(worst, dict) or \
            any(not plan_file.whole(worst.get(k)) for k in COUNTS) or not isinstance(entry.get("paths"), list) or \
            not entry["paths"] or any(not isinstance(p, str) or not p.strip() for p in entry["paths"]) or \
            not isinstance(entry.get("openAtGrant", []), list) or \
            any(not isinstance(k, str) for k in entry.get("openAtGrant", [])) or \
            not isinstance(entry.get("from"), str) or not entry["from"].strip():
        return ["the approval ahead kept in the state is malformed, so it approves nothing"]
    return []


def unmet(plan, state, open_lines):
    """Why the plan can't be confirmed by approval ahead, as plain sentences (none when every criterion holds)."""
    if not plan or plan.get("state") != "planned":
        return ["the plan is not waiting for a yes"]
    if plan.get("follows") != "delivered":
        return ["the plan does not follow a delivered one (approval ahead is for the next piece of work)"]
    entry = _entry_for(plan, state.get("approvedAhead"))
    if entry is None:
        return [f"no approval ahead names {plan.get('name')!r}" if plan.get("name") else
                "the plan has no name to match an approval ahead"]
    found = _entry_problems(entry)
    if found:
        return found
    if entry.get("grantedAt") is None or entry.get("grantedAt") != state.get("confirmedAt"):
        return ["the approval was not granted by the plan that was just delivered"]
    return _limit_problems(plan, entry) + _asking_problems(plan, entry, open_lines)


def _limit_problems(plan, entry):
    """What the plan holds past the approval's limits: its size, its worst case, its files."""
    found = []
    size = plan.get("size")
    if size not in plan_file.SIZES:
        found.append("it gives no size")
    elif plan_file.SIZES.index(size) > plan_file.SIZES.index(entry["maxSize"]):
        found.append(f"its size {size} is larger than the {entry['maxSize']} approved")
    worst = _worst_case(plan)
    for key in COUNTS:
        if worst[key] is None:
            found.append(f"its estimate gives no {key}")
        elif worst[key] > entry["worst"][key]:
            found.append(f"its worst case of {worst[key]} {key} is past the {entry['worst'][key]} approved")
    outside = sorted(f for f in plan_file.listed_files(plan) if not inside(f, entry["paths"]))
    if outside:
        found.append(f"it touches files outside those approved: {', '.join(outside[:5])}")
    return found


def _asking_problems(plan, entry, open_lines):
    """What the plan still asks the work owner: its questions, a decision routed to him, a point raised since."""
    found = []
    if not isinstance(plan.get("questions"), list):
        found.append("it does not say that it asks nothing (an empty questions list)")
    elif plan["questions"]:
        found.append(f"it asks {len(plan['questions'])} question(s)")
    decisions = [h for h in plan.get("housekeeping") or [] if isinstance(h, dict) and h.get("route") == "decision"]
    if decisions:
        found.append(f"its housekeeping review routes {len(decisions)} finding(s) to the work owner's decision")
    risks = plan_file.open_risks(plan)
    if risks:
        found.append(f"it leaves {len(risks)} assumption(s) unchecked, a risk only the work owner accepts")
    before = set(entry.get("openAtGrant") or [])
    new = [line for line in open_lines if _line_key(line) not in before]
    if new:
        found.append(f"the open-points list has {len(new)} open point(s) raised since the approval")
    return found


def describe(entries):
    """One line per entry, for the note the work owner reads when he confirms."""
    return "; ".join(f"{e['name']} up to size {e['maxSize']}, worst case "
                     + ", ".join(f"{e['worst'][k]} {k}" for k in COUNTS)
                     + f", within {', '.join(e['paths'])}" for e in entries)


def confirm(ctx, prompt_id, open_lines=(), ahead_from=None):
    """Record the plan in hand as confirmed: by the work owner's own message (prompt_id; what the plan approves ahead
    replaces any earlier approval), or by his approval ahead (ahead_from: the entry used; the approval is used up,
    the plan keeps its files, and it grants nothing). Returns the entries granted."""
    plan, state = ctx.plan, ctx.state
    plan_file.record_confirmation(plan, prompt_id)
    if ahead_from:
        plan["confirmedBy"] = {**plan["confirmedBy"], "approvedAhead": ahead_from["from"],
                               "approvedPaths": list(ahead_from["paths"])}
    if plan.pop("follows", None):   # new work, not a rewrite of work in hand: its own counts, once
        guard_state.start_plan_counts(state)
    state["confirmedAt"] = now()
    state["startedAt"] = state.get("startedAt") or state["confirmedAt"]   # the sprint's first yes
    entries = [] if ahead_from else _granted(plan, state["confirmedAt"], open_lines)
    state["approvedAhead"] = entries
    ctx.plan_dirty = True
    return entries


def confirm_ahead(ctx, open_lines):
    """At a ready gate: confirm a planned plan by approval ahead when every criterion holds. Returns the note for the
    work owner, or None when it can't (unmet says why)."""
    standing = ctx.state.get("approvedAhead")
    if not standing or unmet(ctx.plan, ctx.state, open_lines):
        return None
    entry = _entry_for(ctx.plan, standing)
    confirm(ctx, None, ahead_from=entry)
    ctx.cache["approvedAheadUsed"] = (
        f"Dovestar: {entry['name']} is confirmed by the approval given ahead with {entry['from']}: it follows that "
        f"delivered work, asks nothing, and stays within size {entry['maxSize']}, the worst case and the files "
        "approved. It approves nothing ahead of its own.")
    return ctx.cache["approvedAheadUsed"]
