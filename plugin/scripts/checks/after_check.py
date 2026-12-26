"""Checks of the after-check stage: after a Bash command or an Agent call has run (PostToolUse)."""
import re

import guard_state
import levels
import limits
from hook_support import base_role, now
from hosts.port import AGENT

from checks import check

HIDES_STATUS = re.compile(r"[;\n|]")   # `;`, a new line, `||` or a pipe

# What a tool prints for a warning, not a text that holds the word: a warning sign; a count of them ("3 warnings"); or a
# label that opens the line, after at most a place, a time, a program's name or a bracketed note ("a.c:3:5: warning: x",
# "(node:1) DeprecationWarning: x", "npm warn x", "[WARN] x", "  3:5  warning  x", "a.cs(5,13): warning CS1: x",
# "12:00 - name - WARNING - x"), or a field of a log line ("level=warning"); or a
# run that says it ended with some ("Compiled with warnings."). Another ordinary sentence is not seen.
BEFORE_LABEL = (r"(?:(?:[^\s()]+\(\d+(?:,\d+)*\)\s*:|[\w./\\-]+\s+:|[\w.:-]+\s+-|CMake|"
                r"\S*:\d+(?::\d+)?:?|\d+:\d+|\([^)]*\)|\[[^\]]*\]|[\w./\\@-]+:|\d[\d:.,TZ/+-]*|npm|pnpm|yarn|bun)"
                r"\s+|[^\w\s]\s*){0,6}")
LABEL = re.compile(rf"^\s*{BEFORE_LABEL}\[?\w*warn(?:ing)?s?(?:\[[^\]]*\]|\([^)]*\))?\]?(?::|\s+[^\s=(.,]|\s*$)",
                   re.IGNORECASE)
COUNTED = re.compile(r"\u26a0|\b(?:level|severity)=\"?warn(?:ing)?\b"
                     r"|(?<![\d.])(?![0.]+\s)\d[\d.]*\s+(?:\w+\s+)?warnings?\b|\bwarnings?:\s*\d*[1-9]"
                     r"|\b(?:compiled|built|build|succeeded|completed|finished|passed|ended|done)\b[^.]{0,40}"
                     r"\bwith\s+(?:\w+\s+)?warnings?\b",
                     re.IGNORECASE)
LABEL_WITHIN = 300   # characters: a label stands at a line's start


def warns(line):
    return bool(COUNTED.search(line) or LABEL.match(line[:LABEL_WITHIN]))


QUOTE = re.compile(r'"([^"]+)"|\u201c([^\u201d]+)\u201d')
SHOWN = 5


def accepted_patterns(entries):
    """Regular expressions for the accepted warnings: each quoted fragment of an entry ("(N)" stands for a
    number), or the entry's whole text when it quotes nothing."""
    patterns = []
    for entry in entries:
        fragments = [a or b for a, b in QUOTE.findall(entry)] or [entry]
        for fragment in fragments:
            pattern = re.escape(fragment.strip()).replace(r"\(N\)", r"\(\d+\)")
            patterns.append(re.compile(pattern, re.IGNORECASE))
    return patterns


def without(quiet, line):
    """A line with the phrases that say there are none ("0 warnings") taken out: what is left may still count
    warnings ("0 warnings, 3 warnings")."""
    for pattern in quiet:
        line = pattern.sub("", line)
    return line


@check()
def accepted_warnings_listed(ctx):
    """Every warning line a check printed is accepted in the profile, or reported. A warning line has a warning sign, a
    count, a label at its start, or says the run ended with warnings; one a tool words as any other sentence is not
    seen, so that a sentence holding the word is no false alarm. A line that reports one test's
    result (defaults' testResultLinePatterns: a TAP test point or subtest, a spec reporter's mark, pytest's verbose
    result) names the test, so a test called "warns on ..." is not a warning; a warning the test prints is."""
    if not ctx.is_bash or not ctx.check_runs():
        return None
    accepted = accepted_patterns(ctx.profile.get("acceptedWarnings") or [])
    quiet = [re.compile(p, re.IGNORECASE) for p in ctx.defaults.get("quietWarningPatterns", [])]
    results = [re.compile(p) for p in ctx.defaults.get("testResultLinePatterns", [])]
    lines = [line.strip() for line in ctx.whole_output().splitlines()
             if warns(without(quiet, line)) and not any(r.search(line) for r in results)]
    unlisted = [line for line in lines if not any(p.search(line) for p in accepted)]
    if not unlisted:
        return None
    shown = "; ".join(line[:160] for line in unlisted[:SHOWN]) + ("; ..." if len(unlisted) > SHOWN else "")
    return {"finding": f"the check printed {len(unlisted)} warning line(s) the profile does not accept: {shown}",
            "fix": "fix each cause, or list the warning under the profile's Accepted warnings with its reason"}


@check()
def record_passing_code(ctx):
    """Records the working tree a check passed on, and each file it named (its sub-checks). Only for a line whose
    exit status is the checks' own: one chain of `&&` (a `;`, `||`, a pipe or a second line could hide a failing
    check behind a later command that succeeds), and only once it has run: a call that started it in the
    background has no result yet."""
    if not ctx.is_bash or ctx.event.failed or HIDES_STATUS.search(ctx.event.command or "") or \
            ctx.event.in_background:
        return None
    for unit in ctx.repeat_units() or []:
        if unit["files"]:
            marks = {f: ctx.result_mark(unit, f) for f in unit["files"]}
            files = ctx.state.setdefault("passedFiles", {}).setdefault(unit["key"], {})
            files.update({f: mark for f, mark in marks.items() if mark is not None})
        elif ctx.result_mark(unit) is not None:
            ctx.state["passed"][unit["key"]] = ctx.result_mark(unit)
    return None


@check()
def record_agent_owner(ctx):
    """Links the brief's owner to the agent's id (the Agent tool's response). A foreground agent has finished when
    this runs, so a review or comparison role is noted done here; a background one is noted when it stops
    (agent-stop stage)."""
    if ctx.event.kind != AGENT:
        return None
    pending = ctx.state["pendingAgents"].pop(ctx.event.call_id, None)
    role = (pending or {}).get("role") or base_role(ctx.event.started_role)
    if not ctx.event.in_background:
        guard_state.note_finished(ctx.state, role, ctx.defaults)
    agent_id = ctx.event.started_agent_id
    if pending and not agent_id and ctx.event.in_background and not ctx.event.names_agents:
        # Linked by its agent's first call, or when that one stops; one not marked as begun failed to start.
        ctx.state["pendingAgents"][ctx.event.call_id] = {**pending, "begun": True}
        return None
    if ctx.event.names_agents and ctx.first_use("agentId", agent_id):
        return ctx.warn_only("the Agent tool's response carries no agentId, so a subagent's own calls can't be linked "
                             "to its owner (one owner per file fails open).")
    if agent_id and pending:
        ctx.state["agents"][agent_id] = pending
    return None


@check()
def record_level_given(ctx):
    """Whether the host started an agent on the model the call asked for: a level never given is taken as not offered
    by the plan (decision 0033)."""
    asked, given = ctx.event.started_model, ctx.event.given_model
    if ctx.event.kind == AGENT and isinstance(asked, str) and asked and given and \
            (ctx.profile.get("caps") or {}).get("learned") is not False:
        models = ctx.profile.get("models") or {}
        limits.note_start(levels.named(models, asked, family=False), given, models)


@check()
def hook_time_share(ctx):
    """The hooks' time against the time since the sprint's first yes: the timings are the sprint's, kept across a
    rewrite of the plan in hand, so the latest yes alone would compare a whole sprint's hook time with minutes."""
    started = ctx.state.get("startedAt") or ctx.state.get("confirmedAt")
    if not isinstance(started, (int, float)):
        return None
    elapsed = now() - started
    spent = sum(t["totalMs"] for t in ctx.state["timings"].values()) / 1000
    if elapsed < ctx.defaults.get("hookShareMinSeconds", 0) or spent <= ctx.defaults["hookShare"] * elapsed:
        return None
    worst = sorted(ctx.state["timings"].items(), key=lambda item: -item[1]["totalMs"])[:3]
    detail = ", ".join(f"{stage} {t['totalMs'] / 1000:.1f}s over {t['runs']} runs" for stage, t in worst)
    return {"finding": f"the hooks took {spent:.0f}s of the {elapsed:.0f}s since the plan was first confirmed "
                       f"(more than {ctx.defaults['hookShare']:.0%}): {detail}.",
            "fix": "find the stage that costs most and make its common path cheaper"}


def prefetch(ctx):
    """Before the lock: the fingerprints of the files a passing check covered."""
    if ctx.is_bash:
        for _run, matched in ctx.check_runs():
            ctx.fingerprint([g for g, _ in matched])
