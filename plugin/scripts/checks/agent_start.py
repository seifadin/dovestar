"""Checks of the agent-start stage: before the Agent tool starts a subagent."""
import re

import conditions
import estimates
import hosts
import levels
import plan_file
import reading
from hook_support import base_role

from checks import check
from checks.write import ahead_note, start_building

ABSOLUTE_PATH = re.compile(r"(?<![\w./-])(?:/[\w.@+-]+){2,}|(?<![\w])[A-Za-z]:[\\/][\w.\\/-]+")


def brief(ctx):
    return ctx.event.brief


def role(ctx):
    value = base_role(ctx.event.started_role)
    return value if isinstance(value, str) and value else "general-purpose"


@check(fail_closed=True)
def ready_gate_agents(ctx):
    if role(ctx) in ctx.defaults.get("readOnlyRoles", []):
        return None   # a role that only reads may start before the plan is confirmed
    found = conditions.run(ctx, "ready_gate_agents")
    if found and found.get("finding"):
        return {**found, "finding": f"starting an agent before the work is ready: {found['finding']}"}
    ctx.after_allow.append(lambda: start_building(ctx))
    return ahead_note(ctx, found)


@check()
def agent_budget(ctx):
    """Agent runs against the top of the plan's range (P90 of the project's past sprints of its size, else the
    built-in row; estimates.py): past the plan's own estimate, a note (the estimate was a forecast); past the top,
    the work owner is asked once for the plan (decision 0026). A plan with no range is held to its estimate. The
    estimate may be [best, likely, worst]: its worst case is what was confirmed."""
    if not ctx.plan or role(ctx) == reading.ROLE:
        return None
    points = estimates.three_points((ctx.plan.get("estimate") or {}).get("agentRuns"))
    estimate = points[2] if points else None
    run = ctx.counts()["agentRuns"] + 1
    cap, who = ctx.limit("agentRuns", "agents")
    if cap is not None and run > cap:
        return ctx.ask_past_top(f"this would be agent run {run}; {who} is {cap}.",
                                "start no more agents than the plan needs")
    if estimate is not None and run > estimate:
        if cap is None:
            return {"finding": f"this would be agent run {run}; the plan's estimate is {estimate}.",
                    "fix": "ask the work owner to widen the plan's estimate, then go on"}
        return {"note": f"Dovestar: agent run {run} goes past the plan's estimate of {estimate}, within "
                        f"{who} of {cap}."}
    return None


def keeping(level, row, wanted, highest):
    """The effort to ask for so that a row's model stays on its level: the one wanted, else the model's default, else
    the nearest below it, else the nearest above; none past the highest allowed. None when no effort keeps it there."""
    kept = [e for e in levels.EFFORTS if levels.capped(e, highest) == e and levels.moved(level, row, e) == level]
    below = [e for e in kept if levels.capped(e, wanted) == e]
    return next((e for e in (wanted, row.get("effort"), *below[::-1], *kept) if e in kept), None)


def highest_effort(ctx):
    """The lower of the project's highest effort and an administrator's, or None."""
    both = (ctx.profile.get("caps") or {}).get("effort"), hosts.current().policy()["effort"]
    return levels.capped("max", *both) if any(both) else None


def own_effort(ctx, name, member, rows):
    """The effort an agent of this row of the plan's team runs at, or None when nothing gives one: the plan's for it,
    else its role's (levels.effort_for), never above the highest allowed. Where a role has agents on several levels, the
    one on the highest checks the high-risk parts. An effort that would move the model off its level gives way to one
    that doesn't (keeping)."""
    caps, level = ctx.profile.get("caps") or {}, member["level"]
    row, wanted = ctx.profile["models"][level], member.get("effort")
    if wanted not in levels.EFFORTS:
        ranks = [levels.ORDER.index(m["level"]) for m in rows if m["level"] in levels.ORDER]
        leads = level not in levels.ORDER or levels.ORDER.index(level) == max(ranks)
        high = leads and plan_file.highest_risk(ctx.plan) == "high"
        wanted = levels.effort_for(name, high, row, caps.get("roleEfforts"))
    if wanted is None:
        return None
    highest = highest_effort(ctx)
    return keeping(level, row, levels.capped(wanted, highest), highest)


def effort_judged(ctx):
    """Whether a call's effort can be judged: not where the host forces one on every agent, nor where the call names
    none and the host doesn't name the session's model (an older host may not take an effort on a call)."""
    return not hosts.current().forced_effort() and bool(ctx.event.started_effort or ctx.event.model)


def wrong_effort(ctx, name, wanted=None, fallback=None):
    """The finding when a call gives an agent another effort than the one wanted, one above the project's highest, or
    none. With none, what the agent runs at depends on settings a hook can't all see (the session's effort, one saved
    for the model, one set for all subagents), so the call has to name it, as it has to name the model. An
    administrator's highest is held by the host itself. fallback: what to ask for where nothing is wanted but a highest
    is set."""
    given = ctx.event.started_effort
    if not effort_judged(ctx) or (given and given not in levels.EFFORTS):   # one that is none is the host's to refuse
        return None
    highest = (ctx.profile.get("caps") or {}).get("effort")
    if given and not wanted and levels.capped(given, highest) == given:
        return None
    wanted = wanted or fallback or highest
    if wanted is None or (given and levels.capped(given, hosts.current().policy()["effort"]) == wanted):
        return None
    started = f"it is started at {given}" if given else "the call names no effort"
    allowed = given and levels.capped(given, highest) == given
    return {"finding": f"the {name} runs at effort {wanted}, but {started}.",
            "fix": f"start it with effort {wanted}{', or give it another effort in the plan' if allowed else ''}"}


@check()
def agent_level(ctx):
    """An agent is started on the model of its planned level, at its effort. A role with several rows in the plan's team
    may be started as any of them; one on a level no Models row describes can't be judged, nor then can the role."""
    name, models = role(ctx), ctx.profile.get("models") or {}
    rows = [t for t in (ctx.plan or {}).get("team", []) if base_role(t.get("role")) == name]
    if not rows or not all(isinstance(t.get("level"), str) and isinstance(models.get(t["level"]), dict) for t in rows):
        return None
    def own_or_highest(member):
        """(the effort of its own, what to ask for when it has none but the project sets a highest)"""
        highest = (ctx.profile.get("caps") or {}).get("effort")
        at = member["level"]
        return own_effort(ctx, name, member, rows), highest and keeping(at, models[at], highest, highest_effort(ctx))

    level = rows[0]["level"]
    value = next((v.lower() for v in (models[level].get("start"), models[level].get("model"))
                  if isinstance(v, str) and v), "the level's own")
    given = ctx.event.started_model
    asked = None if hosts.current().forced_effort() else ctx.event.started_effort   # forced: the call's has no effect
    # The whole start, so that following it once is enough.
    effort = next(filter(None, own_or_highest(rows[0])), None)
    start = f"start it with model {value}"
    if effort and effort_judged(ctx):
        start += f" and effort {effort}"
    elif levels.moved(level, models[level], asked) != level:
        start += " and no effort of its own"
    if not isinstance(given, str) or not given:
        return {"finding": f"the {name} is planned on level {level}, but the call names no model.", "fix": start}
    findings, named = [], levels.named(models, given)
    for member in rows:
        for at in named:
            if levels.moved(at, models[at], asked) != member["level"]:
                continue
            # On another level's model, the effort asked is what lifts it to this one: only the highest allowed holds.
            own = at == member["level"]
            found = wrong_effort(ctx, name, *(own_or_highest(member) if own else ()))
            if found is None:
                return None
            findings.append(found if own else {**found, "fix": start})
    if findings:
        return findings[0]
    if any(m["level"] in named for m in rows):   # the right model, at an effort that moves it
        return {"finding": f"the {name} is planned on level {level}, but at effort {asked} {given.lower()} is another "
                           "level.", "fix": f"{start}, or ask the work owner to change its level in the plan"}
    return {"finding": f"the {name} is planned on level {level} ({value}), but it is started on {given.lower()}.",
            "fix": f"{start}, or ask the work owner to change its level in the plan"}


@check()
def brief_6w1h(ctx):
    if role(ctx) == reading.ROLE:
        return None   # its brief is written by a script (reading_brief)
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


@check(fail_closed=True, override=False)
def reading_brief(ctx):
    """The reader of the work owner's answer gets the brief that reading.py writes from his own message, to the letter:
    nothing the session adds can lead it. It is started once for a message."""
    if role(ctx) != reading.ROLE:
        return None
    if ctx.event.started_role != reading.AGENT:
        return {"finding": f"{ctx.event.started_role} is not the plugin's own reader.", "fix": f"start {reading.AGENT}"}
    fix = "print the brief with plan_file.py reading --file <plan file>, and pass it whole and unchanged"
    why = reading.why_not(ctx.plan, ctx.state, ctx.defaults.get("readyChecks", []))
    if why:
        return {"finding": f"{why}.", "fix": "ask the work owner in one short question"}
    models = ctx.profile.get("models") or {}
    if isinstance(models.get(reading.LEVEL), dict) and \
            reading.LEVEL not in levels.named(models, str(ctx.event.started_model or "")):
        row = models[reading.LEVEL]
        return {"finding": f"the reader runs on level {reading.LEVEL}.",
                "fix": f"start it with model {row.get('start') or row.get('model')}"}
    if brief(ctx).strip() != reading.brief(ctx.plan, ctx.state).strip():
        return {"finding": "the reader's brief is not the one made from the work owner's message.", "fix": fix}

    def begin():
        last = ctx.state["lastWords"]
        last["read"] = True
        ctx.state["readers"]["open"] = True
        ctx.state["reading"] = {"plan": last["plan"], "prompt": last["prompt"], "words": reading.digest(last["text"])}
    ctx.after_allow.append(begin)
    return None
