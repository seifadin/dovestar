"""Dovestar plan file: the confirmed plan as the guards read it. One file per chat in <data>/plans/,
next to the open-points list; the prompt hook prints its path on every message.

Skills call only this script:
  python3 plan_file.py write    --file F --from PLAN.json      validate, save as "planned" (an existing
                                                               profile snapshot is kept unless PLAN has one)
  python3 plan_file.py snapshot --file F --project DIR         store the settings the guards read, in layers: built-in,
                                                               the project's detected facts, its overrides file (a
                                                               confirmed plan goes back to "planned", as a rewrite does)
                       (or --from OVERRIDES.md [--project DIR] for an overrides text held elsewhere)
  python3 plan_file.py state    --file F --to building|checking|delivering     forward only ("delivered" is set
                                                               only by the delivery hook, at a hand-over)
  python3 plan_file.py show     --file F
  python3 plan_file.py score    --file F     the estimate against the allowance row for its size
  python3 plan_file.py fit      --file F     the size the ladder gives the plan's scores

Exit 0, or 2 with the reason on stderr. "confirmed" is never set here: only the prompt hook sets it,
from the work owner's own message (record_confirmation).
"""
import json
import os
import sys
import time

import profile_snapshot
from hook_support import chat_file, data_folder, glob_match, locked, read_json, write_json

STATES = ["planned", "confirmed", "building", "checking", "delivering", "delivered"]
SIZES = ["XS", "S", "M", "L"]
RISKS = ["low", "normal", "high"]
SETTABLE = ["building", "checking", "delivering"]   # "delivered" only by the delivery hook, at a hand-over
# What the ladder scores (ladder, The ladder): numbers, and whether users can see the change. Risk comes from the parts.
SCORE_NUMBERS = ("files", "lines", "surfaces", "unknowns")
HERE = os.path.dirname(os.path.abspath(__file__))


class NotAPlan(ValueError):
    def __init__(self, path):
        super().__init__(f"{path} is not a plan file")


MIN_ARGS = 2   # the script's name and the command


def folder():
    return os.path.join(data_folder(), "plans")


def path_for(session_id):
    return chat_file(folder(), session_id, ".json")


def defaults():
    return read_json(os.path.join(HERE, "defaults.json"), {})


def part_problems(i, part):
    label = f"parts[{i}]"
    if not isinstance(part, dict):
        return [f"{label} is not an object"]
    found = [f"{label}.{key} must be a non-empty string" for key in ("name", "owner", "role")
             if not isinstance(part.get(key), str) or not part[key]]
    if part.get("risk") not in RISKS:
        found.append(f"{label}.risk must be one of {', '.join(RISKS)}")
    files = part.get("files")
    if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
        found.append(f"{label}.files must be a list of globs")
    return found


def score_problems(plan):
    """The ladder's scores and the turns estimate every new plan carries (no size is assumed)."""
    scores = plan.get("scores")
    if not isinstance(scores, dict):
        found = [("scores must be an object: files, lines, surfaces, unknowns (whole numbers) and visible (true or "
                  "false), the ladder's scores for the work")]
    else:
        found = [f"scores.{key} must be a whole number, 0 or more" for key in SCORE_NUMBERS
                 if not whole(scores.get(key))]
        if not isinstance(scores.get("visible"), bool):
            found.append("scores.visible must be true or false")
    if isinstance(scores, dict) and whole(scores.get("files")) and scores["files"] < len(named_files(plan)):
        found.append(f"scores.files ({scores['files']}) is fewer than the {len(named_files(plan))} files the parts "
                     "name")
    if isinstance(scores, dict) and whole(scores.get("surfaces")) and scores["surfaces"] < 1:
        found.append("scores.surfaces must be 1 or more")
    turns = (plan.get("estimate") or {}).get("turns") if isinstance(plan.get("estimate"), dict) else None
    if not whole(turns) or turns < 1:
        found.append("estimate.turns must be a whole number, 1 or more: the main session's model responses the work "
                     "should take (ladder, Fit)")
    return found


GLOB_MARKS = set("*?[")


def listed_files(plan):
    """Every file or glob the parts list, each written one way (./a.py is a.py)."""
    return {os.path.normpath(f) for p in (plan or {}).get("parts") or [] if isinstance(p, dict)
            and isinstance(p.get("files"), list) for f in p["files"] if isinstance(f, str) and f}


def named_files(plan):
    """The distinct files the parts name outright (a glob counts as none: it may match one file or many)."""
    return {f for f in listed_files(plan) if not GLOB_MARKS & set(f)}


def whole(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def highest_risk(plan):
    risks = [p.get("risk") for p in plan.get("parts") or [] if isinstance(p, dict) and p.get("risk") in RISKS]
    return max(risks, key=RISKS.index) if risks else "low"


def fits(row, scores, risk):
    """Whether work with these scores fits a row of the ladder's fit table (a limit of null is no limit)."""
    for key in SCORE_NUMBERS:
        limit = row.get(key)
        if limit is not None and scores[key] > limit:
            return False
    if row.get("risk") in RISKS and RISKS.index(risk) > RISKS.index(row["risk"]):
        return False
    return not (scores["visible"] and row.get("visible") is False)


def fit(plan):
    """The smallest size whose row of the ladder's fit table (defaults' ladderFit) holds the plan's scores and its
    highest risk, or None when no row does or the scores are missing."""
    if score_problems(plan):
        return None
    rows = {r.get("size"): r for r in defaults().get("ladderFit", []) if isinstance(r, dict)}
    risk = highest_risk(plan)
    return next((size for size in SIZES if size in rows and fits(rows[size], plan["scores"], risk)), None)


def problems(plan):
    """What is wrong with a plan's shape, as plain sentences (none when it is fine)."""
    if not isinstance(plan, dict):
        return ["the plan is not a JSON object"]
    found = []
    if plan.get("size") not in SIZES:
        found.append(f"size must be one of {', '.join(SIZES)}")
    parts = plan.get("parts")
    if not isinstance(parts, list) or not parts:
        found.append("parts must be a non-empty list")
        parts = []
    for i, part in enumerate(parts):
        found += part_problems(i, part)
    for key, kind in (("reuse", list), ("team", list), ("estimate", dict)):
        if key in plan and not isinstance(plan[key], kind):
            found.append(f"{key} must be a {kind.__name__}")
    for i, item in enumerate(plan.get("reuse") or []):
        if not (isinstance(item, dict) and isinstance(item.get("need"), str) and isinstance(item.get("reuses"), str)):
            found.append(f"reuse[{i}] needs text for need and reuses")
    for i, item in enumerate(plan.get("team") or []):
        if not isinstance(item, dict) or not isinstance(item.get("role"), str):
            found.append(f"team[{i}] needs a role")
    if "mainModel" in plan and not isinstance(plan["mainModel"], str):
        found.append("mainModel must be the main session's model ID, as text")
    if "profile" in plan and not isinstance(plan["profile"], dict):
        found.append("profile must be an object")
    return found


def load(path):
    """The plan in a file, or None when there is none. Raises ValueError for a file that is not a plan."""
    plan = read_json(path)
    if plan is None:
        return None
    if not isinstance(plan, dict) or plan.get("state") not in STATES:
        raise NotAPlan(path)
    return plan


def save(path, plan):
    write_json(path, plan)


def owner_for_path(plan, rel):
    """The owners of the plan's parts whose files match this project-relative path."""
    if not plan:
        return set()
    return {p["owner"] for p in plan.get("parts", [])
            if isinstance(p, dict) and any(glob_match(g, rel) for g in p.get("files", []))}


def is_confirmed(plan):
    """Confirmed and not yet delivered: a delivered plan has ended, so it confirms no new work."""
    if not plan or plan.get("state") not in STATES:
        return False
    return STATES.index("confirmed") <= STATES.index(plan["state"]) < STATES.index("delivered")


def was_confirmed(plan):
    """Confirmed at some point, delivered included: the hand-over checks still apply to a delivered plan's work."""
    return bool(plan) and plan.get("state") in STATES and STATES.index(plan["state"]) >= STATES.index("confirmed")


def end_at_handover(plan):
    """After a hand-over that the guards let through, a plan being delivered has ended (True when it moved)."""
    if plan and plan.get("state") == "delivering":
        plan["state"] = "delivered"
        return True
    return False


def widened(plan, owner, rel):
    """The plan with rel added to the first part the owner holds, its files score one higher, and the size the
    ladder then gives it; (None, None) when the owner holds no part."""
    part = next((i for i, p in enumerate(plan.get("parts") or []) if isinstance(p, dict) and p.get("owner") == owner),
                None)
    if part is None:
        return None, None
    grown = json.loads(json.dumps(plan))
    grown["parts"][part]["files"] = [*grown["parts"][part].get("files", []), rel]
    if isinstance(grown.get("scores"), dict) and whole(grown["scores"].get("files")):
        grown["scores"]["files"] += 1
    return grown, fit(grown)


def record_confirmation(plan, prompt_id):
    """Mark a planned plan confirmed by the work owner's own message (only the prompt hook calls this); from now
    on it is work in hand, through rewrites and snapshots, until it is delivered."""
    plan["state"] = "confirmed"
    plan["inHand"] = True
    plan["confirmedBy"] = {"promptId": prompt_id, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}


def score(plan):
    """"within" or "over: <what>" for the plan's estimate against the allowance row for its size."""
    row = next((r for r in defaults().get("allowance", []) if r["size"] == plan.get("size")), None)
    estimate = plan.get("estimate") or {}
    if row is None:
        return "over: no allowance row for this size"
    over = [f"{label} ({estimate[key]} against {row[limit]})"
            for key, limit, label in (("agentRuns", "agents", "agent runs"), ("checkRuns", "checkRuns", "check runs"),
                                      ("rounds", "rounds", "rounds"))
            if isinstance(estimate.get(key), (int, float)) and estimate[key] > row[limit]]
    return "over: " + ", ".join(over) if over else "within"


def fail(reason):
    sys.stderr.write(f"plan_file.py: {reason}\n")
    sys.exit(2)


def option(args, name):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else None


def read_source(args):
    source = option(args, "--from")
    if not source:
        fail("--from is needed")
    try:
        with open(source, encoding="utf-8-sig") as f:
            return f.read()
    except OSError as error:
        return fail(f"cannot read {source}: {error}")


def hooks_silent(path):
    """Warn when no Dovestar hook has run in this chat: its state file (beside the plans folder, with the plan
    file's name) records no message seen by the prompt hook. The guards then aren't running here: a host that
    doesn't run plugin hooks (such as a cloud thread of a Project), or hooks turned off."""
    state = os.path.join(os.path.dirname(os.path.dirname(path)), "state", os.path.basename(path))
    found = read_json(state)
    timings = found.get("timings") if isinstance(found, dict) else None
    prompt = timings.get("prompt") if isinstance(timings, dict) else None
    runs = prompt.get("runs") if isinstance(prompt, dict) else None
    if not (isinstance(runs, int) and runs > 0):
        sys.stderr.write("plan_file.py: warning: no Dovestar hook has run in this chat, so the guards aren't "
                         "checking this work here (a host that doesn't run plugin hooks, or hooks turned off). The "
                         "plan is written; follow the rules by hand, or run the work where the hooks run.\n")


def write_command(path, args):
    try:
        plan = json.loads(read_source(args))
    except ValueError as error:
        fail(f"the plan is not valid JSON: {error}")
    found = problems(plan) + (score_problems(plan) if isinstance(plan, dict) else [])
    if found:
        fail("; ".join(found))
    hooks_silent(path)
    sized = fit(plan)
    if sized != plan["size"]:
        fail(f"size {plan['size']} isn't the ladder's size for these scores (highest risk {highest_risk(plan)}): "
             + (f"they fit {sized}, the smallest row that holds them (the fit table in the ladder)" if sized else
                "no row of the ladder's fit table holds them"))
    old = load(path)
    plan = {**plan, "version": 1, "state": "planned", "confirmedBy": None}
    # A plan written over one that isn't work in hand (a delivered plan, or one never confirmed, as a plan handed
    # over by an older Dovestar is) starts its own counts once confirmed (record_confirmation). A rewrite before
    # that yes keeps what it follows; a rewrite of confirmed work in hand keeps the counts.
    # "inHand" marks work confirmed once and not yet delivered; it survives rewrites and snapshots until delivery.
    plan.pop("inHand", None)
    if old and old.get("inHand") and old.get("state") != "delivered":
        plan["inHand"] = True
        plan.pop("follows", None)
    elif old and old.get("state") in ("planned", "delivered"):
        plan["follows"] = old.get("follows") or old["state"]
    else:
        plan.pop("follows", None)
    if "profile" not in plan and old and "profile" in old:
        plan["profile"] = old["profile"]
    save(path, plan)


def snapshot_command(path, plan, args):
    """The settings the guards will read for this plan, in layers (decision 0023): from --project, the project's
    folder (its detected facts and its overrides file, when it has one); or from --from, an overrides file's text,
    with the detected facts of --project when it is given too."""
    project = option(args, "--project")
    if option(args, "--from"):
        plan["profile"] = profile_snapshot.layered(read_source(args), project, "snapshot")
    elif project:
        plan["profile"] = profile_snapshot.load_disk(project, explicit=True)
        plan["profile"]["source"] = "snapshot"
    else:
        fail("--project (the project's folder) or --from (its overrides file) is needed")
    if is_confirmed(plan):   # what the owner confirmed no longer holds: as with a rewritten plan
        plan["state"], plan["confirmedBy"] = "planned", None
    save(path, plan)


def state_command(path, plan, target):
    if target not in SETTABLE:
        fail(f"--to must be one of {', '.join(SETTABLE)} (only the owner's own message confirms a plan)")
    if not is_confirmed(plan):
        fail("the plan has been delivered; new work needs a new plan" if plan["state"] == "delivered"
             else "the plan is not confirmed yet")
    if STATES.index(target) < STATES.index(plan["state"]):
        fail(f"the plan is already {plan['state']}; states only move forward")
    plan["state"] = target
    save(path, plan)


def main(argv):
    if len(argv) < MIN_ARGS or argv[1] not in ("write", "snapshot", "state", "show", "score", "fit"):
        fail("usage: plan_file.py write|snapshot|state|show|score|fit --file F [--from X] [--to STATE]")
    command, args = argv[1], argv[2:]
    path = option(args, "--file")
    if not path:
        fail("--file is needed")
    try:
        with locked(path):
            plan = load(path)
            if command == "write":
                write_command(path, args)
                return
            if plan is None:
                fail(f"no plan file at {path}: write the plan first")
            if command == "show":
                print(json.dumps(plan, ensure_ascii=False, indent=1))
            elif command == "score":
                print(score(plan))
            elif command == "fit":
                print(fit(plan) or "no row fits")
            elif command == "snapshot":
                snapshot_command(path, plan, args)
            else:
                state_command(path, plan, option(args, "--to"))
    except (OSError, ValueError) as error:
        fail(f"{error.__class__.__name__}: {error}")


if __name__ == "__main__":
    main(sys.argv)
