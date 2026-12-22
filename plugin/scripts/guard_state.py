"""Dovestar per-chat state: what the hooks learn while a chat runs (counts, fingerprints, the pending
question, timings, the sprint's Misses). One file per chat in <data>/state/, next to the plan file's
<data>/plans/. The hooks write it; the only writes by hand are the Misses and the round count, through
this script:

  python3 guard_state.py show    --file F
  python3 guard_state.py miss    --file F --text "what was missed" | --none
  python3 guard_state.py round   --file F
  python3 guard_state.py summary --file F      (the counts the sprint log's fields need)
  python3 guard_state.py trailer --file F [--plan P]
                                              (the sprint's row as a commit trailer, counts only:
                                               "Dovestar-Sprint: size=L runs=4 checks=12 rounds=2 minutes=96")

Exit 0, or 2 with the reason on stderr.
"""
import json
import os
import sys

from hook_support import base_role, chat_file, data_folder, locked, now, read_json, write_json

DEFAULT = {
    "version": 1,
    "confirmedAt": None,
    "startedAt": None,
    "agentStarts": {},
    "agentRuns": 0,
    "checkRuns": {},
    "roleRuns": {},
    "rehearsalRuns": 0,
    "passedFiles": {},
    "pastTop": {},
    "rounds": 0,
    "passed": {},
    "pending": None,
    "passes": [],
    "timings": {},
    "misses": [],
    "agents": {},
    "pendingAgents": {},
    "fieldsSeen": {},
    "lastEditAt": None,
    "reviewedAt": None,
    "comparedAt": None,
}


# What one plan counts (agent runs, check runs, rounds, passes, misses, the review's times, the hooks' timings): a
# plan that follows a delivered one starts them again.
PLAN_COUNTS = ("agentStarts", "agentRuns", "checkRuns", "roleRuns", "rehearsalRuns", "pastTop", "rounds", "passed",
               "passedFiles", "misses", "lastEditAt", "reviewedAt", "comparedAt", "timings")


def start_plan_counts(state):
    """Start a new plan's counts, keeping the last plan's in previousPlan (a plan that follows a delivered one)."""
    start = fresh()
    state["previousPlan"] = {key: state.get(key, start[key]) for key in PLAN_COUNTS}
    for key in PLAN_COUNTS:
        state[key] = start[key]
    state["startedAt"] = None


class NotAState(ValueError):
    def __init__(self, path):
        super().__init__(f"{path} does not hold a JSON object")


MIN_ARGS = 2   # the script's name and the command


def folder():
    return os.path.join(data_folder(), "state")


def path_for(session_id):
    return chat_file(folder(), session_id, ".json")


def fresh():
    return {k: (type(v)(v) if isinstance(v, (dict, list)) else v) for k, v in DEFAULT.items()}


def load(path):
    """The state in a file, with every key present; a new state when the file doesn't exist. Raises
    ValueError when it holds something else than a JSON object."""
    found = read_json(path)
    if found is None:
        return fresh()
    if not isinstance(found, dict):
        raise NotAState(path)
    return {**fresh(), **found}


def save(path, state):
    write_json(path, state)


def record_time(state, stage, milliseconds):
    t = state.setdefault("timings", {}).setdefault(stage, {"runs": 0, "totalMs": 0, "maxMs": 0})
    t["runs"] += 1
    t["totalMs"] += milliseconds
    t["maxMs"] = max(t["maxMs"], milliseconds)


def note_finished(state, role, defaults):
    """Record when an agent of a review role, or of a comparison role, finished."""
    role = base_role(role)
    if role in defaults.get("reviewRoles", []):
        state["reviewedAt"] = now()
    if role in defaults.get("comparisonRoles", []):
        state["comparedAt"] = now()


def summary(state):
    return {
        "agentRuns": state["agentRuns"],
        "checkRuns": sum(state["checkRuns"].values()),
        "checkRunsByCommand": state["checkRuns"],
        "roleRuns": state.get("roleRuns") or {},   # the read-only roles' own check runs, counted apart
        "rehearsalRuns": state.get("rehearsalRuns") or 0,   # the delivery rehearsal's lines, in its fresh clone
        "rounds": state["rounds"],
        "misses": state["misses"],
        "hookMs": {stage: t["totalMs"] for stage, t in state["timings"].items()},
        # the delivered plan's counts, kept when the next plan was confirmed (its own counts start at zero)
        **({"previousPlan": state["previousPlan"]} if state.get("previousPlan") else {}),
    }


TRAILER = "Dovestar-Sprint"   # a git trailer (git interpret-trailers), read back with git log (decision 0025)
# Its counts, as estimates.py reads them back: the range's name for each, and the trailer's (decision 0026).
TRAILER_COUNTS = {"agents": "runs", "checkRuns": "checks", "rounds": "rounds", "minutes": "minutes"}


def count(value):
    """A count as stored, or 0 for anything else (a hand-edited or damaged state file)."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def trailer(state, plan=None):
    """The sprint's row for the release commit: counts only, nothing a public history shouldn't hold."""
    started = state.get("startedAt") or state.get("confirmedAt")   # from the sprint's first yes, not a re-confirmation
    minutes = round((now() - started) / 60) if isinstance(started, (int, float)) else None
    size = (plan or {}).get("size") if isinstance(plan, dict) else None
    runs = state.get("checkRuns")
    fields = {"size": size if size in ("XS", "S", "M", "L") else "unknown", "runs": count(state.get("agentRuns")),
              "checks": sum(count(v) for v in runs.values()) if isinstance(runs, dict) else 0,
              "rounds": count(state.get("rounds")), "minutes": "unknown" if minutes is None else minutes}
    return f"{TRAILER}: " + " ".join(f"{k}={v}" for k, v in fields.items())


def fail(reason):
    sys.stderr.write(f"guard_state.py: {reason}\n")
    sys.exit(2)


def option(args, name):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else None


def main(argv):
    if len(argv) < MIN_ARGS or argv[1] not in ("show", "miss", "round", "summary", "trailer"):
        fail("usage: guard_state.py show|miss|round|summary|trailer --file F [--text T | --none] [--plan P]")
    command, args = argv[1], argv[2:]
    path = option(args, "--file")
    if not path:
        fail("--file is needed")
    try:
        with locked(path):
            state = load(path)
            if command == "show":
                print(json.dumps(state, ensure_ascii=False, indent=1))
                return
            if command == "summary":
                print(json.dumps(summary(state), ensure_ascii=False, indent=1))
                return
            if command == "trailer":   # a row in public history can't be edited: a missing file is an error, not zeros
                missing = [p for p in (path, option(args, "--plan")) if p and not os.path.isfile(p)]
                if missing:
                    fail(f"no such file: {missing[0]}")
                plan = read_json(option(args, "--plan"), {}) if option(args, "--plan") else {}
                print(trailer(state, plan))
                return
            if command == "round":
                state["rounds"] += 1
            else:
                text = option(args, "--text")
                if "--none" in args and text is None:
                    state["misses"].append({"none": True, "at": now()})
                elif text and "--none" not in args:
                    state["misses"].append({"text": text, "at": now()})
                else:
                    fail("miss needs --text TEXT, or --none (not both)")
            save(path, state)
    except (OSError, ValueError) as error:
        fail(f"{error.__class__.__name__}: {error}")


if __name__ == "__main__":
    main(sys.argv)
