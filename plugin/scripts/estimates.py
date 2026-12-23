"""Dovestar estimates: what a change of each size may use, as a range read from the project's own past sprints
(decision 0026).

Reference class forecasting (the outside view; Kahneman and Lovallo, Flyvbjerg): a plan is judged against the
actual outcomes of a class of similar past work, not only against its own forecast. Here the class is the
project's past sprints of the same size, read from the `Dovestar-Sprint:` trailers of its commits (guard_state.py
writes them); at least `referenceClass.minimum` of them (defaults.json), else the built-in Allowance rows apply,
and for a count fewer sprints recorded, that count's built-in top.

  P50: the median of the class, what a sprint of that size usually takes;
  P90: what nine sprints in ten stayed within: the top of the range. Inside the range the work goes on without a
       question; past its top the guards ask the work owner once (it spends his usage).

Percentiles by the nearest-rank method, so each is a count some past sprint actually had. A plan's own estimate
may give three points per count ([best, likely, worst]); PERT weighs them as (best + 4 * likely + worst) / 6, with a
spread of (worst - best) / 6.

Usage: python3 estimates.py range --project DIR --size XS|S|M|L    (prints the range as JSON)
"""
import json
import math
import os
import subprocess
import sys

from guard_state import TRAILER
from guard_state import TRAILER_COUNTS as COUNTS
from hook_support import GIT, read_json, single_repository

RECORD, VALUES = "\x1e", "\x1f"   # separators of git log's output: one record per commit, one value per trailer
SIZES = ("XS", "S", "M", "L")
HERE = os.path.dirname(os.path.abspath(__file__))
GIT_SECONDS = 5
POINTS = 3   # best, likely, worst
MOST = 1_000_000   # no count of a sprint comes near it; a larger number is a slip, and could not be weighed
USAGE_ARGS = 6


def defaults():
    return read_json(os.path.join(HERE, "defaults.json"), {})


def fields_of(value):
    """{size, runs, checks, rounds, minutes} from one trailer's value: whole numbers (ASCII digits) where a count is
    written as one, else None (a sprint with "unknown" minutes still counts for its other counts)."""
    fields = dict(p.split("=", 1) for p in value.split() if "=" in p)
    row = {"size": fields.get("size")}
    for key in COUNTS.values():
        text = fields.get(key, "")
        row[key] = int(text) if text.isascii() and text.isdigit() and len(text) < len(str(MOST)) else None
    return row


def parse(text):
    """Each `Dovestar-Sprint:` line in a text, as fields_of reads it."""
    prefix = TRAILER + ":"
    return [fields_of(line[len(prefix):]) for line in (text or "").splitlines() if line.startswith(prefix)]


def sprints(root):
    """The project's past sprints, newest first: the Dovestar-Sprint trailer of each commit, read as git reads
    trailers (the block at the message's end, so an example quoted in a message's body is not one), the last one
    where a commit has several. The repository is the project's folder, or its only repository; [] when git can't
    read them."""
    repo = single_repository(root)
    if repo is None:
        return []
    form = f"--format=%(trailers:key={TRAILER},valueonly,separator=%x1f){RECORD}"
    try:
        out = subprocess.run([*GIT, "-C", repo, "log", form], capture_output=True, text=True, timeout=GIT_SECONDS,
                             check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    if out.returncode != 0:
        return []
    found = []
    for record in out.stdout.split(RECORD):
        values = [v.strip() for v in record.split(VALUES) if v.strip()]
        if values:
            found.append(fields_of(values[-1]))
    return found


def percentile(values, share):
    """The nearest-rank percentile: the smallest value that at least `share` of the values are at or below."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def built_in(size, settings=None):
    """The built-in Allowance row for a size, as the range's top (no median: a fixed row has none)."""
    row = next((r for r in (settings or defaults()).get("allowance", []) if r.get("size") == size), None)
    if row is None:
        return None
    return {"source": "built-in", "size": size, "sprints": 0, "p50": None,
            "p90": {"agents": row["agents"], "checkRuns": row["checkRuns"], "rounds": row["rounds"], "minutes": None}}


def allowance_range(root, size, settings=None, past=None):
    """{source: history|built-in, size, sprints, p50, p90} for a size: from the project's past sprints of that size
    when there are enough of them, else the built-in row (with how many past sprints there were)."""
    settings = settings or defaults()
    if size not in SIZES:
        return None
    rule = settings.get("referenceClass") or {}
    minimum = max(1, rule.get("minimum", 5))
    share = rule.get("top", 0.9)
    same = [s for s in (sprints(root) if past is None else past) if s.get("size") == size]
    if len(same) < minimum:
        found = built_in(size, settings)
        if found:
            found["sprints"] = len(same)
        return found
    p50, p90 = {}, {}
    row = (built_in(size, settings) or {}).get("p90") or {}
    for key, column in COUNTS.items():
        values = [s[column] for s in same if s.get(column) is not None]
        enough = len(values) >= minimum
        p50[key] = percentile(values, 0.5) if enough else None
        p90[key] = percentile(values, share) if enough else row.get(key)   # too few for this count: the row's
    return {"source": "history", "size": size, "sprints": len(same), "p50": p50, "p90": p90}


def three_points(value):
    """(best, likely, worst) for an estimate given as [best, likely, worst], or as one number (all three alike);
    None for anything else."""
    def whole(v):
        return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= MOST
    if whole(value):
        return value, value, value
    if isinstance(value, list) and len(value) == POINTS and all(whole(v) for v in value) and \
            value[0] <= value[1] <= value[2]:
        return tuple(value)
    return None


def pert(best, likely, worst):
    """The PERT mean and spread of a three-point estimate."""
    return (best + 4 * likely + worst) / 6, (worst - best) / 6


def main(argv):
    if len(argv) != USAGE_ARGS or argv[1] != "range" or argv[2] != "--project" or argv[4] != "--size":
        sys.stderr.write("usage: estimates.py range --project DIR --size XS|S|M|L\n")
        return 2
    found = allowance_range(argv[3], argv[5])
    if found is None:
        sys.stderr.write(f"estimates.py: no size {argv[5]} (sizes: {', '.join(SIZES)})\n")
        return 2
    print(json.dumps(found, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
