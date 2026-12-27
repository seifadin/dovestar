"""Checks of the tool-batch stage: after every call of a batch has run, before the model goes on (PostToolBatch). What
a command did shows here whatever its text said, and this stage can stop the work: it asks nothing (stages.json: asks),
so a guard set to block stops the turn with its reason, and the work owner's next message goes on from there."""
import hosts
import plan_file
import reading
from guard_context import MAIN
from hook_support import now
from shell_commands import Unreadable, command_word, simple_commands

from checks import check
from checks.prompt import is_go_ahead, is_worded, is_yes, own_words
from checks.shell import IN_FOLDER, may_not_write, reads_only

RECORD_LAG = 15   # seconds: the host writes its record beside the work, so a line can come a little late
SHOWN = 3
EDIT_LANDS = 10   # seconds
READY = ("ready_gate", "ready_gate_shell")


def kept(ctx):
    """{key: the project's tree at this caller's first command in a folder since the work owner's last message}."""
    who = ctx.agent_id or MAIN
    return {key: tree for key, tree in ctx.state["trees"].items() if key == who or key.startswith(who + IN_FOLDER)}


def tree_there(ctx, old):
    """The tree now, of the folder the kept one is of: the chat may have moved to another project meanwhile."""
    here, ctx.project_dir = ctx.project_dir, old.get("folder") or ctx.project_dir
    listed = {name: ctx.cache.pop(name) for name in ("files", "files_truncated") if name in ctx.cache}
    try:
        return ctx.tree_state()
    finally:
        ctx.project_dir = here
        for name in ("files", "files_truncated"):   # the list of that folder's files, not of this one's
            ctx.cache.pop(name, None)
        ctx.cache.update(listed)


def clones(command, cwd):
    """Whether a line clones a repository: others' work brought in, which no yes is needed for."""
    try:
        return any(command_word(words)[0] == "git" and "clone" in words for words in simple_commands(command, cwd))
    except Unreadable:
        return False


def explained(ctx, old):
    """Whether something else accounts for a changed tree: a clone, a write the work owner let through, or, for a role
    that only reads, another caller's edit since."""
    calls = ctx.event.calls
    if any(isinstance(c.command, str) and clones(c.command, ctx.cwd) for c in calls):
        return True
    ids = {c.call_id for c in calls}
    if any(p.get("check") in READY and p.get("call") in ids for p in ctx.state["spent"]):
        return True
    # an edit is noted before it is written, so one just before the tree was read may land after it
    return bool(ctx.agent_id) and (ctx.state.get("lastEditAt") or 0) >= old.get("at", 0) - EDIT_LANDS


@check()
def change_before_yes(ctx):
    """The project's files changed while the plan had no yes, or while a role that only reads was at work, whatever
    made the change: a program's own code, a tool of another server, a command the write gate can't read. It compares
    the working tree with the one before the caller's first command since the work owner's last message, so it doesn't
    see a change made in a turn that ran no command, one in ignored files, one undone in the same batch, or any in a
    tree too large or slow to read in time. A new commit checked out or pulled is not a change of the files, and one
    made beside it is not told apart. It can't tell who changed a file: an edit the work owner makes himself meanwhile,
    or another agent's command, is reported too, and the message says so."""
    if not may_not_write(ctx):
        for key in kept(ctx):   # what changes from here on is approved
            del ctx.state["trees"][key]
        return None
    found = [changed_in(ctx, key, old) for key, old in kept(ctx).items()]
    return next(filter(None, found), None)


def changed_in(ctx, key, old):
    """The finding for one folder, or None."""
    if old.get("files") is None:   # a tree that could not be read
        return None
    after = ctx.cache.get("treesAfter") or {}
    new = after[key] if key in after else tree_there(ctx, old)
    if new is None:
        return None
    start = old.get("start") or old["files"]
    ctx.state["trees"][key] = {**new, "at": now(), "start": start, "folder": old.get("folder")}
    if new["head"] != old.get("head") or new["files"] in (old["files"], start) or explained(ctx, old):   # start: undone
        return None
    was = old.get("named") or {}
    changed = sorted(p for p in {*was, *new["named"]} if was.get(p) != new["named"].get(p))
    named = ", ".join(changed[:SHOWN]) + (" and more" if len(changed) > SHOWN else "") or "files of the project"
    role = reads_only(ctx)
    why = f"the {role} may only read" if role else "the plan has no yes yet"
    return {"finding": f"{named} changed while {why}.",
            "fix": "say what changed it, and undo it or ask for the yes; when the work owner or another agent changed "
                   "it meanwhile, say so and go on"}


def recorded(ctx):
    """[(what the yes was for, the id of the message it came with, when, its entry, the readings that make it one)]"""
    def waits(entry):
        return not entry.get("seen") and not entry.get("doubted")
    found = []
    plan = ctx.plan or {}
    given = plan.get("confirmedBy")
    if not isinstance(given, dict) and plan_file.is_confirmed(plan):
        given = plan["confirmedBy"] = {}   # confirmed by nothing: looked for all the same
    if isinstance(given, dict) and plan_file.is_confirmed(plan) and waits(given) and not given.get("approvedAhead"):
        found.append(("the plan", given.get("promptId"), ctx.state.get("confirmedAt"), given,
                      (is_yes, is_go_ahead, is_worded)))
    found += [(f"the question about {p.get('check')}", p.get("prompt"), p.get("at"), p, (is_yes,))
              for p in (*ctx.state["passes"], *ctx.state["spent"]) if waits(p)]
    return found


@check()
def yes_on_record(ctx):
    """Each yes the guards recorded stands in the chat's own record, which the host writes and no hook does: a message
    with that id exists and says yes, and the record holds as many answers under the id as were taken (an old id used
    again is one too many). An id the record holds without any text is taken as it is: there is nothing to compare. A
    yes made by running the hook by hand has none. Where the host gives no record, or one without message ids, nothing
    can be compared: that is said once. A yes is looked up at each batch until it is found; it is doubted when a second
    look misses it."""
    for what, prompt, at, entry, readings in recorded(ctx):
        texts = hosts.current().typed(ctx.state.get("transcript"), prompt)
        if texts is False:
            return ctx.warn_only("this host keeps no chat record the guards can read, so a recorded yes can't be "
                                 "compared with the message it came from.") \
                if ctx.first_use("chat record", None) else None
        read = entry.get("reading")   # judged by a reader: the very words it read must stand in the record
        answers = [t for t in texts or [] if (reading.digest(own_words(ctx, t).strip()) == read if read else
                                              is_yes(ctx, t) or is_go_ahead(ctx, t) or is_worded(ctx, t))]
        enough = texts == [] or (len(answers) >= (entry.get("number") or 1)   # []: the id, with no text the host shows
                                 and any(read or reads(ctx, t) for t in answers for reads in readings))
        if not enough and (now() - (at or 0) < RECORD_LAG or not entry.get("missed")):
            entry["missed"] = True   # looked for once more: the host may write it only when the batch is over
            ctx.plan_dirty = ctx.plan_dirty or what == "the plan"
            continue
        if enough:
            entry["seen"] = True
            ctx.plan_dirty = ctx.plan_dirty or what == "the plan"
            continue
        if ctx.mode == "deny":   # stopped: the yes counts for nothing until he gives it
            withdraw(ctx, what, entry)
        entry["doubted"] = True   # said once
        ctx.plan_dirty = ctx.plan_dirty or what == "the plan"
        said = "is not in the chat's record" if texts is None else "has no message of its own in the chat's record"
        return {"finding": f"the yes recorded for {what} {said}, so the work owner did not give it.",
                "fix": "stop, tell the work owner, and ask him again"}
    return None


def withdraw(ctx, what, entry):
    if what == "the plan":
        ctx.plan.update(state="planned", confirmedBy=None)
        ctx.plan_dirty = True
    for key in ("passes", "spent"):
        ctx.state[key] = [p for p in ctx.state[key] if p is not entry]


def prefetch(ctx):
    """Before the lock: the project's tree as the batch left it, where a change of it would be a finding."""
    if may_not_write(ctx):
        ctx.cache["treesAfter"] = {key: tree_there(ctx, old) for key, old in kept(ctx).items() if old.get("files")}
