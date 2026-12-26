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
  python3 guard_state.py limits  --file F [--project DIR]     (what was learned from use: limits.py; it only reads)
  python3 guard_state.py team need|best --file F --plan PLAN.json [--project DIR]
                                              (the team a plan needs, or the best one in the budget: team_sizing.py;
                                               it only reads)
  python3 guard_state.py vulnerabilities --file F [--project DIR] [--base COMMIT]
                                              (asks which packages have known vulnerabilities, prints them, and keeps
                                               the result for the hand-over: vulnerabilities/)

Exit 0, or 2 with the reason on stderr.
"""
import importlib
import json
import os
import subprocess
import sys

from hook_support import base_role, chat_file, data_folder, locked, now, read_json, why_unwritten, write_json

DEFAULT = {
    "version": 1,
    "confirmedAt": None,
    "startedAt": None,
    "agentStarts": {},
    "finishedRoles": {},   # how many agents of each role ended, until the plan is handed over (conditions.py, team-ran)
    "lastWords": {},      # the work owner's last message while a plan waits for his yes (reading.py)
    "reading": {},        # the reader at work on it: what a verdict will be taken for
    "readers": {},        # {open: whether one was started and has not ended, ended: the ids of those that did}
    "agentRuns": 0,
    "checkRuns": {},
    "roleRuns": {},
    "rehearsalRuns": 0,
    "passedFiles": {},
    "pastTop": {},        # the plan whose budget the work owner's yes opened (plan_file.identity)
    "before": {},         # the counts when a plan that follows a delivered one was first seen (guard_context.counts)
    "rounds": 0,
    "passed": {},
    "pending": None,
    "passes": [],
    "spent": [],          # yeses used since the work owner's last message, each with the call that used it
    "timings": {},
    "trees": {},          # per caller, the project's tree at its first command since the work owner's last message
    "answers": {},        # how many yeses were taken under each message's id (checks/prompt.py, answer_number)
    "hostProcess": None,  # the run of the host whose commands have git's pushes-off setting, or that was told of it
    "guards": None,       # why the guards run in this chat, once they do; None: quiet so far (awake.py)
    "quiet": {},          # {started, variablesFile, process, asked, held, over, unread}: what a quiet chat keeps
    "notices": [],        # what a stage without a reader found: said at the next message or batch
    "settings": {},       # what each settings file already loosened when the session started (config_change)
    "misses": [],
    "vulnerabilities": {},   # the last check: {key: its lock files, serious: what the change adds, at, accepted}
    "agents": {},
    "pendingAgents": {},
    "endedUnknown": {},   # {agent: its role or None}: those that ended while several starts waited (settle_ended)
    "fieldsSeen": {},
    "lastEditAt": None,
    "reviewedAt": None,
    "comparedAt": None,
    "transcript": None,   # where the host keeps this chat's record, for limits.py and team_sizing.py
}


# What one plan counts (agent runs, check runs, rounds, passes, misses, the review's times, the hooks' timings): a
# plan that follows a delivered one starts them again.
PLAN_COUNTS = ("agentStarts", "agentRuns", "checkRuns", "roleRuns", "rehearsalRuns", "rounds", "passed",
               "passedFiles", "misses", "lastEditAt", "reviewedAt", "comparedAt", "timings")


FROM_STARTS = "finished roles from starts"   # a mark that an older file gave finishedRoles
PLANNING_ROLES = ("explorer", "researcher", "orchestrator")   # these end before a plan is confirmed, and count for it


def start_plan_counts(state):
    """Start a new plan's counts, keeping the last plan's in previousPlan (a plan that follows a delivered one)."""
    start = fresh()
    state["previousPlan"] = {key: state.get(key, start[key]) for key in PLAN_COUNTS}
    for key in PLAN_COUNTS:
        state[key] = start[key]
    kept = () if state["fieldsSeen"].pop(FROM_STARTS, None) else PLANNING_ROLES   # those starts were the last plan's
    state["finishedRoles"] = {r: n for r, n in state["finishedRoles"].items() if r in kept}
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
    if "finishedRoles" not in found and isinstance(found.get("agentStarts"), dict):
        seen = found["fieldsSeen"] if isinstance(found.get("fieldsSeen"), dict) else {}
        found = {**found, "finishedRoles": dict(found["agentStarts"]),   # before 0.9.5: starts are all it has
                 "fieldsSeen": {**seen, FROM_STARTS: True}}
    return cleaned({**fresh(), **found})


def cleaned(state):
    """The state with each damaged entry put back to its empty form (a hand-edited or half-written file), so that no
    guard fails on it: a list, an object or a count that is none, and an entry of `passes` that is no pass."""
    for key, empty in DEFAULT.items():
        if isinstance(empty, int):
            state[key] = count(state[key])
        elif isinstance(empty, (dict, list)) and not isinstance(state[key], type(empty)):
            state[key] = type(empty)()
    for key in ("agentStarts", "finishedRoles", "checkRuns", "roleRuns", "answers"):
        state[key] = {name: count(runs) for name, runs in state[key].items()}
    state["timings"] = {stage: t for stage, t in state["timings"].items() if isinstance(t, dict)
                        and all(isinstance(t.get(k), (int, float)) for k in ("runs", "totalMs", "maxMs"))}
    state["trees"] = {who: {**t, "named": t["named"] if isinstance(t.get("named"), dict) else {}}
                      for who, t in state["trees"].items() if isinstance(t, dict)}
    state["notices"] = [n for n in state["notices"] if isinstance(n, str)]
    for key in ("agents", "pendingAgents", "passedFiles", "settings"):
        state[key] = {name: held for name, held in state[key].items() if isinstance(held, dict)}
    for key in ("passes", "spent"):
        state[key] = [p for p in state[key] if isinstance(p, dict)]
    asked = state["pending"]
    if not (isinstance(asked, dict) and "check" in asked and isinstance(asked.get("holds") or {}, dict)):
        state["pending"] = None
    return state


def save(path, state):
    write_json(path, state)


def record_time(state, stage, milliseconds):
    t = state.setdefault("timings", {}).setdefault(stage, {"runs": 0, "totalMs": 0, "maxMs": 0})
    t["runs"] += 1
    t["totalMs"] += milliseconds
    t["maxMs"] = max(t["maxMs"], milliseconds)


def settle_ended(state):
    """Drop the starts that wait for their agent once as many agents as wait have ended with no link: all of them are
    over, so the next one started is the only one again. Where the host tells an agent's role, each role by itself."""
    ended = state["endedUnknown"]
    for role in set(ended.values()):
        waiting = [k for k, a in state["pendingAgents"].items() if role in (None, a.get("role"))]
        over = [k for k, r in ended.items() if r == role]
        if len(over) >= len(waiting):
            state["pendingAgents"] = {k: a for k, a in state["pendingAgents"].items() if k not in waiting}
            state["endedUnknown"] = {k: r for k, r in state["endedUnknown"].items() if k not in over}


def note_finished(state, role, defaults):
    """Record that an agent of a role finished, and when one of a review role, or of a comparison role, did."""
    role = base_role(role)
    if isinstance(role, str) and role:
        state["finishedRoles"][role] = state["finishedRoles"].get(role, 0) + 1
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


def total(runs):
    """The sum of the counts by command, 0 for a damaged one."""
    return sum(count(v) for v in runs.values()) if isinstance(runs, dict) else 0


def trailer(state, plan=None):
    """The sprint's row for the release commit: counts only, nothing a public history shouldn't hold."""
    started = state.get("startedAt") or state.get("confirmedAt")   # from the sprint's first yes, not a re-confirmation
    minutes = round((now() - started) / 60) if isinstance(started, (int, float)) else None
    size = (plan or {}).get("size") if isinstance(plan, dict) else None
    runs = state.get("checkRuns")
    fields = {"size": size if size in ("XS", "S", "M", "L") else "unknown", "runs": count(state.get("agentRuns")),
              "checks": total(runs),
              "rounds": count(state.get("rounds")), "minutes": "unknown" if minutes is None else minutes}
    return f"{TRAILER}: " + " ".join(f"{k}={v}" for k, v in fields.items())


def fail(reason):
    sys.stderr.write(f"guard_state.py: {reason}\n")
    sys.exit(2)


def option(args, name):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else None


READERS = {"limits": "limits", "team": "team_sizing"}   # commands that only read, each in its own module


def read_command(command, args):
    """Run a command that reads what was learned: beside the state file, in the data folder the hooks use (a shell has
    no CLAUDE_PLUGIN_DATA)."""
    path = option(args, "--file")
    if not path:
        fail("--file F is needed")
    os.environ["CLAUDE_PLUGIN_DATA"] = os.path.dirname(os.path.dirname(os.path.abspath(path)))
    return importlib.import_module(READERS[command]).main(args)


def vulnerabilities_command(args):
    """Ask the services with no lock held (it can take a minute), then keep the result."""
    path = option(args, "--file")
    if not path:
        fail("--file F is needed")
    try:
        since = load(path)["startedAt"]
        found = importlib.import_module("vulnerabilities").check(option(args, "--project") or os.getcwd(),
                                                                 option(args, "--base"), since)
    except subprocess.SubprocessError as error:
        fail(f"git could not say what changed, so nothing was looked up ({error.__class__.__name__}: {error})")
    except (OSError, ValueError) as error:
        fail(why_unwritten(error))
    if found is None:
        print("The vulnerability check is turned off for this project, so nothing was sent. Where a plan confirmed "
              "with it on changed the packages, the hand-over asks the work owner once.")
        return
    print("\n".join(found["lines"]))
    try:
        with locked(path):
            state = load(path)
            accepted = state["vulnerabilities"].get("accepted")   # what the work owner let through stays let through
            state["vulnerabilities"] = {"key": found["key"], "serious": found["serious"], "at": now(),
                                        **({"accepted": accepted} if accepted else {})}
            save(path, state)
    except (OSError, ValueError) as error:
        fail(why_unwritten(error))


def main(argv):
    if len(argv) < MIN_ARGS or argv[1] not in ("show", "miss", "round", "summary", "trailer"):
        fail("usage: guard_state.py show|miss|round|summary|trailer|limits|team|vulnerabilities --file F "
             "[--text T|--none] [--plan P]")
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
        fail(why_unwritten(error))


if __name__ == "__main__":
    if sys.argv[1:2] and sys.argv[1] in READERS:
        sys.exit(read_command(sys.argv[1], sys.argv[2:]))
    if sys.argv[1:2] == ["vulnerabilities"]:
        sys.exit(vulnerabilities_command(sys.argv[2:]))
    main(sys.argv)
