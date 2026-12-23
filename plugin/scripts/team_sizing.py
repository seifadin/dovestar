"""Dovestar team sizing: the team a piece of work needs, and the best team that fits a budget (decision 0033).

It works in levels (lite, entry, middle, top) and efforts only: which model a level is, what a run costs and what is
allowed are given to it (levels.py, limits.py, the settings' Caps), so it is the same for every vendor.

  need   by the ladder: the roles its size calls for, each at its level and effort
  best   the need, made cheaper only as far as the budget asks, first where it costs the checks least. Never above the
         need (cost before speed) but where a level may not be used, never to top (it runs only on the work owner's
         yes), and never below the level that independent checks and high-risk parts call for: when even that doesn't
         fit, it says so. A level the work owner set in the Caps stays, unless it may not be used.

Usage: python3 guard_state.py team need|best --file STATE --plan PLAN.json [--project DIR]
         [--developers N] [--questions N] [--map]
         PLAN.json: a plan, or just its size, parts and scores; STATE: this chat's state file, which
         says what was learned and what is left; --developers: agents that build (0: the main session
         does); --questions: one researcher each; --map: this session already holds the map (no explorer at L)
"""
import argparse
import json
import os
import sys
from typing import NamedTuple

import hosts
import levels
import limits
import plan_file
import profile_snapshot

# The ladder's table (The ladder, and Model levels): a role's level, and the level a high-risk part asks of its checks.
ROLE_LEVELS = {"explorer": "entry", "researcher": "entry", "orchestrator": "entry", "developer": "entry",
               "tester": "entry", "visual-checker": "entry", "reviewer": "middle", "auditor": "middle"}
HIGH_RISK_LEVEL = "middle"
INDEPENDENT = ("reviewer", "auditor")
MOST = 1000   # agents of one row; more is a slip


class Rules(NamedTuple):
    """What a team is fitted to."""
    budget: dict    # {runs, tokens, usd}, None for a measure with no limit
    costs: dict     # {level: {tokens, usd}}: what one run takes, as far as it is known
    allowed: list   # the levels that may be used
    high: bool      # whether a part of the work is high-risk
    models: dict    # the settings' Models rows, for each level's default effort
    highest: tuple  # the highest efforts allowed, by the settings and by an administrator (None: no cap)


MEASURES = (("runs", "agent runs"), ("tokens", "tokens"), ("usd", "USD at list price"))


def roles(size, visible, developers, questions, has_map):
    """[(role, agents)] the ladder calls for at a size, the main session's own roles left out."""
    if size == "XS":
        return []
    if size == "S":
        return [("reviewer", 1)]
    if size == "M":
        return [("developer", developers), ("tester", 1), ("reviewer", 1)]
    return [("explorer", 0 if has_map else 1), ("researcher", questions), ("orchestrator", 1),
            ("developer", developers), ("tester", 1), ("visual-checker", int(visible)), ("reviewer", 1), ("auditor", 1)]


def need(plan, profile, developers=0, questions=0, has_map=False):
    """The team a plan's size, risk and visibility call for: [{role, level, effort, runs, set}], one re-check run
    counted for each checking role. The project's Caps choose a role's level or effort, and the highest effort; `set`
    names what they chose, which best() leaves as it is."""
    caps, models = profile.get("caps") or {}, profile.get("models") or {}
    high, scores = plan_file.highest_risk(plan) == "high", plan.get("scores")
    visible, team = isinstance(scores, dict) and bool(scores.get("visible")), []
    for role, agents in roles(plan.get("size"), visible, developers, questions, has_map):
        if not agents:
            continue
        checking = role in levels.CHECKING_ROLES
        level = (caps.get("roleLevels") or {}).get(role) or \
            (HIGH_RISK_LEVEL if high and checking else ROLE_LEVELS[role])
        effort = levels.effort_for(role, high, models.get(level), caps.get("roleEfforts"))
        team.append({"role": role, "level": level, "runs": agents + (1 if checking else 0),
                     "effort": effort and levels.capped(effort, caps.get("effort")),
                     "set": [key for key in ("level", "effort") if role in (caps.get(f"role{key.title()}s") or {})]})
    return team


def floor(member, high):
    """The lowest level a member may run at: what its role's checks call for, never above the level it is on (a plan's
    own lower choice isn't raised)."""
    checks = member["role"] in INDEPENDENT or (high and member["role"] in levels.CHECKING_ROLES)
    return min(HIGH_RISK_LEVEL if checks else "lite", member["level"], key=levels.ORDER.index)


def spend(team, costs):
    """{runs, tokens, usd} of a team; a measure is None when a level's cost isn't known yet."""
    found = {"runs": sum(m["runs"] for m in team)}
    for measure in ("tokens", "usd"):
        each = [(m["runs"], (costs.get(m["level"]) or {}).get(measure)) for m in team]
        found[measure] = None if any(cost is None for _, cost in each) else sum(runs * cost for runs, cost in each)
    return found


def past(taken, most):
    """Whether a measure goes past its budget; one unknown on either side doesn't. (Runs are scaled by fractions:
    what is past by a rounding alone isn't.)"""
    return taken is not None and most is not None and taken > most * (1 + 1e-9)


def against(taken, most):
    """The two numbers in words, with as many decimals as it takes to tell them apart."""
    for decimals in (2, 6, 12):
        shown = [f"{n:,.{decimals}f}".rstrip("0").rstrip(".") for n in (taken, most)]
        if shown[0] != shown[1]:
            break
    return " against ".join(shown)


def over(total, budget):
    """What goes past the budget, in words; a measure unknown on either side is not judged."""
    return [f"{label} {against(total[key], budget[key])}" for key, label in MEASURES
            if past(total[key], budget.get(key))]


def fits(total, budget):
    """True or False, or None when nothing is budgeted or a budgeted measure isn't known (one known to be past it is
    enough for False)."""
    asked = [key for key, _ in MEASURES if budget.get(key) is not None]
    if over(total, budget):
        return False
    return None if not asked or any(total[key] is None for key in asked) else True


def allowed_level(level, allowed, lowest):
    """The nearest allowed level: the same, else the next one down to the role's lowest, else the next one up below top;
    None when there is none."""
    at, bottom = levels.ORDER.index(level), levels.ORDER.index(lowest)
    below = [name for name in reversed(levels.ORDER[bottom:at + 1]) if name in allowed]
    above = [name for name in levels.ORDER[max(at, bottom):levels.ORDER.index("top")] if name in allowed]
    return next(iter(below + above), None)


def saves(costs, level, lower, measures):
    """Whether a run on the lower level is known to take less of each measure that is past the budget."""
    here, there = costs.get(level) or {}, costs.get(lower) or {}
    return all(there.get(m) is not None and there[m] < here[m] for m in measures)


def cheaper(team, rules, measures):
    """The next change that brings these measures down: a role that doesn't check goes down a level before one that
    does, the highest level first. (the member, its new level), or None when no known change helps."""
    for checking in (False, True):
        steps = []
        for member in team:
            if (member["role"] in levels.CHECKING_ROLES) != checking:
                continue
            if "level" in member["set"]:
                continue
            at, bottom = levels.ORDER.index(member["level"]), levels.ORDER.index(floor(member, rules.high))
            lower = [name for name in reversed(levels.ORDER[bottom:at])
                     if name in rules.allowed and saves(rules.costs, member["level"], name, measures)]
            if lower:
                steps.append((at, member["runs"], member, lower[0]))
        if steps:
            _, _, member, level = max(steps, key=lambda step: step[:2])
            return member, level
    return None


def best(team, rules):
    """The strongest team within a budget: {team, fits: True, False or None (can't be told), over, changes, missing,
    total}. missing: the roles no allowed level can fill. A lower level doesn't lower the number of runs, so a team past
    its runs alone is left as it is."""
    team, changes, missing = [dict(m) for m in team], [], []

    def move(member, level, why=""):
        changes.append(f"the {member['role']} on {level} instead of {member['level']}{why}")
        default = (rules.models.get(level) or {}).get("effort")
        if "effort" not in member["set"] and member["effort"] != levels.HIGH_RISK_EFFORT and default:
            member["effort"] = levels.capped(default, *rules.highest)
        member["level"] = level

    for member in team:
        level = allowed_level(member["level"], rules.allowed, floor(member, rules.high))
        if level is None:
            missing.append(member["role"])
        elif level != member["level"]:
            move(member, level, f" ({member['level']} is not allowed, or not offered)")
            member["set"] = [key for key in member["set"] if key != "level"]   # it may go on down
    while True:
        total = spend(team, rules.costs)
        measures = [key for key in ("tokens", "usd") if past(total[key], rules.budget.get(key))]
        step = cheaper(team, rules, measures) if measures else None
        if step is None:
            break
        move(*step)
    return {"team": team, "fits": fits(total, rules.budget), "over": over(total, rules.budget), "changes": changes,
            "missing": missing, "total": total}


def allowed_levels(profile, known, policy):
    """The levels that may be used: the settings' Caps, the administrator's policy, and what use has shown."""
    chosen = (profile.get("caps") or {}).get("levels") or levels.ORDER
    models = profile.get("models") or {}

    def permitted(level):
        row = models.get(level) or {}
        names = {row.get("start"), row.get("model")} - {None, ""}

        def names_it(entry):   # a family (opus), a version's start (claude-opus-5) or a whole ID
            return entry in names or any(n.startswith(entry) for n in names if entry.startswith("claude-"))
        listed = policy.get("models") is None or any(names_it(e) for e in policy["models"])
        return listed and not any(names_it(e) for e in policy.get("denied") or [])
    return [level for level in levels.ORDER if level in chosen and permitted(level)
            and level not in known["notOffered"]]


def budget_of(profile, known):
    """{runs, tokens, usd}: the settings' Caps; the lower of their USD and what is left of the learned window."""
    caps = profile.get("caps") or {}
    money = [v for v in (caps.get("usd"), known["left"]) if v is not None]
    return {"runs": caps.get("agentRuns"), "tokens": caps.get("tokens"), "usd": min(money) if money else None}


def rules_for(plan, profile, known, policy):
    return Rules(budget_of(profile, known), known["runs"], allowed_levels(profile, known, policy),
                 plan_file.highest_risk(plan) == "high", profile.get("models") or {},
                 ((profile.get("caps") or {}).get("effort"), policy.get("effort")))


def planned(plan, chosen):
    """A plan's own team as members, its runs scaled to the estimate's worst case; rows this can't read are left out.
    chosen: the levels the Caps give the roles, which stay."""
    team = [{"role": str(m.get("role")).rsplit(":", 1)[-1], "level": m["level"], "effort": m.get("effort"),
             "runs": m["count"] if plan_file.whole(m.get("count")) and 0 < m["count"] <= MOST else 1,
             "set": ["effort"] if m.get("effort") else []}
            for m in plan["team"] if isinstance(m, dict) and m.get("level") in levels.ORDER]
    for member in team:
        if chosen.get(member["role"]) == member["level"]:
            member["set"].append("level")
    estimate = plan.get("estimate")
    points = plan_file.estimates.three_points(estimate.get("agentRuns")) if isinstance(estimate, dict) else None
    counted = sum(m["runs"] for m in team)
    if points and counted and points[2] > counted:
        for member in team:
            member["runs"] *= points[2] / counted
    return team


def judge(plan, profile, known, policy=None):
    """What to say of a plan's own team, as {problems, advice}: what goes past the budget or uses a level that may not
    be used, and what would mend it. Both empty when there is nothing to say."""
    team = planned(plan, (profile.get("caps") or {}).get("roleLevels") or {})
    rules = rules_for(plan, profile, known, hosts.current().policy() if policy is None else policy)
    total = spend(team, rules.costs)
    beyond = over(total, rules.budget)
    barred = sorted({m["level"] for m in team} - set(rules.allowed), key=levels.ORDER.index)
    if not beyond and not barred:
        return {"problems": [], "advice": ""}
    rough = known["learned"] and rules.budget["usd"] == known["left"] and past(total["usd"], rules.budget["usd"])
    learned = " (what is left was learned from past limits, so it is rough)" if rough else ""
    problems = [f"it goes past the budget: {'; '.join(beyond)}{learned}"] if beyond else []
    problems += [f"it uses a level that is not allowed, or not offered: {', '.join(barred)}"] if barred else []
    found = best(team, rules)
    changes = "; ".join(found["changes"])
    if found["missing"]:
        advice = f"no allowed level can do the work of: {', '.join(found['missing'])}"
    elif found["over"]:
        advice = "no choice of levels is known to fit it; a smaller piece of work, fewer runs, or a later start would"
    elif beyond and found["fits"] is None:
        advice = f"it can't be told yet whether this would fit, since what a run takes there isn't known: {changes}"
    else:
        advice = f"this would mend it: {changes}"
    return {"problems": problems, "advice": advice}


def main(argv):
    p = argparse.ArgumentParser(prog="guard_state.py team", description="See the header of team_sizing.py.")
    p.add_argument("what", choices=("need", "best"))
    p.add_argument("--plan", required=True)
    p.add_argument("--project", default=os.getcwd())
    p.add_argument("--file", required=True)
    p.add_argument("--developers", type=int, default=0)
    p.add_argument("--questions", type=int, default=0)
    p.add_argument("--map", action="store_true")
    a = p.parse_args(argv)
    try:
        with open(a.plan, encoding="utf-8-sig") as f:
            plan = json.load(f)
    except (OSError, ValueError, RecursionError) as error:
        sys.stderr.write(f"team_sizing.py: cannot read {a.plan}: {error}\n")
        return 2
    if not isinstance(plan, dict) or plan.get("size") not in plan_file.SIZES or a.developers < 0 or a.questions < 0:
        sys.stderr.write("team_sizing.py: a plan needs a size (XS, S, M or L); counts are 0 or more\n")
        return 2
    profile = profile_snapshot.load_disk(a.project, explicit=True)
    team, policy = need(plan, profile, a.developers, a.questions, a.map), hosts.current().policy()
    for member in team:
        member["effort"] = member["effort"] and levels.capped(member["effort"], policy["effort"])
    found = {"team": team}
    if a.what == "best":
        known = limits.known(profile, plan_file.defaults(), limits.transcript_of(a.file))
        rules = rules_for(plan, profile, known, policy)
        found = {"budget": rules.budget, "learned": known["learned"], **best(team, rules)}
    print(json.dumps(found, indent=1))
    return 0
