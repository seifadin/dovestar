"""Checks of the prompt stage: run when the user sends a message (UserPromptSubmit)."""
import os
import re
import time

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
    return ctx.event.get("prompt") if isinstance(ctx.event.get("prompt"), str) else ""


# A note the app attaches to the work owner's message (its time zone, say), one whole block from its opening tag
# (attributes allowed) to its closing tag. It is the app's, not his words, so a bare yes is judged without it; an
# unclosed tag is left in.
APP_NOTE = re.compile(r"<system-reminder(?:\s[^>]*)?>.*?</system-reminder\s*>", re.DOTALL)
# What one plan counts (agent runs, check runs, rounds, passes, misses, the review's times, the hooks' timings): a
# plan that follows a delivered one starts them again.
PLAN_COUNTS = ("agentStarts", "agentRuns", "checkRuns", "roleRuns", "rehearsalRuns", "pastTop", "rounds", "passed",
               "passedFiles",
               "misses", "lastEditAt", "reviewedAt", "comparedAt", "timings")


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


POLITE_MARKS = ".,!…،؛ \t\n"   # what may sit around a yes; a question mark may not (a question is no yes)


def is_yes(ctx):
    """A bare yes (an entry of defaults "yes"), alone or with only courtesy words (defaults "courtesyWords", any
    case) and plain punctuation around it: "yes please", "y, thanks!". Anything else, a second yes included, is
    not a yes."""
    text = normal(own_words(ctx))
    for word in sorted(ctx.defaults.get("courtesyWords", []), key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", " ", text, flags=re.IGNORECASE)
    return text.strip(POLITE_MARKS) in ctx.defaults.get("yes", [])


@check()
def record_confirmation(ctx):
    """The work owner's own message confirms a planned plan: a bare yes (an entry of defaults "yes", with at most
    courtesy words; see is_yes) when no question is pending, or when the pending question is the ready gate's (that
    yes answers it by confirming the plan, and drops it); or, where the data lists any, a message with a
    confirmation word and none of the negations (none by default). A background notification never confirms.
    Nothing else sets "confirmed"."""
    plan = ctx.plan
    if not plan or plan.get("state") != "planned" or is_notification(ctx):
        return None
    text = normal(own_words(ctx))
    settings = ctx.defaults.get("confirmation", {})
    pending = ctx.state.get("pending")
    asked_ready = not pending or pending.get("check") in ctx.defaults.get("readyChecks", [])
    worded = words_in(text, settings.get("words", [])) and not words_in(text, settings.get("negations", []))
    if not ((is_yes(ctx) and asked_ready) or worded):
        return None
    plan_file.record_confirmation(plan, ctx.event.get("prompt_id"))
    if plan.pop("follows", None):   # new work, not a rewrite of work in hand: its own counts, once
        start = guard_state.fresh()
        ctx.state["previousPlan"] = {key: ctx.state.get(key, start[key]) for key in PLAN_COUNTS}
        for key in PLAN_COUNTS:
            ctx.state[key] = start[key]
        ctx.state["startedAt"] = None
    ctx.state["pastTop"] = {}   # a yes to go past the top was for the plan as it was; a confirmed rewrite starts again
    ctx.state["confirmedAt"] = time.time()
    ctx.state["startedAt"] = ctx.state.get("startedAt") or ctx.state["confirmedAt"]   # the sprint's first yes
    if asked_ready:
        ctx.state["pending"] = None
    ctx.plan_dirty = True
    return {"note": "Dovestar: the plan is recorded as confirmed by the work owner's message."}


@check()
def record_yes_no(ctx):
    """The answer to the 🔴 question, from the work owner's own message (a notification is not one: it changes
    nothing). A yes (an entry of defaults "yes") turns the pending question into a pass for its next matching
    call; anything else, a bare no included, clears it (decision 9: anything else means no). Passes expire at the
    work owner's next message."""
    if is_notification(ctx):
        return None
    ctx.state["passes"] = []
    pending = ctx.state.get("pending")
    if not pending:
        return None
    ctx.state["pending"] = None
    if is_yes(ctx):
        ctx.state["passes"].append({"check": pending["check"], "key": pending["key"]})
        return {"note": f"Dovestar: the user answered yes to the question about {pending['check']}: the next matching "
                        "call goes through once."}
    said = "no" if normal(own_words(ctx)) in ctx.defaults.get("no", []) else "something other than yes"
    return {"note": f"Dovestar: the user answered {said} to the question about {pending['check']}, which counts as no: "
                    "it is cleared and the action stays blocked."}
