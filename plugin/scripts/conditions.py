"""Dovestar conditions: the gates run the rule itself (decision 0045).

Each practice card holds its conditions once, as named lines of its Practice section, and names the check of each or
says that it is judgment. scripts/records.js writes them to guards.json. A gate (the ready gates, done_gate) holds no
condition of its own: it runs every one that names it, in the card's order, each by the evaluator registered here under
the card and the condition's name. So a condition added to the card is run, one taken off isn't, and a condition for a
gate without its evaluator, or the other way round, fails records.js before a commit. A gate that can't read its
conditions, or can't run one, stops the call.

An evaluator takes the guard context and returns None (the condition holds), {"note": text}, or {"finding", "fix"};
"deny": True marks a finding the work owner is never asked about.
"""
import approval
import guard_context
import plan_file
from checks.prompt import open_lines
from hook_support import base_role, read_json
from open_points import is_question, open_points, path_for

EVALUATORS = {}
SHOWN = 3   # questions or roles named in a finding


def condition(card, name):
    def register(fn):
        EVALUATORS[card, name] = fn
        return fn
    return register


def of(check):
    """The conditions that name a check, in the cards' order, or None when the list can't be read or holds none."""
    try:
        found = [c for c in read_json(guard_context.guards_path())["conditions"] if check in c["checks"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return found or None


def run(ctx, check):
    """What the conditions of a check say of this call: every one that isn't met, together, or a note, or None. Where
    one of them can be opened by nobody, no question is asked: the work owner's yes never carries a call past it."""
    given = of(check)
    if given is None:
        return {"finding": f"the conditions of {check} can't be read from guards.json, so nothing is known to be "
                           "met.",
                "fix": "reinstall the plugin", "deny": True}
    notes, unmet = [], []
    for one in given:
        evaluator = EVALUATORS.get((one["card"], one["name"]))
        if evaluator is None:
            unmet.append({"finding": f"card {one['card']} asks for {one['name']}, and this version can't check it.",
                          "fix": "reinstall the plugin", "deny": True})
            continue
        result = evaluator(ctx)
        if result and result.get("finding") and not result.get("warn_only"):
            unmet.append({**result, "finding": f"{result['finding']} (condition {one['name']})"})
        elif result:
            notes.append(result.get("note") or result["finding"])
    if unmet:
        first = next((r for r in unmet if r.get("deny")), unmet[0])
        rest = [r["finding"] for r in unmet if r is not first]
        return {**first, "finding": " ".join([first["finding"], *(f"Also: {said}" for said in rest)])}
    return {"note": " ".join(notes)} if notes else None


# ----- Ready

@condition("0014", "plan-confirmed")
def plan_confirmed(ctx):
    if plan_file.is_confirmed(ctx.plan):
        return None
    lines = open_lines(ctx) if ctx.plan and ctx.state.get("approvedAhead") else None
    note = approval.confirm_ahead(ctx, lines) if lines is not None else None
    if note:
        ctx.cache["approvedAheadNote"] = note   # the gate that asked says it (checks/write.py, ahead_note)
        return None
    if not ctx.plan:
        return {"finding": "there is no plan file for this chat, so nothing is confirmed.",
                "fix": "write the plan with the plan skill and ask the work owner to confirm it"}
    if ctx.plan.get("state") == "delivered":
        return {"finding": "the plan was delivered, so it confirms no new work (a small follow-up included).",
                "fix": "size the new work by the ladder, write its plan with the plan skill and ask the work owner "
                       "to confirm it"}
    ahead = ""
    if ctx.state.get("approvedAhead"):
        why = approval.unmet(ctx.plan, ctx.state, lines) if lines is not None else \
            ["the open-points list can't be read, so nothing is known to be settled"]
        ahead = f" It can't start on the approval given ahead: {'; '.join(why)}."
    return {"finding": f"the plan is not confirmed yet.{ahead}",
            "fix": "ask the work owner to confirm the plan, then try again"}


@condition("0014", "no-open-question")
def no_open_question(ctx):
    if not ctx.session:
        return None
    try:
        asked = [p for p in open_points(ctx.session) if is_question(p)]
    except OSError as error:
        return {"finding": f"the open-points list {path_for(ctx.session)} can't be read ({error.__class__.__name__}), "
                           "so nothing says its questions are answered.", "fix": "fix or remove the list first",
                "deny": True}
    if not asked:
        return None
    shown = "; ".join(p[:160] for p in asked[:SHOWN]) + ("; ..." if len(asked) > SHOWN else "")
    return {"finding": f"{len(asked)} question(s) are open in {path_for(ctx.session)}: {shown}.",
            "fix": "ask the work owner, and tick each once he has answered; a point that is work to do, not a "
                   "question, is written '- [ ] Task: ...', and one he put off '- [ ] Later: ...'", "deny": True}


def waiting_or_in_hand(ctx):
    """Whether there is a plan these conditions are about: with none, or a delivered one, plan-confirmed says it all."""
    return bool(ctx.plan) and ctx.plan.get("state") != "delivered"


@condition("0014", "sized")
def sized(ctx):
    if not waiting_or_in_hand(ctx):
        return None
    given, scored = (ctx.plan or {}).get("size"), plan_file.fit(ctx.plan) if ctx.plan else None
    if scored is None or given == scored or given not in plan_file.SIZES or \
            plan_file.SIZES.index(scored) <= plan_file.SIZES.index(given):
        return None
    return {"finding": f"the plan says size {given}, and its scores give {scored}.",
            "fix": f"write the plan again at size {scored} for the work owner's yes", "deny": True}


@condition("0014", "team-complete")
def team_complete(ctx):
    if not waiting_or_in_hand(ctx):
        return None
    missing = plan_file.team_problems(ctx.plan or {})
    if not missing:
        return None
    return {"finding": "; ".join(missing) + ".", "deny": True,
            "fix": "write the plan again with its whole team, for the work owner's yes"}


@condition("0014", "stays-in-size")
def stays_in_size(ctx):
    """Whether what this call writes keeps to the plan: the gate that knows the files leaves the question here."""
    judge = ctx.cache.get("staysInSize")
    return judge() if judge and plan_file.is_confirmed(ctx.plan) else None


# ----- Done

@condition("0014", "no-open-point")
def no_open_point(ctx):
    """The hand-over's own question, which the work owner's yes can answer (checks/delivery.py, points_open)."""
    judge = ctx.cache.get("pointsOpen")
    return judge() if judge else None


@condition("0014", "team-ran")
def team_ran(ctx):
    """At a hand-over of the plan in hand: every role of its team has an agent that finished. (One that was stopped
    counts as finished: the host says only that it ended.)"""
    if not (ctx.handover() and plan_file.in_work(ctx.plan)) or ctx.plan.get("state") == "delivered":
        return None
    roles = {base_role(t.get("role")) for t in plan_file.rows(ctx.plan.get("team")) if isinstance(t, dict)}
    if not plan_file.others_build(ctx.plan):
        roles.discard("developer")   # the main session builds every part
    waiting = sorted(r for r in roles if isinstance(r, str) and not ctx.state["finishedRoles"].get(r))
    if not waiting:
        return None
    return {"finding": f"the plan's team names {', '.join(waiting)}, and none of that role has finished.",
            "fix": "run each before handing over", "deny": True}
