"""Checks of the agent-start stage: before the Agent tool starts a subagent."""
import re

from hook_support import base_role

from checks import check
from checks.write import not_ready, start_building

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
    return None


@check()
def agent_budget(ctx):
    """Agent runs against the plan's size: past the plan's estimate, a note (the estimate was a forecast); past the
    size's Allowance row, the work owner is asked, since the work has outgrown its size (as a file outside the plan
    does). A plan with no size row is held to its estimate."""
    if not ctx.plan:
        return None
    estimate = (ctx.plan.get("estimate") or {}).get("agentRuns")
    estimate = estimate if isinstance(estimate, int) and not isinstance(estimate, bool) else None
    row = ctx.allowance()
    run = ctx.state["agentRuns"] + 1
    cap = max(row["agents"], estimate or 0) if row else None   # an estimate past the row was confirmed as such
    if cap is not None and run > cap:
        who = f"size {ctx.plan.get('size')}" if cap == row["agents"] else "the confirmed plan"
        return {"finding": f"this would be agent run {run}; {who} allows {cap}.",
                "fix": "the work owner can answer y to let this run through, or move the plan to a larger size"}
    if estimate is not None and run > estimate:
        if row is None:
            return {"finding": f"this would be agent run {run}; the confirmed plan allows {estimate}.",
                    "fix": "ask the work owner to widen the plan's estimate, then go on"}
        return {"note": f"Dovestar: agent run {run} goes past the plan's estimate of {estimate}, within size "
                        f"{ctx.plan.get('size')}'s {row['agents']}."}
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
