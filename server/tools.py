"""The Dovestar server's tools: what a chat with no hooks can still be told (decision 0031).

Guidance only: each answer opens with MODE, nothing is stored, and no tool confirms a plan or changes anything.
Everything is computed by the plugin's own scripts and read from its own files (copied beside this one by
build.sh), so the server and the plugin can't say two different things.
"""
import json
import math
import re
from pathlib import Path

import estimates
import plan_file

HERE = Path(__file__).parent
MODE = ("Guidance only: this server enforces nothing and keeps nothing. The user, never the assistant, confirms the "
        "plan and releases.")
# What one call may hold, so no call spends the server's processing time (README.md, What it may use).
MOST_FILES, MOST_FINDINGS, LONGEST_PATH, LONGEST_TEXT = 120, 12, 200, 20_000
MOST_GLOBS, MOST_PATTERN = 30, 600   # the plan's different names with a wildcard, and their characters together
MOST_STEPS = 1_000_000   # characters matching the plan's wildcards against its findings may compare at worst


class BadInput(ValueError):
    """What is wrong with a call's arguments, in words the model can act on."""


def bad(reason):
    raise BadInput(reason)


def sections(text):
    """{heading: its text} for each level-2 heading of a Markdown file; generated-table markers left out."""
    parts = re.split(r"(?m)^## (.+)$", re.sub(r"<!--.*?-->\n*", "", text, flags=re.DOTALL))
    return {name.strip(): body.strip() for name, body in zip(parts[1::2], parts[2::2])}


LADDER = sections((HERE / "ladder.md").read_text(encoding="utf-8"))
CARDS = {path.name[:4]: path.read_text(encoding="utf-8") for path in sorted((HERE / "practices").glob("[0-9]*.md"))}
TITLES = {number: text.splitlines()[0].lstrip("# ") for number, text in CARDS.items()}
STAFFING = {m[1]: [c.strip() for c in m[0].strip("|").split("|")]
            for m in re.finditer(r"(?m)^\| \*\*(XS|S|M|L)\*\* \|.*$", LADDER["The ladder"])}
DEFAULTS = plan_file.defaults()
plan_file.defaults = lambda: DEFAULTS   # read once, when the server starts


def past_sprints(args):
    text = args.get("past_sprints", "")
    if not isinstance(text, str) or len(text) > LONGEST_TEXT:
        bad(f"past_sprints must be text of at most {LONGEST_TEXT} characters: past commits' Dovestar-Sprint lines")
    return estimates.parse(text)


def range_text(found):
    top = ", ".join(f"{k} {v}" for k, v in found["p90"].items() if v is not None)
    if found["source"] == "history":
        usual = ", ".join(f"{k} {v}" for k, v in found["p50"].items() if v is not None)
        return f"from {found['sprints']} past sprints of this size: usually {usual}; nine in ten stayed within {top}"
    return f"built in ({found['sprints']} past sprints given, too few for a range of its own): at most {top}"


def size_work(args):
    scores = {key: args.get(key) for key in (*plan_file.SCORE_NUMBERS, "visible")}
    risk = args.get("highest_risk")
    if risk not in plan_file.RISKS:
        bad(f"highest_risk must be one of {', '.join(plan_file.RISKS)}")
    plan = {"scores": scores, "parts": [{"risk": risk}], "estimate": {"turns": 1}}
    found = plan_file.score_problems(plan)
    if found:
        bad("; ".join(found))
    size = plan_file.fit(plan)
    _, when, sessions, staffing = STAFFING[size]
    given = estimates.allowance_range(None, size, DEFAULTS, past_sprints(args))
    return (f"Size {size}, the smallest that holds these scores ({when}).\nSessions: {sessions}\nStaffing: {staffing}\n"
            f"Range: {range_text(given)}")


def steps(glob, place):
    """The most characters matching a glob against a place can compare. Each * (each ** too, and the "any folder" a
    glob without a slash starts with) may end at any character, and the matcher tries them together: with k of them
    on n characters, at most C(n + k, k) ways, partial ones included, each comparing up to the glob's length. A place
    that doesn't start as the glob does is told at once."""
    glob = glob.strip()
    if "/" in glob and not place.startswith(glob.lstrip("/").split("*")[0].split("?")[0]):
        return 0
    stars = len(re.findall(r"\*\*|\*", glob)) + ("/" not in glob)
    return math.comb(len(place) + stars, stars) * len(glob)


def countable(plan):
    """Refuses a plan too large to judge within the server's processing time."""
    parts = [p for p in plan.get("parts") or [] if isinstance(p, dict)] if isinstance(plan.get("parts"), list) else []
    files = [f for p in parts if isinstance(p.get("files"), list) for f in p["files"]]
    findings = plan.get("housekeeping") if isinstance(plan.get("housekeeping"), list) else []
    assumed = plan.get("assumptions") if isinstance(plan.get("assumptions"), list) else []
    if len(files) > MOST_FILES or max(len(findings), len(assumed)) > MOST_FINDINGS:
        bad(f"the plan is too large to check here: at most {MOST_FILES} files and {MOST_FINDINGS} findings "
            "or assumptions")
    if any(isinstance(f, str) and len(f) > LONGEST_PATH for f in files):
        bad(f"a file or glob in the plan is longer than {LONGEST_PATH} characters")
    places = [i["where"] for i in findings if isinstance(i, dict) and isinstance(i.get("where"), str)]
    if any(len(place) > LONGEST_PATH for place in places):
        bad(f"a finding's place is longer than {LONGEST_PATH} characters")
    if any(re.search(r"[\x00-\x1f]", place) for place in places):
        bad("a finding's place holds a line break or another control character")
    globs = [f for f in files if isinstance(f, str) and ("*" in f or "?" in f)]
    if len(set(globs)) > MOST_GLOBS or sum(map(len, set(globs))) > MOST_PATTERN:   # Python prepares each one
        bad(f"the plan's globs are too many or too long to check here: at most {MOST_GLOBS} names that hold a * or ?, "
            f"of {MOST_PATTERN} characters together; name the files instead")
    # in_plan matches each place, and the place as a folder (with "/_" after it)
    named = [n for place in map(plan_file.place_of, places) for n in (place, place.rstrip("/") + "/_")]
    if sum(steps(f, place) for f in globs for place in named) > MOST_STEPS:
        bad("the plan's globs hold too many wildcards to check here: name the files, or use fewer * in each")


def check_plan(args):
    plan = args.get("plan")
    if not isinstance(plan, dict):
        bad("plan must be an object: the plan skill's Record the plan says what it holds")
    countable(plan)
    found = plan_file.problems(plan) + plan_file.score_problems(plan)
    if found:
        return "The plan needs these fixed:\n" + "\n".join(f"- {f}" for f in found)
    size = plan_file.fit(plan)
    if size != plan["size"]:
        return f"The plan says size {plan['size']}, but its scores fit {size or 'no row'}: correct one of them."
    given = estimates.allowance_range(None, size, DEFAULTS, past_sprints(args))
    verdict = plan_file.score({**plan, "allowance": given})
    return f"The plan is complete, and size {size} fits its scores.\nIts estimate: {verdict}"


def read_rules(args):
    name = args.get("name")
    if name is None:
        return ("The ladder's sections: " + "; ".join(LADDER) + ".\nThe Core practice cards: "
                + "; ".join(TITLES.values()) + ".\nAsk for one by its section name or card number.")
    if not isinstance(name, str):
        bad("name must be text: a section of the ladder, or a card's number")
    wanted = name.strip().lower()
    section = next((s for s in LADDER if s.lower() == wanted), None)
    if section:
        return f"## {section}\n\n{LADDER[section]}"
    number = re.search(r"\d{4}", wanted)
    if number and number[0] in CARDS:
        return re.sub(r"<!--.*?-->\n*", "", CARDS[number[0]], flags=re.DOTALL)
    return bad(f"there is no section or card {name[:80]!r}; call read_rules with no name for the list")


READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
PAST = {"type": "string", "description": "Optional: the project's Dovestar-Sprint lines (git log), one per line"}
WHOLE = {"type": "integer", "minimum": 0}
TOOLS = [
    {"name": "size_work", "title": "Size a piece of work", "annotations": READ_ONLY,
     "description": "The Dovestar size (XS, S, M or L) a piece of work gets from its scores, with the team that size "
                    "calls for and what it may use. Use before planning, in a chat where Dovestar's hooks don't run.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "required": ["files", "lines", "surfaces", "highest_risk", "visible", "unknowns"],
                     "properties": {"files": {**WHOLE, "description": "Files the work touches"},
                                    "lines": {**WHOLE, "description": "Lines it changes"},
                                    "surfaces": {**WHOLE, "minimum": 1, "description": "Front end, back end, docs…"},
                                    "highest_risk": {"type": "string", "enum": plan_file.RISKS},
                                    "visible": {"type": "boolean", "description": "Whether users can see the change"},
                                    "unknowns": {**WHOLE, "description": "Facts to look up and decisions still open"},
                                    "past_sprints": PAST}}},
    {"name": "check_plan", "title": "Check a Dovestar plan", "annotations": READ_ONLY,
     "description": "What a Dovestar plan (the JSON the plan skill writes) still lacks, whether its size fits its "
                    "scores, and how its estimate compares with the size's range. It never confirms a plan.",
     "inputSchema": {"type": "object", "additionalProperties": False, "required": ["plan"],
                     "properties": {"plan": {"type": "object", "description": "The plan"}, "past_sprints": PAST}}},
    {"name": "read_rules", "title": "Read Dovestar's rules", "annotations": READ_ONLY,
     "description": "One section of the Dovestar ladder (roles, sizes, limits, checks by risk) or one Core practice "
                    "card, as the plugin has it. With no name, the list of both.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "properties": {"name": {"type": "string", "description": "A section's name or a card's number"}}}},
]
RUNS = {"size_work": size_work, "check_plan": check_plan, "read_rules": read_rules}


def call(name, args):
    """(text, whether it is an error) for a tool call; KeyError for a tool that doesn't exist."""
    run = RUNS[name]
    allowed = next(t for t in TOOLS if t["name"] == name)["inputSchema"]["properties"]
    try:
        extra = [k for k in args if k not in allowed]
        if extra:
            bad(f"unknown argument {str(extra[0])[:80]!r}; {name} takes {', '.join(allowed)}")
        return f"{MODE}\n\n{run(args)}", False
    except BadInput as reason:
        return f"{MODE}\n\n{reason}.", True


VERSION = json.loads((HERE / "version.json").read_text(encoding="utf-8"))["version"]

# One plan judged while the server starts: Cloudflare keeps the started state for every later request, so what Python
# prepares on a first call (compiled patterns above all) is paid once, not by the first person to ask.
WARM = {"size": "XS",
        "parts": [{"name": "a", "owner": "a", "role": "developer", "risk": "low", "files": ["a/**", "b.md"]}],
        "scores": {"files": 1, "lines": 1, "surfaces": 1, "unknowns": 0, "visible": False}, "estimate": {"turns": 1},
        "housekeeping": [{"where": "a/b:1", "finding": "x", "source": "x", "reason": "x", "kind": "unused",
                          "route": "in-plan"}],
        "assumptions": [{"assumed": "x", "where": "x", "checked": "x"}]}
call("check_plan", {"plan": WARM})
