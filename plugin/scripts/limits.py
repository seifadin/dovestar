"""Dovestar limits: what an agent run takes and what the plan allows, learned from use (decision 0033).

No host gives a plugin the plan's limits, so they are read from what happened, and nothing is said until enough was
seen (defaults' referenceClass.minimum, the number a sprint range needs too):

  runs    each finished agent's tokens and list price, from its own transcript: what a run of a level takes (median)
  starts  each agent started on a level's model: whether the host gave that model. A level asked for and never given is
          taken as not offered
  hits    each time a usage limit ended a turn: the list price of what was used in the window before it, by this chat's
          main session and every recorded agent. Their median is the learned budget of a window. It is rough: other
          chats' main sessions are not seen, and the host doesn't say which limit was reached or when it resets. The
          price is only a weight that makes models comparable; a subscription isn't billed by it.

Kept in <data>/limits.json for DAYS days: numbers, times, levels, efforts, the agent's id and Dovestar's own role names;
no text of any chat, no file name, no name the user gave. A cloud chat's data folder starts empty, so
there nothing is learned past the chat, and nothing is said.

Usage: python3 guard_state.py limits --file STATE [--project DIR]    (what was learned, as JSON; STATE is this chat's
       state file: its folder holds limits.json, and it says where the chat's transcript is)
"""
import argparse
import json
import os

import hosts
import levels
import profile_snapshot
from hook_support import data_folder, locked, now, read_json, write_json

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = ("runs", "starts", "hits")
KEPT = 300   # observations of each kind kept, the newest
DAYS = 30    # and how long: older ones say little about today's models and plan, and a level not offered may be again
MOST = 1e15  # no count comes near it; a larger number is damage
MINIMUM, WINDOW_HOURS = 5, 5   # when defaults.json can't be read


def path():
    return os.path.join(data_folder(), "limits.json")


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < MOST


def observations(value):
    """The entries of a list that can be used: objects with a time, not in the future and not older than DAYS."""
    if not isinstance(value, list):
        return []
    oldest, newest = now() - DAYS * 86_400, now()
    return [e for e in value if isinstance(e, dict) and is_number(e.get("at")) and oldest <= e["at"] <= newest]


def load():
    """{runs, starts, hits} as recorded; empty lists when there is no file, or none that can be read."""
    try:
        found = read_json(path(), {})
    except (OSError, ValueError, RecursionError):
        found = {}
    found = found if isinstance(found, dict) else {}
    return {kind: observations(found.get(kind)) for kind in KINDS}


def record(change):
    """Read, change and write the observations under their lock, the newest KEPT of each kind."""
    with locked(path()):
        found = load()
        change(found)
        write_json(path(), {"version": 1, **{kind: rows[-KEPT:] for kind, rows in found.items()}})


def totals(used, models):
    """{tokens, usd, model} of a list of responses (the host port's usage); usd None when a model has no price here."""
    tokens, usd = 0, 0.0
    for each in used:
        tokens += sum(each[key] for key in levels.RATES)
        row = levels.row_of(models, each["model"])[1]
        price = levels.cost(row, each) if row else None
        usd = None if usd is None or price is None else usd + price
    return {"tokens": tokens, "usd": usd, "model": used[-1]["model"] if used else None}


def note_run(agent, used, models, given, defaults):
    """Record a finished agent's run. An agent that is resumed stops again with the same transcript, grown: its entry
    is replaced. `recent` is the part inside the window and after the last limit reached. given: {role,
    effort}; a role that isn't Dovestar's is not named."""
    if not used:
        return
    found = totals(used, models)
    entry = {"at": now(), "agent": agent, "role": given["role"] if given["role"] in levels.ROLES else "other",
             "effort": given["effort"], "level": levels.level_of(models, found["model"], given["effort"]),
             "tokens": found["tokens"], "usd": found["usd"]}

    def change(kept):
        since = max([now() - window_seconds(defaults), *(h["at"] for h in kept["hits"])])
        entry["recent"] = totals([u for u in used if u["at"] is None or u["at"] >= since], models)["usd"]
        kept["runs"] = [r for r in kept["runs"] if not agent or r.get("agent") != agent] + [entry]
    record(change)


def note_start(asked, given_model, models):
    """Record whether the model a call asked for was given: its levels (the rows the call names) when it was; when it
    wasn't, only where that is certain. It isn't where the rows name several models, or none, nor where the model given
    is one no row has or has the alias asked for in its name: the alias may have moved to
    another model of its family."""
    given = [level for level in asked if levels.runs_row(models, given_model, models[level])]
    if not given:
        names = {levels.plain(models[level].get("model")) for level in asked}
        aliases = [levels.plain(models[level].get("start")) for level in asked]
        if len(names) != 1 or "" in names or levels.row_of(models, given_model)[0] is None or \
                any(alias and alias in levels.plain(given_model) for alias in aliases):
            return
    entries = [{"at": now(), "level": level, "given": bool(given)} for level in given or asked]
    record(lambda kept: kept["starts"].extend(entries))


def spent(runs, main_used, models, since):
    """The list price used since a time: the main session's responses and the recorded agents'; None when the session's
    can't be read or a price is missing, since a part of the sum would pass for the whole."""
    main = None if main_used is None else totals(main_used, models)["usd"]
    agents = [r.get("recent") for r in runs if r["at"] >= since]
    return None if main is None or not all(is_number(v) for v in agents) else main + sum(agents)


def window_seconds(defaults):
    hours = (defaults.get("learnedLimits") or {}).get("windowHours")
    return (hours if is_number(hours) and hours > 0 else WINDOW_HOURS) * 3600


def note_hit(transcript, models, defaults):
    """Record that the plan's usage limit ended a turn. Tries again within the same window are one observation."""
    since = now() - window_seconds(defaults)
    main_used = hosts.current().usage(transcript, since)

    def change(kept):
        if any(h["at"] >= since for h in kept["hits"]):
            return
        used = spent(kept["runs"], main_used, models, since)
        if used:
            kept["hits"].append({"at": now(), "usd": used})
    record(change)


def median(values):
    """The lower median: a value that was really seen, and the more careful of the two in the middle."""
    ordered = sorted(values)
    return ordered[(len(ordered) - 1) // 2]


def known(profile, defaults, transcript=None):
    """What is known now: {learned, runs: {level: {tokens, usd, seen}}, notOffered: [levels], left: USD left of the
    window or None, window: USD or None, seen: {runs, hits}}. Only what at least the minimum of observations says, but
    for `seen`; learned: whether `left` came from past limits. What was used is counted from the last limit reached,
    when that is inside the window: the session going on shows that the host's window has opened again."""
    caps, models = (profile or {}).get("caps") or {}, (profile or {}).get("models") or {}
    result = {"learned": False, "runs": {}, "notOffered": [], "left": None, "window": None,
              "seen": {"runs": 0, "hits": 0}}
    if caps.get("learned") is False:
        return result
    minimum = max(1, (defaults.get("referenceClass") or {}).get("minimum", MINIMUM))
    found = load()
    for level in levels.ORDER:
        rows = [r for r in found["runs"] if r.get("level") == level and is_number(r.get("tokens"))]
        prices = [r["usd"] for r in rows if is_number(r.get("usd"))]
        if len(rows) >= minimum:
            result["runs"][level] = {"tokens": median([r["tokens"] for r in rows]), "seen": len(rows),
                                     "usd": median(prices) if len(prices) >= minimum else None}
        starts = [s.get("given") for s in found["starts"] if s.get("level") == level][-minimum:]
        if len(starts) == minimum and not any(starts):
            result["notOffered"].append(level)
    hits = [h for h in found["hits"] if is_number(h.get("usd"))]
    result["seen"] = {"runs": len(found["runs"]), "hits": len(hits)}
    if len(hits) >= minimum:
        since = max(now() - window_seconds(defaults), *(h["at"] for h in hits))
        used = spent(found["runs"], hosts.current().usage(transcript, since), models, since)
        result["window"] = median([h["usd"] for h in hits])
        if used is not None:
            result["left"], result["learned"] = max(0.0, result["window"] - used), True
    return result


def transcript_of(state_file):
    """Where a chat's transcript is, from its state file; None when that can't be told."""
    try:
        found = read_json(state_file, {}) if state_file else {}
    except (OSError, ValueError, RecursionError):
        found = {}
    return found.get("transcript") if isinstance(found, dict) else None


def main(argv):
    p = argparse.ArgumentParser(prog="guard_state.py limits", description="See the header of limits.py.")
    p.add_argument("--file", required=True)
    p.add_argument("--project", default=os.getcwd())
    a = p.parse_args(argv)
    defaults = read_json(os.path.join(HERE, "defaults.json"), {})
    print(json.dumps(known(profile_snapshot.load_disk(a.project, explicit=True), defaults, transcript_of(a.file)),
                     indent=1))
    return 0
