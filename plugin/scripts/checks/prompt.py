"""Checks of the prompt stage: run when the user sends a message (UserPromptSubmit)."""
import os
import re

import approval
import guard_state
import plan_file
from guard_context import words_in
from hook_support import record_error
from open_points import folder, open_points, path_for
from prompt_reminder import reminder

from checks import check


@check()
def working_reminder(ctx):
    where, still_open, plan_path, state_path = "", [], None, None
    if ctx.session:
        where = path_for(ctx.session)
        plan_path, state_path = plan_file.path_for(ctx.session), guard_state.path_for(ctx.session)
        try:
            os.makedirs(folder(), exist_ok=True)
            still_open = open_points(ctx.session)
        except OSError:
            record_error("guard prompt")   # the reminder still goes out, without the open points
    return {"note": reminder(where, still_open, plan_path, state_path)}


def normal(text):
    return text.replace("\u2019", "'").strip()


def prompt_text(ctx):
    return ctx.event.prompt or ""


# A note the app attaches to the work owner's message (its time zone, say), one whole block from its opening tag
# (attributes allowed) to its closing tag. It is the app's, not his words, so a bare yes is judged without it; an
# unclosed tag is left in.
APP_NOTE = re.compile(r"<system-reminder(?:\s[^>]*)?>.*?</system-reminder\s*>", re.DOTALL)


def own_words(ctx):
    """The work owner's own words: the message without the notes the app attaches. Only answers (yes, no) are
    judged on them; whether the message is a notification is judged on the whole text."""
    return APP_NOTE.sub("", prompt_text(ctx))


def is_notification(ctx):
    """Whether the message is a background notification, not the work owner's own (a marker from defaults'
    notificationMarkers at the start of any of its lines: a hand-back can put the agent's whole report before its
    marker, while a marker quoted inside one of the work owner's lines leaves the message his): it answers, clears
    and expires nothing."""
    lines = [line.lstrip() for line in prompt_text(ctx).splitlines()]
    return any(line.startswith(marker) for line in lines for marker in ctx.defaults.get("notificationMarkers", []))


def is_yes(ctx):
    """A bare yes (an entry of defaults "yes"), alone or with only courtesy words (defaults "courtesyWords", any
    case) and plain punctuation around it: "yes please", "y, thanks!" (approval.bare). Anything else, a second yes
    included, is not a yes."""
    return approval.bare(normal(own_words(ctx)), ctx.defaults.get("yes", []), ctx.defaults.get("courtesyWords", []))


def is_go_ahead(ctx):
    """A bare go-ahead word (defaults "goAhead"), by the same rule as a yes: it confirms a plan, never a y/N
    question."""
    return approval.bare(normal(own_words(ctx)), ctx.defaults.get("goAhead", []), ctx.defaults.get("courtesyWords", []))


def open_lines(ctx):
    """The chat's open points, or None when the list can't be read (then nothing is approved ahead)."""
    try:
        return open_points(ctx.session) if ctx.session else []
    except OSError:
        return None


@check()
def record_confirmation(ctx):
    """The work owner's own message confirms a planned plan: a bare yes (an entry of defaults "yes", with at most
    courtesy words; see is_yes) or a bare go-ahead word (defaults "goAhead", approval.bare) when no question is
    pending, or when the pending question is the ready gate's (that yes answers it by confirming the plan, and drops
    it); or, where the data lists any, a message with a confirmation word and none of the negations (none by
    default). A background notification never confirms. Besides this, only the ready gates confirm, by the approval
    he gave ahead (approval.confirm_ahead, decision 0029)."""
    plan = ctx.plan
    if not plan or plan.get("state") != "planned" or is_notification(ctx):
        return None
    text = normal(own_words(ctx))
    settings = ctx.defaults.get("confirmation", {})
    pending = ctx.state.get("pending")
    asked_ready = not pending or pending.get("check") in ctx.defaults.get("readyChecks", [])
    worded = words_in(text, settings.get("words", [])) and not words_in(text, settings.get("negations", []))
    if not (((is_yes(ctx) or is_go_ahead(ctx)) and asked_ready) or worded):
        return None
    # An unreadable list is taken as empty: any point open later then counts as new, so nothing starts unasked.
    ahead = approval.confirm(ctx, ctx.event.prompt_id, open_lines(ctx) or ())
    if asked_ready:
        ctx.state["pending"] = None
    if ahead:
        return {"note": "Dovestar: the plan is recorded as confirmed by the work owner's message, and with it the work "
                        f"it approves ahead: {approval.describe(ahead)}. Each starts with no question if it follows "
                        "this delivered work, asks nothing and stays within those limits."}
    return {"note": "Dovestar: the plan is recorded as confirmed by the work owner's message."}


def opened(ctx, pending):
    """Open what a yes to the pending question covers, and say it."""
    holds = pending.get("holds") or {}
    if "plan" in holds and holds["plan"] != plan_file.identity(ctx.plan):
        return (f"answered yes to the question about {pending.get('check')}, but the plan was written again since, so "
                "the yes opens nothing: a guard that still applies asks again.")
    if holds.get("budget"):
        ctx.state["pastTop"] = {"plan": holds["plan"]}
        return "agreed to go past the top for the rest of this plan: agent runs, check runs and rounds."
    ctx.state["passes"].append({"check": pending.get("check"), "key": pending.get("key"), **holds})
    if holds.get("tool"):
        return ("agreed to this hand-over: calls of the same tool go through until his next message, unless another "
                "point is opened.")
    return f"answered yes to the question about {pending.get('check')}: the next matching call goes through once."


@check()
def record_yes_no(ctx):
    """The answer to the 🔴 question, from the work owner's own message (a notification is not one: it changes
    nothing). A yes (an entry of defaults "yes") turns the pending question into a pass for its next matching
    call, or for what the question says it covers (`holds`: the plan's whole budget, or the rest of a hand-over;
    decision 0034); anything else, a bare no included, clears it (decision 9: anything else means no). Passes
    expire at the work owner's next message."""
    if is_notification(ctx):
        return None
    ctx.state["passes"] = []
    withdrawn = None
    if ctx.state.get("approvedAhead") and approval.bare(normal(own_words(ctx)), ctx.defaults.get("no", []),
                                                         ctx.defaults.get("courtesyWords", [])):
        ctx.state["approvedAhead"] = []   # his bare no takes back what he approved ahead (decision 0029)
        withdrawn = {"note": "Dovestar: the user's no takes back the work approved ahead: the next plan waits for "
                             "his yes."}
    pending = ctx.state.get("pending")
    if not pending:
        return withdrawn
    ctx.state["pending"] = None
    if is_yes(ctx):
        return {"note": f"Dovestar: the user {opened(ctx, pending)}"}
    said = "no" if normal(own_words(ctx)) in ctx.defaults.get("no", []) else "something other than yes"
    return {"note": f"Dovestar: the user answered {said} to the question about {pending['check']}, which counts as no: "
                    "it is cleared and the action stays blocked."}
