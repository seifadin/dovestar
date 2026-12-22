"""Checks of the agent-start stage: before the Agent tool starts a subagent."""
import re

import estimates
from hook_support import base_role

from checks import check
from checks.write import ahead_note, not_ready, start_building

ABSOLUTE_PATH = re.compile(r"(?<![\w./-])(?:/[\w.@+-]+){2,}|(?<![\w])[A-Za-z]:[\\/][\w.\\/-]+")


def brief(ctx):
    prompt = ctx.tool_input.get("prompt")
    return prompt if isinstance(prompt, str) else ""


def role(ctx):
    value = base_role(ctx.tool_input.get("subagent_type"))
    return value if isinstance(value, str) and value else "general-purpose"


@check(fail_closed=True)
def ready_gate_agents(ctx):
    if role(ctx) in ctx.defaults.get("readOnlyRoles", []):
        return None   # a role that only reads may start before the plan is confirmed
    found = not_ready(ctx)
    if found:
        return {"finding": f"starting an agent before the work is ready: {found['finding']}", "fix": found["fix"]}
    ctx.after_allow.append(lambda: start_building(ctx))
    return ahead_note(ctx)


@check()
def agent_budget(ctx):
    """Agent runs against the top of the plan's range (P90 of the project's past sprints of its size, else the
    built-in row; estimates.py): past the plan's own estimate, a note (the estimate was a forecast); past the top,
    the work owner is asked once for the plan (decision 0026). A plan with no range is held to its estimate. The
    estimate may be [best, likely, worst]: its worst case is what was confirmed."""
    if not ctx.plan:
        return None
    points = estimates.three_points((ctx.plan.get("estimate") or {}).get("agentRuns"))
    estimate = points[2] if points else None
    row = ctx.allowance()
    top = row.get("agents") if row else None
    run = ctx.state["agentRuns"] + 1
    cap = max(top, estimate or 0) if top is not None else None   # an estimate past the top was confirmed as such
    if cap is not None and run > cap:
        who = ctx.range_name() if cap == top else "the confirmed plan's estimate"
        return ctx.ask_once("agentRuns", f"this would be agent run {run}; {who} is {cap}.",
                            "start no more agents than the plan needs")
    if estimate is not None and run > estimate:
        if cap is None:
            return {"finding": f"this would be agent run {run}; the confirmed plan allows {estimate}.",
                    "fix": "ask the work owner to widen the plan's estimate, then go on"}
        return {"note": f"Dovestar: agent run {run} goes past the plan's estimate of {estimate}, within "
                        f"{ctx.range_name()} of {top}."}
    return None


@check()
def agent_level(ctx):
    name = role(ctx)
    level = next((t.get("level") for t in (ctx.plan or {}).get("team", []) if base_role(t.get("role")) == name), None)
    models = ctx.profile.get("models") or {}
    if level is None or level not in models:
        return None
    start, full = models[level].get("start", "").lower(), models[level].get("model", "").lower()
    given = ctx.tool_input.get("model")
    if not isinstance(given, str) or not given:
        return {"finding": f"the {name} is planned on level {level}, but the call names no model.",
                "fix": f"start it with model {start or full}"}
    given = given.lower()
    if given in (start, full) or (start and start in given):
        return None
    return {"finding": f"the {name} is planned on level {level} ({start or full}), but it is started on {given}.",
            "fix": f"start it with model {start or full}, or ask the work owner to change its level in the plan"}


@check()
def brief_6w1h(ctx):
    text = brief(ctx)
    missing = [w for w in ctx.defaults.get("briefLabels", [])
               if not re.search(rf"(?im)^[ \t>*_#-]*\**{re.escape(w)}\**[ \t]*[:\-\u2014\u2013]", text)]
    if role(ctx) in ctx.defaults.get("ownerRoles", []) and not re.search(r"(?im)^[ \t>*_#-]*Owner:[ \t]*\S", text):
        missing.append("an Owner line")
    if not ABSOLUTE_PATH.search(text):
        missing.append("an absolute path")
    if not missing:
        return None
    return {"finding": f"the brief for the {role(ctx)} lacks {', '.join(missing)}.",
            "fix": "answer each question once, in one place (who, what, why, where, when, how), and name the files by "
                   "absolute path"}
