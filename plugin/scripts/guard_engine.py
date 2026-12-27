"""Dovestar guard engine: the one place that runs the guards, for every stage (guard.sh <stage>).

For its stage it reads the hook's JSON on stdin, guards.json (generated from the practice cards'
Enforced-by lines), the chat's plan file and its state file, then runs the stage's checks in file order:

  - a guard runs when its card is Core, or the profile says it follows that card (nothing here names a
    card); a check that can't be overridden always runs, at block; the effective mode is the profile's Guard
    modes line, else deny for a check named in defaults' denyFromStart, the card's mode for one in
    blockFromStart, and warn for the others, whose cards say so (decision 0045); a check at warn reports its
    finding and never denies (a stage whose event can't deny is always warn);
  - the fail-closed checks run first in a stage;
  - a check at block that returns a finding denies the call with a 🔴 y/N question the user alone answers
    (the next message, read by the prompt stage): a yes lets the next matching call through once, or what the
    question says it covers (decision 0034); a check without an override denies plainly, unless its finding is
    one the user alone can judge ("ask": decision 0046); the first denial ends the stage;
  - an error inside a check is a warning (details in errors.log) and lets the call through, except in a
    fail-closed check at block, which denies; a missing guards.json falls back to the registered checks;
  - slow work (the audit, git, a fingerprint, the version of Claude Code) is done before the lock is
    taken, by the stage module's prefetch(ctx), and its results are handed to the checks in ctx.cache;
  - in a chat where nobody asked for Dovestar yet, only the guards of its own records run, and nothing is said or
    kept (awake.py, decision 0051); the first call a guard would have stopped asks the user once whether to turn
    them on;
  - the plan file and the state file are locked (each by its own lock, the one the command-line tools use)
    while the engine reads, judges and writes them; a lock or a file that can't be used is a warning
    and a fresh in-memory state, never a stop (only a fail-closed check at block stops a call);
  - the stage's time is added to the state, and the plan and state are written back.

Output: a denial goes to stderr with exit 2; notes and warnings go to the context (additionalContext for
tool events, plain text for the others) with exit 0. `guard_engine.py --registry` prints the registered
checks as JSON (the tests' cross-check against guards.json).
"""
import contextlib
import json
import os
import re
import sys
import time

import awake
import checks
import guard_context
import guard_state
import hosts
import plan_file
import pushes_off
import reading
from hook_support import base_role, locked, now, read_json, record_error

HERE = os.path.dirname(os.path.abspath(__file__))
HOST = hosts.current()   # the program that fires the hooks (decision 0030)
OWNER = re.compile(r"(?im)^[ \t>*_#-]*Owner:[ \t]*(\S+)")
QUESTION = ("🔴 {check}: {finding} {fix}Let this one through? (y/N)\n"
            "Show the user this question exactly as written and stop; the user's next message decides. "
            "Only the user can answer it.")


def stage_entries():
    """{stage name: its entry in stages.json}; empty when the file can't be read (the caller decides)."""
    try:
        return {s["name"]: s for s in read_json(os.path.join(HERE, "stages.json"), {}).get("stages", [])}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def guarded(fn, label):
    """Run fn: (value, None), or (None, a short account of the failure) with the details in errors.log. The
    engine's safety net: a failure here must never stop work, or let a fail-closed call through."""
    try:
        return fn(), None
    except Exception as error:   # last resort, on purpose (ruff.toml says why)
        log = record_error(label)
        return None, f"{error.__class__.__name__}" + (f"; details: {log}" if log else "")


def load_guards(stage, warnings):
    """The stage's guards from guards.json. A check that can't be overridden is always among them, even when
    the file leaves it out or can't be read: nothing but the file's own order can take it off."""
    here = checks.stage_module(stage)
    try:
        data = read_json(guard_context.guards_path())
        found = [g for g in data["guards"] if g["stage"] == stage]
    except (OSError, ValueError, KeyError, TypeError):
        warnings.append("guards.json can't be read, so every registered check of this stage runs at its default.")
        return [{"check": name, "card": None, "priority": "Core", "mode": "block" if e.fail_closed else "warn"}
                for name, e in checks.REGISTRY.items() if e.module == here]
    named = {g["check"] for g in found}
    for name, e in checks.REGISTRY.items():
        if e.module == here and not e.override and name not in named:
            found.append({"check": name, "card": None, "priority": "Core", "mode": "block"})
            warnings.append(f"guards.json does not list {name}, which can't be overridden, so it ran anyway.")
    return found


def effective_mode(ctx, guard, entry):
    """The mode a guard runs at (decisions 0024 and 0025, after Anthropic's advice against approval fatigue: set
    the boundaries up front and enforce them, ask rarely). "deny" stops the call with no question (Claude fixes it
    itself); "block" asks the human y/N; "warn" lets it through with the message. At a stage whose event can't
    deny: warn. A stage that can ask nothing (stages.json: asks false) denies where a line says block. A check that
    can't be overridden: deny. A Guard modes line, which the owner asked for, wins. With
    no line: deny for a check in defaults' denyFromStart (the boundaries), the card's mode for one in
    blockFromStart (the questions that are the owner's to answer), and warn for the others, whose cards say warn."""
    if not ctx.can_block:
        return "warn"
    if not entry.override:
        return "deny"
    chosen = (ctx.profile.get("guardModes") or {}).get(guard["check"], {}).get("mode")
    if chosen == "block" and not ctx.asks:
        return "deny"
    if chosen in ("block", "warn", "deny"):
        return chosen
    if guard["check"] in ctx.defaults.get("denyFromStart", []):
        return "deny"
    return guard["mode"] if guard["check"] in ctx.defaults.get("blockFromStart", []) else "warn"


def failed_first(guards):
    """The stage's guards, the fail-closed checks first (the file's order otherwise)."""
    def open_one(guard):
        entry = checks.REGISTRY.get(guard["check"])
        return not (entry and entry.fail_closed)
    return sorted(guards, key=open_one)


def sentence(text):
    return text if text.rstrip().endswith((".", "!", "?", ":")) else text.rstrip() + "."


def ask(ctx, guard, finding, fix, result):
    waiting = ctx.state.get("pending")
    holds = (waiting or {}).get("holds") or {}
    if not ctx.agent_id and "plan" in holds and holds["plan"] != plan_file.identity(ctx.plan):
        # Asked about a plan written again since: a yes to it would open nothing (checks/prompt.py). An agent's call
        # doesn't replace it: the work owner doesn't see that call's question, and his yes would answer it unread.
        waiting = None
    if waiting and (waiting.get("check"), waiting.get("key")) != (guard["check"], ctx.key()):
        # One question at a time: a second stopped call never replaces the one the work owner is reading.
        suffix = f" Suggested fix: {fix.rstrip('.')}." if fix else ""
        return (f"Dovestar {guard['check']}: {sentence(finding)}{suffix} A question about "
                f"{waiting.get('check')} is already waiting for the work owner; this call stays stopped. Show that "
                "question, and try this call again after the answer.")
    covers = f"A yes covers {result['covers']}. " if result.get("covers") else ""
    if not (waiting and ctx.agent_id):   # an agent's repeat of the call doesn't change the question he is reading
        ctx.state["pending"] = {"check": guard["check"], "key": ctx.key(), "message": finding,
                                "holds": result.get("holds"),   # what a yes covers beyond this call (record_yes_no)
                                "call": ctx.event.call_id, "what": ctx.what()}
    return QUESTION.format(check=guard["check"], finding=sentence(finding),
                           fix=(f"Suggested fix: {fix.rstrip('.')}. " if fix else "") + covers)


def spend(ctx, used):
    """Use up a yes, once its stage let the call through. Another stage of the same call may still ask, so it is kept
    as spent by this call until the work owner's next message (checks/prompt.py, same_call)."""
    ctx.state["passes"] = [p for p in ctx.state["passes"] if p is not used]
    ctx.state["spent"].append({**used, "call": ctx.event.call_id})


def stopped(ctx, guard, entry, result):
    """What a finding at block or deny does to the call: (the denial, None), or (None, a note) when the work owner's
    yes lets it through. A yes is used up only when the call goes through: another guard may still stop it."""
    name, finding, fix = guard["check"], result["finding"], result.get("fix")
    pass_ = next((p for p in ctx.state["passes"] if (p.get("check"), p.get("key")) == (name, ctx.key())), None)
    may_ask = result.get("ask") or (entry.override and not result.get("deny"))   # ask: this finding is his to answer
    if may_ask and pass_:
        ctx.after_allow.append(lambda: spend(ctx, pass_))
        return None, f"Dovestar: {name} let this one through, as the user answered yes."
    if result.get("ask") or (may_ask and ctx.mode == "block"):
        return ask(ctx, guard, finding, fix, result), None
    return told(guard, finding, fix), None   # denied: no question, Claude fixes it


def told(guard, finding, fix):
    """A finding as a message that asks nothing."""
    card = f" (card {guard['card']})" if guard.get("card") else ""
    return f"Dovestar {guard['check']}{card}: {sentence(finding)}" + (
        f" Suggested fix: {fix.rstrip('.')}." if fix else "")


def run_stage(ctx, guards, warnings, notes):
    """The denial text, or None."""
    practices = ctx.profile.get("practices") or {}
    for guard in failed_first(guards):
        name = guard["check"]
        entry = checks.REGISTRY.get(name)
        if entry is None:
            warnings.append(f"the guard {name} has no function, so it did not run.")
            continue
        if entry.override and guard.get("priority") != "Core" and not practices.get(guard.get("card")):
            continue
        ctx.check_name, ctx.mode = name, effective_mode(ctx, guard, entry)
        result, failure = guarded(lambda e=entry: e.fn(ctx), f"guard {ctx.stage} {name}")
        if failure:
            text = f"Dovestar {name} failed ({failure})."
            if entry.fail_closed and ctx.mode in ("block", "deny"):
                return text + " The call was denied to be safe."
            warnings.append(text + " The call went on unchecked.")
            continue
        if not result:
            continue
        if "note" in result:
            notes.append(result["note"])
            continue
        if result.get("warn_only") or ctx.mode == "warn":
            warnings.append(told(guard, result["finding"], result.get("fix")))
            continue
        # The guard has decided: an error from here on (a damaged question, a name no encoding holds) stops the call.
        answer, failure = guarded(lambda g=guard, e=entry, r=result: stopped(ctx, g, e, r), f"guard {ctx.stage} {name}")
        if failure:
            return told(guard, result["finding"], result.get("fix")) + (
                f" The question could not be asked ({failure}), so the call was denied to be safe.")
        denial, note = answer
        if denial:
            return denial
        notes.append(note)
    return None


def keep_unheard(ctx, entry, denial, said):
    """What a stage said that this host never shows the model, kept for the work owner's next message. Beside a denial
    it was heard."""
    if not denial and entry["event"] in HOST.UNHEARD and not HOST.CARRIES:
        ctx.state["notices"] += [n for n in dict.fromkeys(said) if n not in ctx.state["notices"]]


def bookkeep(ctx):
    """What the checks left to do, and what the engine records, when a stage lets the call through."""
    for later in ctx.after_allow:
        later()
    state = ctx.state
    if ctx.stage == "agent-start":
        role = base_role(ctx.event.started_role) or "general-purpose"
        if role == reading.ROLE:   # no part of the work, so no run of the plan
            return
        for one in ctx.event.writes:
            started = base_role(one.started_role) or "general-purpose"
            state["agentRuns"] += 1
            state["agentStarts"][started] = state["agentStarts"].get(started, 0) + 1
        owner = OWNER.search(ctx.event.brief)
        single = ctx.event.call_id and len(ctx.event.writes) == 1
        if single and (owner or not ctx.event.names_agents):   # else its role is told at its end only here
            state["pendingAgents"][ctx.event.call_id] = {"owner": owner.group(1) if owner else None, "role": role}
    elif ctx.stage == "prompt" and not ctx.event.names_agents:   # a start that failed waits for no agent
        state["pendingAgents"] = {k: a for k, a in state["pendingAgents"].items() if a.get("begun")}
        guard_state.settle_ended(state)
    elif ctx.stage == "shell" and ctx.cache.get("treeBefore"):
        before = dict(ctx.cache["treeBefore"])
        state["trees"].setdefault(before.pop("key"), {**before, "at": now()})   # the first one
    elif ctx.stage == "write":
        for path in filter(None, (one.written_path for one in ctx.event.writes)):
            if not ctx.is_free_path(path) and ctx.relpath(path) is not None:
                state["lastEditAt"] = now()


def load_plan_and_state(session, warnings):
    plan, state, damaged = None, None, None
    try:
        plan = plan_file.load(plan_file.path_for(session))
    except (OSError, ValueError) as error:
        warnings.append(f"the plan file can't be read ({error.__class__.__name__}), so it was ignored.")
        damaged = "a plan file that can't be read"
    try:
        state = guard_state.load(guard_state.path_for(session))
    except (OSError, ValueError) as error:
        warnings.append(f"the state file can't be read ({error.__class__.__name__}), so a new one was started.")
        state, damaged = guard_state.fresh(), "a state file that can't be read"
    if damaged and not state["guards"]:
        state["quiet"]["unread"] = damaged   # whether Dovestar was asked for can't be told: awake.py counts it as on
    return plan, state


@contextlib.contextmanager
def held(files, warnings):
    """Hold the lock of each file, given as (what it is, its path), in turn; one that can't be taken is a warning
    naming the file, and the call goes on without it."""
    with contextlib.ExitStack() as stack:
        for label, path in files:
            try:
                stack.enter_context(locked(path))
            except OSError as error:
                warnings.append(f"the lock of the {label} ({path}) could not be taken "
                                f"({error.__class__.__name__}), so this call went on without it.")
        yield


def save_quietly(writer, label, warnings):
    try:
        writer()
    except (OSError, ValueError) as error:   # ValueError: text no file can hold (half an emoji)
        warnings.append(f"the {label} could not be saved ({error.__class__.__name__}); what this call learned is lost.")
        return False
    return True


def make_context(entry, event, plan, state, started):
    ctx = guard_context.Ctx(entry["name"], event, plan, state, guard_context.read_defaults())
    ctx.guarded = guarded
    ctx.started = started
    ctx.can_block, ctx.asks = entry.get("canBlock", True), entry.get("asks", True)
    for given in (os.environ.get("DOVESTAR_GUARD_SECONDS"), ctx.defaults.get("stageSeconds")):
        try:
            ctx.budget_seconds = float(given)
            break
        except (TypeError, ValueError):
            continue   # nothing readable: the budget stays 0, so the slow work is skipped
    return ctx


def prefetched(entry, event, started, warnings):
    """What the stage module's prefetch(ctx) learned before the lock (the audit, git, fingerprints, the version
    of Claude Code), as the dict the checks' ctx.cache starts from. It reads the plan and state without the
    lock and writes nothing; the checks read them again under it."""
    module = sys.modules.get(f"checks.{checks.stage_module(entry['name'])}")
    fn = getattr(module, "prefetch", None)
    if fn is None:
        return {}
    plan, state = load_plan_and_state(event.session, [])
    ctx = make_context(entry, event, plan, state or guard_state.fresh(), started)
    if not entry.get("unlisted") and guarded(lambda: awake.why(ctx), "awake") == (None, None):
        return {}   # a quiet chat: nothing will read it
    _, failure = guarded(lambda: fn(ctx), f"prefetch {entry['name']}")
    if failure:
        warnings.append(f"Dovestar {entry['name']} could not prepare ({failure}); it is done under the lock.")
    return {k: v for k, v in ctx.cache.items() if k != "profile"}


def host_note():
    """What a host's session has to know when the guards start: where the plugin is, since only Claude Code writes its
    folder into the skills' texts, and how a role is given to an agent."""
    if HOST.NAME == "Claude Code":
        return []
    root = os.path.dirname(HERE)
    return [f"Dovestar: the plugin's folder is {root}; read ${{CLAUDE_PLUGIN_ROOT}} in its skills as that. "
            + (HOST.START_NOTE or "").replace("{root}", root)]


def start_late(ctx, warnings):
    """What the start hook does and finds, when the guards start in a chat that was quiet until now: nothing of it was
    done or said then. The guards' look at themselves is left out: it runs the host's own program, and this call has
    little time."""
    stage, can_block = ctx.stage, ctx.can_block
    ctx.stage, ctx.can_block = "session-start", False
    checks.load(ctx.stage)
    found = []
    run_stage(ctx, [g for g in load_guards(ctx.stage, warnings) if g["check"] != "self_integrity"], warnings, found)
    ctx.stage, ctx.can_block = stage, can_block
    if stage != "prompt":   # the message that asked for Dovestar came before the guards ran, so it brought no reminder
        checks.load("prompt")
        found.append(sys.modules["checks.prompt"].working_reminder(ctx)["note"])
    found += host_note()
    warnings += found   # said even when this very call is then stopped


def listen(ctx, notes):
    """The user's message, for what it does to the guards themselves (awake.hear)."""
    prompt = sys.modules["checks.prompt"]
    if prompt.is_notification(ctx):
        return
    note = awake.hear(ctx, prompt.normal(prompt.own_words(ctx)))
    if note:
        notes.append(note)


def on(ctx, entry, warnings, notes, keep):
    """Whether the guards run in this chat. Once they do they stay on: the reason is kept in the state. What can't be
    told counts as on. keep: saves that they started."""
    before = ctx.state["guards"]
    if before or ctx.state["quiet"].get("unread"):   # the guards run whatever he answers
        awake.withdraw(ctx)
    if ctx.stage == "prompt":
        _, failure = guarded(lambda: listen(ctx, notes), "awake")
        if failure:
            warnings.append(f"the message could not be read for the guards' own switch ({failure}).")
    reason, failure = ("an unlisted stage", None) if entry.get("unlisted") else guarded(lambda: awake.why(ctx), "awake")
    if failure:
        warnings.append(f"whether Dovestar was asked for in this chat can't be told ({failure}), so its guards run.")
        reason = "a failure to tell"
    ctx.state["guards"] = reason
    if reason and not entry.get("unlisted"):
        note, ctx.cache["shown"] = awake.tell(ctx, not before)
        warnings += [note] if note else []   # said even when this very call is then stopped
    if reason and not before:
        awake.withdraw(ctx)
        awake.mark(ctx)
        keep([note] if not entry.get("unlisted") and note else [])
        # A quiet chat can also be overtaken: by a choice made in another one, or an overrides file that a pull brings.
        if reason in awake.WOKEN or (ctx.state["quiet"].get("started") and ctx.stage != "session-start"):
            start_late(ctx, warnings)
    return bool(reason)


def run_writes(ctx, guards, warnings, notes):
    """run_stage for each file the call writes, one after the other: the first denial stops the whole call."""
    whole, denial = ctx.event, None
    for one in whole.writes:
        ctx.event = one
        denial = run_stage(ctx, guards, warnings, notes)
        if denial:
            break
    ctx.event = whole
    return denial


def quietly(ctx, guards, warnings, notes):
    """(denial or None, a line for the user or None) for one stage of a quiet chat."""
    denial = run_writes(ctx, [g for g in guards if g["check"] in awake.ALWAYS], warnings, notes)
    if denial is None:
        for later in ctx.after_allow:
            later()
    if denial or ctx.stage not in ("session-start", *awake.MOMENTS):
        return denial, None
    if ctx.stage == "session-start":
        shown, failure = guarded(lambda: awake.quiet_start(ctx, HOST), "awake")
        if shown:
            notes.append("Dovestar: open your first reply with this line, exactly as written, and then answer:\n"
                         + shown)
        return None, None if failure else shown

    def finds(name):
        ctx.check_name, ctx.mode, waiting, whole = name, "deny", list(ctx.after_allow), ctx.event
        said = []
        for ctx.event in whole.writes:
            found, failure = guarded(lambda: checks.REGISTRY[name].fn(ctx), f"guard {ctx.stage} {name}")
            said.append(bool(failure or (found and found.get("finding"))))   # what can't be judged is a moment to ask
        ctx.after_allow, ctx.event = waiting, whole
        return any(said)

    answer, _ = guarded(lambda: awake.offer(ctx, finds), "awake")
    asked, note = answer or (awake.QUESTION, None)   # what can't be told is asked
    if note:
        notes.append(note)
    return asked, None


def execute(entry, event, warnings):
    """(denial or None, notes, warnings, aside) for one stage; aside: {shown: a line for the user, instead: (the call,
    the command to run in its place)}, each None or missing where there is none."""
    started = time.perf_counter()
    stage, notes = entry["name"], []
    checks.load(stage)
    guards = load_guards(stage, warnings)
    if entry.get("unlisted"):
        guards = [g for g in guards if g["check"] in checks.REGISTRY and not checks.REGISTRY[g["check"]].override]
    session = event.session
    early = prefetched(entry, event, started, warnings)
    plan_path, state_path = plan_file.path_for(session), guard_state.path_for(session)
    with held([("plan file", plan_path), ("state file", state_path)], warnings):
        plan, state = load_plan_and_state(session, warnings)
        ctx = make_context(entry, event, plan, state, started)
        ctx.cache.update(early)
        found_state = json.dumps(state, default=str)

        def keep(unsaid):
            """Kept now: a check that runs out of time ends this call before its state is saved."""
            waiting = {**state, "notices": state["notices"] + unsaid}   # what this call then can't say
            save_quietly(lambda: guard_state.save(state_path, waiting), "state file", warnings)
        if not on(ctx, entry, warnings, notes, keep):
            denial, shown = quietly(ctx, guards, warnings, notes)
            if json.dumps(state, default=str) != found_state:
                saved = save_quietly(lambda: guard_state.save(state_path, state), "state file", warnings)
                if not saved and denial == awake.QUESTION:   # no answer could be kept: it would be asked for ever
                    denial = None
            return denial, notes, warnings, {"shown": shown}
        # What a stage nobody sees the answer of had to say: to the main session alone, which speaks to him.
        if stage in ("prompt", "tool-batch") and not event.agent_id:
            warnings += state["notices"]
            state["notices"] = []
        if isinstance(event.transcript, str) and event.transcript and not event.agent_id:   # the chat's, not an agent's
            state["transcript"] = event.transcript
        denial = run_writes(ctx, guards, warnings, notes)
        notes += host_note() if stage == "session-start" else []
        if denial is None:
            bookkeep(ctx)
        warnings += [ctx.cache[k] for k in ("handover_error", "audit_error") if k in ctx.cache]
        used = ctx.cache.get("approvedAheadUsed")
        if used and (denial or not ctx.cache.get("approvedAheadShown")):   # started, though this call is stopped or
            warnings.append(used)                                            # its gate gave a finding
        warnings += [f"Dovestar delivery: {n}" for n in ctx.cache.get("handover_notes", [])]
        keep_unheard(ctx, entry, denial, notes + warnings)
        guard_state.record_time(state, stage, round((time.perf_counter() - started) * 1000))
        saved = save_quietly(lambda: guard_state.save(state_path, state), "state file", warnings)
        if used and not saved:   # the approval is spent in the state first: unsaved, nothing started
            notes[:] = [n for n in notes if used not in n]
            warnings[:] = [w for w in warnings if w != used]
            warnings.append("Dovestar: this call went ahead on the approval given ahead, but the state file could "
                            "not be saved, so the plan is not recorded as started: it stays planned, and the next "
                            "call tries again.")
        if ctx.plan_dirty and (saved or not used):
            save_quietly(lambda: plan_file.save(plan_path, ctx.plan), "plan file", warnings)
    return denial, notes, warnings, {"shown": ctx.cache.get("shown"), "instead": changed(ctx, denial, warnings)}


def changed(ctx, denial, warnings):
    """(the call, the command to run in its place), where git's own pushes are turned off that way (pushes_off.py)."""
    if ctx.stage != "shell" or denial is not None:
        return None
    command, failure = guarded(lambda: pushes_off.instead(ctx), "pushes off")
    if failure:
        warnings.append(f"git's pushes could not be turned off for this command ({failure}); it was read all the same.")
    return (ctx.event, command) if command else None


def emit(entry, denial, notes, warnings, aside):
    extra = list(dict.fromkeys(w if w.startswith("Dovestar") else f"Dovestar: {w}" for w in warnings))   # each once
    text = "\n".join(extra if denial else notes + extra)
    answer = HOST.reply(entry, denial, text, aside.get("shown"))
    if aside.get("instead") and not denial:
        answer = HOST.with_command(answer, *aside["instead"])
    sys.stderr.write(answer.err)
    sys.stdout.write(answer.out)
    return answer, "" if denial else text


def carry(entry, event, text):
    """Where the host drops what this hook says, keep it for the next one that is heard."""
    if HOST.CARRIES and text and entry["event"] in HOST.UNHEARD:
        guarded(lambda: HOST.keep(event.session, entry["event"], text), "guard carry")


def carried(data):
    """The next hook that is heard, for such a host: what was kept for it, once."""
    event = HOST.read(data)
    if not HOST.CARRIES or event.agent_id or not HOST.telling(event, data, "?"):
        return ""
    text = HOST.take(event.session)
    return HOST.telling(event, data, text) if text else ""


# The hooks that judge nothing: what each answers, for an input that can be read.
HELPERS = {"carried": carried, "agent-began": lambda data: HOST.began(data) or ""}


def helped(name, raw):
    """One of them: 0, whatever happens."""
    said, _ = guarded(lambda: HELPERS[name](json.loads(raw)), f"guard {name}")
    sys.stdout.write(said or "")
    return 0


def main(argv):
    if argv[1:2] == ["--registry"]:
        print(json.dumps({n: {"module": e.module, "failClosed": e.fail_closed, "override": e.override}
                          for n, e in checks.everything().items()}, indent=1))
        return 0
    name = argv[1] if len(argv) > 1 else ""
    if name in HELPERS:
        return helped(name, sys.stdin.read())
    entry = stage_entries().get(name)
    unlisted = entry is None
    if unlisted:   # stages.json can't be read, or doesn't list the stage: the checks that can't be overridden still run
        if not (name and checks.module_exists(name)):
            sys.stderr.write("guard_engine.py: unknown stage; usage: guard_engine.py <stage>\n")
            return 0
        entry = {"name": name, "event": "", "failClosed": name == "shell", "canBlock": True, "unlisted": True}
    warnings = ([f"stages.json does not list the {name} stage, so only the checks that can't be overridden ran."]
                if unlisted else [])
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else None
    except ValueError:
        event = None
    if not isinstance(event, dict):
        if entry["failClosed"]:
            sys.stderr.write("Dovestar: the hook could not read its input, so the call was blocked to be safe.\n")
            return 2
        if raw.strip():
            sys.stderr.write("Dovestar: could not read the hook input; the call was let through.\n")
        if HOST.judges_call(entry):
            return 0   # no tool call to judge
        event = {}
    call = HOST.read(event)
    concerned = HOST.concerns(entry, call)
    denial, notes, warnings, aside = execute(entry, call, warnings) if concerned else (None, [], [], {})
    if unlisted and entry["failClosed"] and not denial:   # closed by definition: the shell stage blocks
        denial = "Dovestar: stages.json does not name the shell stage, so the command was blocked."
    answer, text = emit(entry, denial, notes, warnings, aside)
    carry(entry, call, text)
    return answer.status


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except SystemExit:
        raise
    except Exception as error:   # the last resort: say what happened, keep the details, then fail as the stage does
        stage = sys.argv[1] if len(sys.argv) > 1 else "?"
        log = record_error("guard " + stage)
        found = stage_entries()
        closed = found[stage]["failClosed"] if stage in found else stage == "shell"
        sys.stderr.write(f"Dovestar: the guard failed ({error.__class__.__name__})"
                         + (f"; details: {log}" if log else "")
                         + (", so the call was blocked to be safe.\n" if closed else "; the call went on unchecked.\n"))
        sys.exit(2 if closed else (1 if sys.argv[1:2] == ["--registry"] else 0))
