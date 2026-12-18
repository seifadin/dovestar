"""Dovestar per-chat state: what the hooks learn while a chat runs (counts, fingerprints, the pending
question, timings, the sprint's Misses). One file per chat in <data>/state/, next to the plan file's
<data>/plans/. The hooks write it; the only writes by hand are the Misses and the round count, through
this script:

  python3 guard_state.py show    --file F
  python3 guard_state.py miss    --file F --text "what was missed" | --none
  python3 guard_state.py round   --file F
  python3 guard_state.py summary --file F      (the counts the sprint log's fields need)

Exit 0, or 2 with the reason on stderr.
"""
import json
import os
import sys
import time

from hook_support import base_role, chat_file, data_folder, locked, read_json, write_json

DEFAULT = {
    "version": 1,
    "confirmedAt": None,
    "agentStarts": {},
    "agentRuns": 0,
    "checkRuns": {},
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
        state["reviewedAt"] = time.time()
    if role in defaults.get("comparisonRoles", []):
        state["comparedAt"] = time.time()


def summary(state):
    return {
        "agentRuns": state["agentRuns"],
        "checkRuns": sum(state["checkRuns"].values()),
        "checkRunsByCommand": state["checkRuns"],
        "rounds": state["rounds"],
        "misses": state["misses"],
        "hookMs": {stage: t["totalMs"] for stage, t in state["timings"].items()},
        # the delivered plan's counts, kept when the next plan was confirmed (its own counts start at zero)
        **({"previousPlan": state["previousPlan"]} if state.get("previousPlan") else {}),
    }


def fail(reason):
    sys.stderr.write(f"guard_state.py: {reason}\n")
    sys.exit(2)


def option(args, name):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else None


def main(argv):
    if len(argv) < MIN_ARGS or argv[1] not in ("show", "miss", "round", "summary"):
        fail("usage: guard_state.py show|miss|round|summary --file F [--text T | --none]")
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
            if command == "round":
                state["rounds"] += 1
            else:
                text = option(args, "--text")
                if "--none" in args and text is None:
                    state["misses"].append({"none": True, "at": time.time()})
                elif text and "--none" not in args:
                    state["misses"].append({"text": text, "at": time.time()})
                else:
                    fail("miss needs --text TEXT, or --none (not both)")
            save(path, state)
    except (OSError, ValueError) as error:
        fail(f"{error.__class__.__name__}: {error}")


if __name__ == "__main__":
    main(sys.argv)
