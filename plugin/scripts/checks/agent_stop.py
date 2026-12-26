"""Checks of the agent-stop stage: when a subagent stops (SubagentStop)."""
import guard_state
import hosts
import limits
import reading
from hook_support import base_role

from checks import check


def note_ended(ctx):
    """Where a start doesn't give its agent's id: an agent that ends is linked to the start that waited for it, or, when
    it can't be told from others, kept as unknown for good, since it may be given more work and end again."""
    if ctx.event.names_agents or not ctx.agent_id or ctx.agent_link() is not None:
        return
    ctx.state["agents"][ctx.agent_id] = {}
    ctx.state["endedUnknown"][ctx.agent_id] = base_role(ctx.event.agent_role)
    guard_state.settle_ended(ctx.state)


@check()
def record_review_done(ctx):
    """A reviewer (or auditor) agent that stops has finished its review: reviewedAt is set then, which is the only
    moment that holds for a background agent too. The same stop notes a comparison agent's end (comparedAt)."""
    note_ended(ctx)
    role = base_role(ctx.event.agent_role or (ctx.agent_link() or {}).get("role"))
    if not role:
        if ctx.first_use("agent_type at stop", False):
            return ctx.warn_only("the subagent's stop names no agent_type and no linked role, so its review (if it "
                                 "was one) was not recorded.")
        return None
    if role == reading.ROLE:   # with or without a verdict, its reading is over, and it is never heard again
        ctx.state["reading"] = {}
        ctx.state["readers"] = {"open": False, "ended": [*ctx.state["readers"].get("ended", []), ctx.agent_id]}
        return None
    guard_state.note_finished(ctx.state, role, ctx.defaults)
    return None


def learns(ctx):
    """Whether this stop is one to learn from: the host names the agent's transcript, and learning is not off."""
    return bool(ctx.event.agent_transcript) and (ctx.profile.get("caps") or {}).get("learned") is not False


def prefetch(ctx):
    """Before the lock: the agent's transcript, which may be long."""
    if learns(ctx):
        ctx.cache["agentUsage"] = hosts.current().usage(ctx.event.agent_transcript, 0, True)


@check()
def record_agent_usage(ctx):
    """What the subagent that stops used, from its own transcript: the tokens and list price of a run of its level
    (decision 0033)."""
    if learns(ctx) and ctx.cache.get("agentUsage"):
        role = base_role(ctx.event.agent_role or (ctx.agent_link() or {}).get("role"))
        limits.note_run(ctx.agent_id, ctx.cache["agentUsage"], ctx.profile.get("models") or {},
                        {"role": role, "effort": ctx.event.effort}, ctx.defaults)
