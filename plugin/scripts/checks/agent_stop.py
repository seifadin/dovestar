"""Checks of the agent-stop stage: when a subagent stops (SubagentStop)."""
import guard_state
from hook_support import base_role

from checks import check


@check()
def record_review_done(ctx):
    """A reviewer (or auditor) agent that stops has finished its review: reviewedAt is set then, which is the only
    moment that holds for a background agent too. The same stop notes a comparison agent's end (comparedAt)."""
    role = base_role(ctx.event.get("agent_type") or (ctx.state["agents"].get(ctx.agent_id) or {}).get("role"))
    if not role:
        if ctx.first_use("agent_type at stop", False):
            return ctx.warn_only("the subagent's stop names no agent_type and no linked role, so its review (if it "
                                 "was one) was not recorded.")
        return None
    guard_state.note_finished(ctx.state, role, ctx.defaults)
    return None
