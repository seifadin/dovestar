"""Dovestar context cost: whether the main session should hand off before new work starts.

Never a fixed number: each time, it compares two costs for the next piece of work, from
  - the session's own transcript (the hook's transcript_path): the context the last turn of the main session
    carried, the one its first turn carried (a fresh session's start), and the model that ran it;
  - the profile's Models row for that model: its prices (input, output, cache read and write, USD per 1M tokens)
    and its context window, read from the vendor's pages (the setup skill's Models step);
  - the new plan's turns estimate: the main session's model responses (ladder, Fit), the unit the
    transcript counts;
  - the cost of a handoff (defaults' handoffCost: the tokens a handoff takes to write; the context a fresh
    session starts with when the transcript can't show it).

  stay  = turns * context now * cache read
  move  = handoff tokens * output + fresh context * cache write + turns * fresh context * cache read
A handoff is proposed when move < stay, or when the context, growing at this session's own rate per turn, would
pass the model's window within the plan's turns (the rate: the median growth of its last few turns). What can't
be read is named, never guessed.

Usage: python3 context_cost.py TRANSCRIPT PROFILE.md TURNS   (prints the judgment as JSON)
"""
import json
import os
import sys

import profile_snapshot
from hook_support import read_json

MILLION = 1_000_000
RECENT = 5   # the turns whose growth gives the rate: their median, so one large read doesn't set it
USAGE_ARGS = 4


def context_of(usage):
    """The tokens a turn's request carried in all: new input, cache reads and cache writes."""
    keys = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    values = [usage.get(k) for k in keys]
    if not any(isinstance(v, int) and not isinstance(v, bool) for v in values):
        return None
    return sum(v for v in values if isinstance(v, int) and not isinstance(v, bool) and v > 0)


def measure(path):
    """{first, now, turns, model, growth} from the main session's model responses in a transcript (JSON lines), or
    None when the file can't be read or holds no main-session response with usage. A response written as several
    lines (one per content block, the same message id) counts once; subagents' lines (isSidechain) are left out."""
    if not isinstance(path, str) or not path or not os.path.isfile(path):
        return None
    seen, ids = [], {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict) or entry.get("type") != "assistant" or entry.get("isSidechain"):
                    continue
                message = entry.get("message")
                usage = message.get("usage") if isinstance(message, dict) else None
                size = context_of(usage) if isinstance(usage, dict) else None
                if not size:
                    continue
                model = message.get("model") if isinstance(message.get("model"), str) else ""
                given = message.get("id") if isinstance(message.get("id"), str) else None
                if given in ids:   # the same request written again (another content block): keep its last line
                    seen[ids[given]] = (size, model)
                    continue
                if given:
                    ids[given] = len(seen)
                seen.append((size, model))
    except OSError:
        return None
    if not seen:
        return None
    last = [size for size, _ in seen[-RECENT - 1:]]
    recent = [b - a for a, b in zip(last, last[1:])]
    growth = sorted(recent)[len(recent) // 2] if recent else 0
    return {"first": seen[0][0], "now": seen[-1][0], "turns": len(seen), "model": seen[-1][1],
            "growth": max(0, growth)}


def model_row(models, model):
    """The profile's Models row for the model that ran the session (its ID, or an ID it starts with)."""
    for row in (models or {}).values():
        given = row.get("model") if isinstance(row, dict) else None
        if given and model and (model == given or model.startswith(given)):
            return row
    return None


def judge(measured, row, turns, costs):
    """{"handoff": bool or None, "reason": text, ...the figures}. handoff is None when it can't be judged."""
    if measured is None:
        return {"handoff": None, "reason": "the session's transcript can't be read here, so its context can't be "
                                           "measured"}
    if row is None:
        model = measured["model"] or "the session's model"
        return {"handoff": None, "reason": f"the profile's Models section has no row for {model}, so its prices and "
                                           "window are unknown"}
    missing = [k for k in ("output", "cacheRead", "cacheWrite", "window") if row.get(k) is None]
    if missing:
        return {"handoff": None, "reason": "the Models row for " + row.get("model", "?") + " lacks "
                                           + ", ".join(missing) + " (read them again with the setup skill's Models "
                                           "step)"}
    now, first = measured["now"], measured["first"]
    fresh = first if measured["turns"] > 1 else costs.get("freshContextTokens", first)
    stay = turns * now * row["cacheRead"] / MILLION
    move = (costs.get("handoffOutputTokens", 0) * row["output"] + fresh * row["cacheWrite"]
            + turns * fresh * row["cacheRead"]) / MILLION
    growth = measured.get("growth", 0)
    reach = now + turns * growth
    figures = {"contextNow": now, "freshContext": fresh, "turns": turns, "stayUsd": round(stay, 4),
               "handoffUsd": round(move, 4), "projectedContext": round(reach), "window": row["window"]}
    if reach > row["window"]:
        return {"handoff": True, **figures,
                "reason": f"the context ({now} tokens) would reach about {round(reach)} in {turns} turns, past the "
                          f"model's window of {row['window']}"}
    if move < stay:
        return {"handoff": True, **figures,
                "reason": f"{turns} turns on this context ({now} tokens) would cost about ${stay:.2f}, against about "
                          f"${move:.2f} with a handoff to a fresh session"}
    return {"handoff": False, **figures,
            "reason": f"staying costs about ${stay:.2f} for {turns} turns, a handoff about ${move:.2f}"}


def main(argv):
    if len(argv) != USAGE_ARGS:
        sys.stderr.write("usage: context_cost.py TRANSCRIPT PROFILE.md TURNS\n")
        return 2
    try:
        turns = int(argv[3])
        with open(argv[2], encoding="utf-8") as f:
            models = profile_snapshot.parse(f.read()).get("models")
    except (OSError, ValueError) as error:
        sys.stderr.write(f"context_cost.py: {error}\n")
        return 2
    measured = measure(argv[1])
    costs = read_json(os.path.join(os.path.dirname(os.path.abspath(__file__)), "defaults.json"), {}).get(
        "handoffCost", {})
    row = model_row(models, measured["model"]) if measured else None
    print(json.dumps(judge(measured, row, turns, costs), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
