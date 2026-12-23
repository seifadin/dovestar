"""Checks of the turn-failed stage: when an error of the host's service ends a turn (StopFailure)."""
import limits

from checks import check


@check()
def record_usage_limit(ctx):
    """When the plan's usage limit ended the turn, what was used in the window before it: the only sign of the limit a
    host gives a plugin (decision 0033)."""
    if ctx.event.limited and (ctx.profile.get("caps") or {}).get("learned") is not False:
        limits.note_hit(ctx.event.transcript, ctx.profile.get("models") or {}, ctx.defaults)
