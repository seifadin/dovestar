"""Dovestar plan file: the confirmed plan as the guards read it. One file per chat in <data>/plans/,
next to the open-points list; the prompt hook prints its path on every message.

Skills call only this script:
  python3 plan_file.py write    --file F --from PLAN.json      validate, save as "planned" (an existing
                                                               profile snapshot is kept unless PLAN has one)
  python3 plan_file.py snapshot --file F --project DIR         store the settings the guards read, in layers: built-in,
                                                               the project's detected facts, its overrides file, and
                                                               the plan's range (estimates.py) (a confirmed plan goes
                                                               back to "planned", as a rewrite does)
                       (or --from OVERRIDES.md [--project DIR] for an overrides text held elsewhere)
  python3 plan_file.py state    --file F --to building|checking|delivering     forward only ("delivered" is set
                                                               only by the delivery hook, at a hand-over)
  python3 plan_file.py show     --file F
  python3 plan_file.py score    --file F     the estimate against the top of the plan's range for its size
                                             (estimates.py: P90 of the project's past sprints, else the
                                             built-in row), with each three-point estimate's PERT mean
  python3 plan_file.py fit      --file F     the size the ladder gives the plan's scores
  python3 plan_file.py reading  --file F     the brief for the yes-reader, on the work owner's last message (reading.py)

Exit 0, or 2 with the reason on stderr. "confirmed" is never set here: only the hooks set it, from the work owner's own
message (record_confirmation, or confirm_by_reading where a reader judged it) or his approval ahead at a ready gate
(approval.py, decision 0029).
"""
import importlib
import json
import os
import re
import sys
import time

import estimates
from hook_support import base_role, chat_file, data_folder, glob_match, locked, read_json, why_unwritten, write_json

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


def rows(value):
    """A plan's list, or [] for anything else: what is wrong with its shape is said by problems()."""
    return value if isinstance(value, list) else []


ROOT_NAME = 2   # "/name" splits into this many steps


def unmatched_paths(label, files):
    """The files a plan lists in a form that names no file of the project (they are compared as paths from its root),
    or that can't be told from one, as an absolute path can't from a pinned one. A leading "/" before a plain name
    stays: it pins a file at the root."""
    found = []
    for f in files:
        given = f.strip()
        steps = given.split("/")
        absolute = (given.startswith("/") and len(steps) > ROOT_NAME) or re.match(r"~(?:/|$)|[A-Za-z]:[\\/]", given)
        if absolute or "\\" in given or {".", "..", ""} & set(steps[given.startswith("/"):]):
            found.append(f"{label} lists {f!r}: write it from the project's root, with no / or ./ before it, as "
                         "src/a.py (a folder as src/**)")
    return found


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
    return found + unmatched_paths(f"{label}.files", files)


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
# The housekeeping review (the explorer's map, step 8): what each finding is, and where it goes.
HOUSEKEEPING_KINDS = ("repetition", "unused", "structure", "patterns", "standard", "refactoring")
HOUSEKEEPING_ROUTES = ("tidy-first", "in-plan", "backlog", "decision")
HOUSEKEEPING_TEXT = ("where", "finding", "source", "reason")
ESTIMATE_COUNTS = ("agentRuns", "checkRuns", "rounds", "minutes")


def housekeeping_problems(plan):
    """What is missing from a plan's housekeeping review, as plain sentences (none when it is complete).
    The plan carries "housekeeping": a list of findings, [] when the review found none. Each finding names where it
    is, what it is, its source (the project's own rule, or the recognised standard) and its reason, its kind, and
    its route: tidying done first in its own commit, a change made in the plan, the backlog, or a decision for the
    work owner. Tidying, and a finding made in the plan, are only in files the plan already holds."""
    if not isinstance(plan, dict):
        return []
    found = plan.get("housekeeping")
    if not isinstance(found, list):
        return ["housekeeping must be a list of the review's findings ([] when it found none)"]
    problems_found = []
    for i, item in enumerate(found):
        label = f"housekeeping[{i}]"
        if not isinstance(item, dict):
            problems_found.append(f"{label} is not an object")
            continue
        problems_found += [f"{label}.{key} must be a non-empty text" for key in HOUSEKEEPING_TEXT
                           if not isinstance(item.get(key), str) or not item[key].strip()]
        if item.get("kind") not in HOUSEKEEPING_KINDS:
            problems_found.append(f"{label}.kind must be one of {', '.join(HOUSEKEEPING_KINDS)}")
        if item.get("route") not in HOUSEKEEPING_ROUTES:
            problems_found.append(f"{label}.route must be one of {', '.join(HOUSEKEEPING_ROUTES)}")
        elif item["route"] in ("tidy-first", "in-plan") and isinstance(item.get("where"), str) and \
                not in_plan(plan, item["where"]):
            problems_found.append(f"{label} is routed {item['route']}, but {item['where']} is in no part of the plan "
                                  "(a finding the change doesn't touch goes to the backlog)")
    return problems_found


ASSUMPTION_SHAPE = "{assumed, where, checked: how it was checked there | risk: what stays open}"


def assumption_problems(plan):
    """What is missing from a plan's assumptions, as plain sentences (none when they are complete). The plan carries
    "assumptions": a list of what it relies on outside its own code, [] when there is nothing. Each says what is
    assumed, where it must hold, and either how it was checked there or the risk that stays open."""
    if not isinstance(plan, dict):
        return []
    given = plan.get("assumptions")
    if not isinstance(given, list):
        return [("assumptions must be a list of what the plan relies on outside its own code ([] when there is "
                 f"nothing), each {ASSUMPTION_SHAPE}")]
    found = []
    for i, item in enumerate(given):
        label = f"assumptions[{i}]"
        if not isinstance(item, dict):
            found.append(f"{label} is not an object of {ASSUMPTION_SHAPE}")
            continue
        found += [f"{label}.{key} must be a non-empty text" for key in ("assumed", "where", "checked", "risk")
                  if (key in item or key in ("assumed", "where"))
                  and not (isinstance(item.get(key), str) and item[key].strip())]
        if ("checked" in item) == ("risk" in item) or set(item) - {"assumed", "where", "checked", "risk"}:
            found.append(f"{label} must be {ASSUMPTION_SHAPE}, with exactly one of checked and risk")
    return found


def open_risks(plan):
    """The assumptions a plan leaves unchecked."""
    given = plan.get("assumptions") if isinstance(plan, dict) else None
    return [a for a in given if isinstance(a, dict) and "risk" in a] if isinstance(given, list) else []


def ahead_problems(plan):
    """What is wrong with a plan's `then` list (the work it approves ahead, decision 0029), as plain sentences (none
    when it is fine or absent): each entry a name, the largest size, a whole number for each count of the worst case,
    and the files it may touch (globs, as a part lists them)."""
    given = plan.get("then")
    if given is None:
        return []
    if not isinstance(given, list):
        return ["then must be a list of the work approved ahead"]
    if len(given) > 1:
        return ["then names one piece of work: only the plan that follows this one can start on its approval"]
    found, names = [], set()
    for i, item in enumerate(given):
        label = f"then[{i}]"
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
            found.append(f"{label} needs a name")
            continue
        if item["name"].strip() in names:
            found.append(f"{label} repeats the name {item['name'].strip()!r}")
        names.add(item["name"].strip())
        if item.get("maxSize") not in SIZES:
            found.append(f"{label}.maxSize must be one of {', '.join(SIZES)}")
        worst = item.get("worst")
        if not isinstance(worst, dict) or any(not whole(worst.get(k)) for k in ESTIMATE_COUNTS):
            found.append(f"{label}.worst must give a whole number for each of {', '.join(ESTIMATE_COUNTS)}")
        paths = item.get("paths")
        if not isinstance(paths, list) or not paths or any(not isinstance(p, str) or not p.strip() for p in paths):
            found.append(f"{label}.paths must list the files it may touch (globs, as a part lists them)")
            continue
        found += unmatched_paths(f"{label}.paths", paths)
    return found


def place_of(where):
    """A finding's place as a plan names files: without a :line, and written one way."""
    place = re.sub(r":\d+(?::\d+)?$", "", where.strip())
    return os.path.normpath(place).replace(os.sep, "/").removeprefix("./")


def in_plan(plan, where):
    """Whether a finding's place is in the plan: a file (with or without a :line), or a folder whose files the plan
    holds."""
    place = place_of(where)
    folder = place.rstrip("/") + "/"
    listed = [f for p in rows(plan.get("parts")) if isinstance(p, dict) for f in rows(p.get("files"))]
    return bool(owner_for_path(plan, place) or owner_for_path(plan, folder + "_")
                or any(isinstance(f, str) and f.startswith(folder) for f in listed))


def estimate_problems(plan):
    """Each count of the estimate is a whole number or three points, [best, likely, worst] (PERT)."""
    estimate = plan.get("estimate") if isinstance(plan.get("estimate"), dict) else {}
    return [f"estimate.{key} must be a whole number or [best, likely, worst], in that order"
            for key in ESTIMATE_COUNTS
            if estimate.get(key) is not None and estimates.three_points(estimate[key]) is None]


def listed_files(plan):
    """Every file or glob the parts list, each written one way (./a.py is a.py)."""
    return {os.path.normpath(f) for p in rows((plan or {}).get("parts")) if isinstance(p, dict)
            and isinstance(p.get("files"), list) for f in p["files"] if isinstance(f, str) and f}


def named_files(plan):
    """The distinct files the parts name outright (a glob counts as none: it may match one file or many)."""
    return {f for f in listed_files(plan) if not GLOB_MARKS & set(f)}


def whole(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def highest_risk(plan):
    risks = [p.get("risk") for p in rows(plan.get("parts")) if isinstance(p, dict) and p.get("risk") in RISKS]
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


def ladder_roles(size, visible, developers, questions, has_map):
    """[(role, agents)] the ladder calls for at a size, the main session's own roles left out."""
    if size == "XS":
        return []
    if size == "S":
        return [("reviewer", 1)]
    if size == "M":
        return [("developer", developers), ("tester", 1), ("reviewer", 1)]
    return [("explorer", 0 if has_map else 1), ("researcher", questions), ("orchestrator", 1),
            ("developer", developers), ("tester", 1), ("visual-checker", int(visible)), ("reviewer", 1), ("auditor", 1)]


TEAM_ROLES = ("explorer", "researcher", "orchestrator", "developer", "tester", "visual-checker", "reviewer", "auditor")


def others_build(plan):
    """Whether a part to build has another owner than the main session, so that a developer runs."""
    return any(isinstance(p, dict) and p.get("role") == "developer" and p.get("owner") != "main"
               for p in rows(plan.get("parts")))


def team_problems(plan):
    """The roles the ladder calls for at the plan's size that its team lacks, as plain sentences. A developer is called
    for where a part to build has another owner than the main session. The explorer may be left out only where the plan
    says, in "map", how the main session came to hold the map."""
    if not isinstance(plan, dict) or plan.get("size") not in SIZES:
        return []
    scores, given = plan.get("scores"), plan.get("map")
    visible = isinstance(scores, dict) and scores.get("visible") is True
    held = isinstance(given, str) and bool(given.strip())
    named = [base_role(t.get("role")) for t in rows(plan.get("team")) if isinstance(t, dict)]
    idle = [f"the team names {r!r}, which no agent runs as" for r in named if r not in TEAM_ROLES]
    called = [(role, agents) for role, agents in ladder_roles(plan["size"], visible, 0, 0, held) if role != "developer"]
    why = {"explorer": ' (or "map": how the main session came to hold the map)',
           "developer": " for a part the main session doesn't own"}
    return idle + [f"the team lacks the {role} the ladder calls for at size {plan['size']}{why.get(role, '')}"
            for role, agents in [*called, ("developer", int(others_build(plan)))] if agents and role not in named]


PLAN_TEXTS = {"mainModel": "the main session's model ID",
              "map": "how the main session came to hold the map, in place of an explorer"}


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
    for i, item in enumerate(rows(plan.get("reuse"))):
        if not (isinstance(item, dict) and isinstance(item.get("need"), str) and isinstance(item.get("reuses"), str)):
            found.append(f"reuse[{i}] needs text for need and reuses")
    for i, item in enumerate(rows(plan.get("team"))):
        if not isinstance(item, dict) or not isinstance(item.get("role"), str):
            found.append(f"team[{i}] needs a role")
    found += [f"{key} must be {what}, as text" for key, what in PLAN_TEXTS.items()
              if key in plan and not (isinstance(plan[key], str) and plan[key].strip())]
    if "profile" in plan and not isinstance(plan["profile"], dict):
        found.append("profile must be an object")
    if fit(plan) in (None, plan.get("size")):   # the ladder's roles are those of the plan's true size
        found += team_problems(plan)
    return (found + named_problems(plan) + estimate_problems(plan) + housekeeping_problems(plan)
            + assumption_problems(plan) + ahead_problems(plan))


def named_problems(plan):
    """A plan's name and questions, read by approval ahead (decision 0029): text, when present."""
    found = []
    if "questions" in plan and not (isinstance(plan["questions"], list) and
                                    all(isinstance(q, str) and q.strip() for q in plan["questions"])):
        found.append("questions must be a list of the plan's questions as text (empty when it asks nothing)")
    if "name" in plan and not (isinstance(plan["name"], str) and plan["name"].strip()):
        found.append("name must be text: the name an approval ahead gave this work")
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
    return {p["owner"] for p in rows(plan.get("parts")) if isinstance(p, dict) and isinstance(p.get("owner"), str)
            and any(isinstance(g, str) and glob_match(g, rel) for g in rows(p.get("files")))}


def identity(plan):
    """What a yes about a plan is tied to: the ID each write of a plan gives it (None with no plan, "" for one written
    before 0.9.0). A file that joins a part, a snapshot and the plan's state keep the ID; a rewrite has its own."""
    return (plan.get("id") or "") if isinstance(plan, dict) else None


def is_confirmed(plan):
    """Confirmed and not yet delivered: a delivered plan has ended, so it confirms no new work."""
    if not plan or plan.get("state") not in STATES:
        return False
    return STATES.index("confirmed") <= STATES.index(plan["state"]) < STATES.index("delivered")


def was_confirmed(plan):
    """Confirmed at some point, delivered included: the hand-over checks still apply to a delivered plan's work."""
    return bool(plan) and plan.get("state") in STATES and STATES.index(plan["state"]) >= STATES.index("confirmed")


def in_work(plan):
    """Confirmed at some point, or confirmed work whose plan was written or snapshot again since: what a hand-over must
    meet still applies."""
    return was_confirmed(plan) or bool(plan and plan.get("inHand"))


def end_at_handover(plan):
    """After a hand-over that the guards let through, a plan being delivered has ended (True when it moved)."""
    if plan and plan.get("state") == "delivering":
        plan["state"] = "delivered"
        return True
    return False


def widened(plan, owner, rel):
    """The plan with rel added to the first part the owner holds, its files score one higher, and the size the
    ladder then gives it; (None, None) when the owner holds no part."""
    part = next((i for i, p in enumerate(rows(plan.get("parts"))) if isinstance(p, dict) and p.get("owner") == owner),
                None)
    if part is None:
        return None, None
    grown = json.loads(json.dumps(plan))
    grown["parts"][part]["files"] = [*grown["parts"][part].get("files", []), rel]
    if isinstance(grown.get("scores"), dict) and whole(grown["scores"].get("files")):
        grown["scores"]["files"] += 1
    return grown, fit(grown)


def record_confirmation(plan, prompt_id):
    """Mark a planned plan confirmed by the work owner's own message (only the hooks call this, through
    approval.confirm); from now
    on it is work in hand, through rewrites and snapshots, until it is delivered."""
    plan["state"] = "confirmed"
    plan["inHand"] = True
    plan["confirmedBy"] = {"promptId": prompt_id, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}


def score(plan):
    """"within" or "over: <what>" for the plan's estimate against the top of its range (P90 of the project's past
    sprints of its size, else the built-in row), with the range and each three-point estimate's PERT mean."""
    given = plan.get("allowance")
    shaped = isinstance(given, dict) and given.get("size") == plan.get("size") and \
        isinstance(given.get("p90"), dict) and given.get("source") in ("history", "built-in")
    found = given if shaped else estimates.built_in(plan.get("size"), defaults())
    if found is None:
        return "over: no allowance row for this size"
    top, estimate = found["p90"], plan.get("estimate") or {}
    middle = found.get("p50") if isinstance(found.get("p50"), dict) else {}
    over, notes = [], []
    for key, limit, label in (("agentRuns", "agents", "agent runs"), ("checkRuns", "checkRuns", "check runs"),
                              ("rounds", "rounds", "rounds"), ("minutes", "minutes", "minutes")):
        points = estimates.three_points(estimate.get(key))
        if points is None:
            continue
        if points[0] != points[2]:
            mean, spread = estimates.pert(*points)
            notes.append(f"{label} {points[0]}-{points[2]}, expected {mean:.1f} (PERT, spread {spread:.1f})")
        if top.get(limit) is not None and points[2] > top[limit]:
            over.append(f"{label} ({points[2]} against {top[limit]})")
    if any(p.get("risk") == "high" for p in rows(plan.get("parts")) if isinstance(p, dict)):
        rounds = estimates.three_points(estimate.get("rounds"))
        if rounds is None or rounds[2] < 1:
            over.append("rounds (a high-risk part's find, fix and re-check loop needs at least 1)")
    if found["source"] == "history":
        notes.append(f"range from {found['sprints']} past size-{plan.get('size')} sprints: P50 "
                     + ", ".join(f"{k} {v}" for k, v in middle.items() if v is not None) + "; P90 "
                     + ", ".join(f"{k} {v}" for k, v in top.items() if v is not None))
    else:
        notes.append(f"built-in row ({found['sprints']} past size-{plan.get('size')} sprints, fewer than the "
                     f"{(defaults().get('referenceClass') or {}).get('minimum', 5)} a range needs)")
    verdict = "over: " + ", ".join(over) if over else "within"
    return verdict + "; " + "; ".join(notes)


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
    found = read_json(state_beside(path))
    timings = found.get("timings") if isinstance(found, dict) else None
    prompt = timings.get("prompt") if isinstance(timings, dict) else None
    runs = prompt.get("runs") if isinstance(prompt, dict) else None
    woken = isinstance(found, dict) and found.get("guards")   # by a hook, in the middle of a chat (awake.py)
    if not woken and not (isinstance(runs, int) and runs > 0):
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
    plan = {**plan, "version": 1, "id": os.urandom(8).hex(), "state": "planned", "confirmedBy": None}
    plan.pop("allowance", None)   # the range is the snapshot's to read from the project's history, never the plan's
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
    for kept in ("profile", "allowance"):   # what the last snapshot read stays until the next one
        if kept not in plan and old and kept in old:
            plan[kept] = old[kept]
    save(path, plan)


def snapshot_command(path, plan, args):
    """The settings the guards will read for this plan, in layers (decision 0023): from --project, the project's
    folder (its detected facts and its overrides file, when it has one); or from --from, an overrides file's text,
    with the detected facts of --project when it is given too."""
    profile_snapshot = importlib.import_module("profile_snapshot")   # late: the browser server has no settings
    project = option(args, "--project")
    if option(args, "--from"):
        plan["profile"] = profile_snapshot.layered(read_source(args), project, "snapshot")
    elif project:
        plan["profile"] = profile_snapshot.load_disk(project, explicit=True)
        plan["profile"]["source"] = "snapshot"
    else:
        fail("--project (the project's folder) or --from (its overrides file) is needed")
    plan["allowance"] = estimates.allowance_range(project, plan.get("size")) if project else \
        estimates.built_in(plan.get("size"), defaults())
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


def state_beside(path):
    """The chat's state file: beside the plans folder, with the plan file's name."""
    return os.path.join(os.path.dirname(os.path.dirname(path)), "state", os.path.basename(path))


def reading_command(path, plan):
    reading = importlib.import_module("reading")   # late: it reads this module
    state = read_json(state_beside(path), {})
    why = reading.why_not(plan, state, defaults().get("readyChecks", []))
    if why:
        fail(f"{why}: ask him in one short question")
    print(reading.brief(plan, state), end="")


def main(argv):
    if len(argv) < MIN_ARGS or argv[1] not in ("write", "snapshot", "state", "show", "score", "fit", "reading"):
        fail("usage: plan_file.py write|snapshot|state|show|score|fit|reading --file F [--from X] [--to STATE]")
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
            elif command == "reading":
                reading_command(path, plan)
            elif command == "snapshot":
                snapshot_command(path, plan, args)
            else:
                state_command(path, plan, option(args, "--to"))
    except (OSError, ValueError) as error:
        fail(why_unwritten(error))


if __name__ == "__main__":
    main(sys.argv)
