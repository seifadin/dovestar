"""Dovestar awake: whether the guards run in this chat (decision 0051).

Installing Dovestar changes nothing by itself: a chat is quiet until Dovestar is asked for, and from then on the guards
run in it to its end. What asks for it:

  - Claude starts its plan, run or handoff skill, one of its agents, or writes a plan; or the user types one of those
    skills as a command;
  - a call names the folder of a project's overrides file, which says how strict the guards are;
  - the user says "guards on", which holds for the project from then on;
  - the user answers yes to the one question Dovestar asks by itself, at the first call of a quiet chat that a guard
    would have stopped: an edit of the project, or a push. A no is kept for the project too, and is said at the start of
    each chat there (OFF);
  - always: a project with an overrides file, and an environment with DOVESTAR_GUARDS=always.

A quiet chat stops nothing else, says nothing and keeps only what a later start needs. The guards' own records are
protected in every chat (ALWAYS), or a quiet one could write the plan, the yes or the choice another one goes by. What
can't be told counts as on.
"""
import contextlib
import hashlib
import json
import os
import re
import unicodedata

import approval
import profile_snapshot
from guard_context import MAIN
from hook_support import data_folder, locked, read_json, write_json
from hosts.port import AGENT, SHELL, WRITE

OFFER = "guards_offer"   # the question's name, beside the checks' in state["pending"]
QUESTION = ("🔴 Turn on Dovestar's guards here? They hold edits until you approve a plan, and leave pushes to you. "
            "(y/N)\nShow the user this question exactly as written and stop; the user's next message decides. "
            "Only the user can answer it. (Where nobody is there to answer, as in a scheduled run, make this very call "
            "again: it then goes on.)")
UNANSWERED = ("Dovestar: this call came again with its question unanswered, so it goes on and the question is "
              "withdrawn: don't show it. If the user is there, tell him that `guards on`, sent alone, turns them on.")
OFF = "⚠️ Dovestar's guards are off: edits & pushes unapproved. To turn on, say \"guards on\"."
SAID = ("guards on",)
ALWAYS = ("guard_data_protected", "guard_data_protected_shell", "record_yes_no")
# Which guards would have stopped a call: the first one that does is the moment to ask.
MOMENTS = {"write": ("ready_gate",), "shell": ("release_guard", "ready_gate_shell")}
SKILLS = {f"dovestar:{name}" for name in ("plan", "run", "handoff")}
# The folder of a project's overrides file, wherever the call names it: one at home rules every project below it. Only a
# name that goes on after it, such as a host's, is another one.
OVERRIDES = re.compile(r"\.dovestar(?![\w.-])", re.IGNORECASE)
# The reasons that start the guards in the middle of a chat, also where no start hook was seen: nothing was said or done
# for them before.
WOKEN = ("a skill", "an agent", "a plan being written", "the overrides file's name", "a command", "the user's word",
         "a plan file that can't be read", "a state file that can't be read")
CALLS_KEPT = 200   # calls stopped with the question, each known again when it comes back
AROUND = " \"'`*\u201c\u201d\u2018\u2019\u00ab\u00bb"   # what a copied line can bring around it: quotes, bold
TYPED = re.compile(r"\s*/dovestar:(?:plan|run|handoff)(?![\w-])")
WRITES_PLAN = re.compile(r"plan_file\.py[\"']?\s+write\b")
ON_HERE = "Dovestar: its guards are on in this project from now on, as the user asked."


def choices_path():
    return os.path.join(data_folder(), "choices.json")


def place(ctx):
    """The project a choice is kept for: its repository's folder, so that a chat started in a folder of it finds the
    choice, or the project's own folder where there is none."""
    folder = start = os.path.realpath(ctx.project_dir)
    while not os.path.exists(os.path.join(folder, ".git")):
        if folder == os.path.dirname(folder):
            return start
        folder = os.path.dirname(folder)
    return folder


def kept_choices():
    """{project: "on" or "off"}; TypeError when the file holds something else."""
    found = read_json(choices_path(), {})
    found = found.get("projects", {}) if isinstance(found, dict) else None
    if not isinstance(found, dict):
        raise TypeError(choices_path())
    return found


def choice(ctx):
    """What the user chose for this project: "on", "off", or None. A file that can't be read raises: the caller then
    counts the guards as on."""
    if "choice" not in ctx.cache:
        ctx.cache["choice"] = kept_choices().get(place(ctx))
    return ctx.cache["choice"]


def choose(ctx, value):
    """Keep the user's choice for the project; what is said when it can't be kept."""
    ctx.cache["choice"] = value
    try:
        with locked(choices_path()):
            try:
                kept = kept_choices()
            except (ValueError, TypeError):   # a damaged file: his answer starts a new one
                kept = {}
            write_json(choices_path(), {"version": 1, "projects": {**kept, place(ctx): value}})
    except OSError as error:
        return f" It could not be kept for later chats ({error.__class__.__name__})."
    return ""


def asked_by(event):
    """What in this call asks for Dovestar, or None."""
    if str(event.started_skill or "").strip().lstrip("/") in SKILLS:
        return "a skill"
    if event.kind == AGENT and str(event.started_role or "").startswith("dovestar:"):
        return "an agent"
    command = str(event.command or "") if event.kind == SHELL else ""
    if WRITES_PLAN.search(command):
        return "a plan being written"
    # It says how strict the guards are, so it isn't written before they run; a call that only reads it counts too.
    if OVERRIDES.search(command) or (event.kind == WRITE and OVERRIDES.search(str(event.written_path or ""))):
        return "the overrides file's name"
    return None


def why(ctx):
    """Why the guards run in this chat, or None when it is quiet."""
    if ctx.state["guards"]:
        return ctx.state["guards"]
    if ctx.state["quiet"].get("unread"):   # set as the files are read (guard_engine.py)
        return ctx.state["quiet"]["unread"]
    if ctx.plan:
        return "a plan"
    if os.environ.get("DOVESTAR_GUARDS", "").strip().lower() == "always":
        return "the environment"
    if profile_snapshot.disk_path(ctx.cwd):
        return "the overrides file"
    return asked_by(ctx.event) or ("the user's choice" if choice(ctx) == "on" else None)


def mark(ctx):
    """Leave a sign in the data folder that the guards were once asked for on this computer: guard.sh looks for it where
    python3 can't run."""
    with contextlib.suppress(OSError):
        os.makedirs(ctx.data_dir, exist_ok=True)
        with open(os.path.join(ctx.data_dir, "asked-for"), "a", encoding="utf-8"):
            pass


def came_back(ctx, kept):
    """Whether this very call of the same caller was already stopped, and keep it for the next time. Another edit of the
    same file is another call; the words a command is described with are no part of it."""
    given = ctx.event.raw_input
    given = {k: v for k, v in given.items() if k != "description"} if isinstance(given, dict) else given
    said = json.dumps([ctx.agent_id or MAIN, ctx.event.tool, ctx.cwd, given], sort_keys=True, default=str)
    call = hashlib.sha256(said.encode(errors="replace")).hexdigest()
    calls = ctx.state["quiet"].setdefault(kept, [])
    if call in calls:
        return True
    ctx.state["quiet"][kept] = [*calls, call][-CALLS_KEPT:]
    return False


def withdraw(ctx):
    """Take the question back: it was overtaken, and a later yes or no answers something else."""
    if (ctx.state["pending"] or {}).get("check") == OFFER:
        ctx.state["pending"] = None


def plain(words):
    """A short answer as it is judged here: in small letters, with single spaces, without quotes around it, the marks
    of a text's direction or an Arabic word's vowel signs."""
    words = "".join(c for c in words if unicodedata.category(c) not in ("Cf", "Mn"))
    return " ".join(words.casefold().split()).strip(AROUND + ".!")


def hear(ctx, words):
    """What the user's own message does to the guards: a note for Claude, or None. words: the message without the
    app's notes. A yes or a no here may be in any letters and in quotes: a missed one would leave the guards off."""
    def says(kind):
        return approval.bare(plain(words), [plain(w) for w in ctx.defaults.get(kind, [])], courtesy)

    courtesy = ctx.defaults.get("courtesyWords", [])
    offered = (ctx.state["pending"] or {}).get("check") == OFFER
    withdraw(ctx)
    if TYPED.match(words):
        ctx.state["guards"] = "a command"
        return None
    if approval.bare(plain(words), SAID, courtesy) or (offered and says("yes")):
        ctx.state["guards"] = "the user's word"
        return ON_HERE + choose(ctx, "on")
    if not offered:
        return None
    if says("no"):
        return ("Dovestar: the user keeps its guards off in this project, so nothing waits for a plan and it won't ask "
                f"again.{choose(ctx, 'off')} Go on with the work. Open your reply with this line, exactly as written:\n"
                f"{OFF}")
    return ("Dovestar: the user's message is no plain yes or no to its question, so its guards stay off for now and it "
            "won't ask again in this chat. If the message reads as a yes to them, ask him to send `guards on`, alone; "
            f"else follow the message. Open your reply with this line, exactly as written:\n{OFF}")


def offer(ctx, finds):
    """(the question or None, a note or None), at the first call of a quiet chat that a guard would have stopped. Until
    it is answered, each other such call is stopped with it too (several can come at once). One that comes again goes
    on; when it is the main session's, the question is over: where nobody is there to answer, the work isn't held for
    good. A subagent's takes nothing back, since the user may be reading the question. finds(name): whether that guard
    has a finding on this call."""
    quiet, waiting = ctx.state["quiet"], (ctx.state["pending"] or {}).get("check")
    over = quiet.get("over") or choice(ctx) == "off" or (quiet.get("asked") and not waiting)
    if over or not any(finds(name) for name in MOMENTS.get(ctx.stage, ())):
        return None, None
    if waiting not in (None, OFFER):   # one question at a time
        return None if came_back(ctx, "held") else (
            f"Dovestar: a question about {waiting} is already waiting for the user, so this call waits too. Show him "
            "that question, and try this call again after the answer."), None
    if came_back(ctx, "asked"):
        if ctx.agent_id:
            return None, None
        quiet["over"] = True
        withdraw(ctx)
        return None, UNANSWERED
    if not waiting:
        ctx.state["pending"] = {"check": OFFER, "key": OFFER, "message": "whether to turn the guards on", "holds": None,
                                "call": ctx.event.call_id, "what": ctx.what()}
    return QUESTION, None


def quiet_start(ctx, host):
    """At the start of a quiet chat: keep where the host reads its commands' variables, so that pushes can be turned
    off once the guards start (only a start hook is told the file); and what to show, where the user chose off."""
    ctx.state["quiet"]["started"] = True
    path = host.variables_file()
    if path:
        ctx.state["quiet"].update(variablesFile=path, process=host.process())
    if choice(ctx) != "off" or ctx.event.source == "compact":
        return None
    return OFF


def variables_file(ctx, host):
    """The file whose lines the host runs before each command: as this hook is told, else as a quiet start kept it, when
    the same run of the host still goes on."""
    kept = ctx.state["quiet"]
    return host.variables_file() or (kept.get("variablesFile") if kept.get("process") == host.process() else None)
