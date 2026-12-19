"""Checks of the after-check stage: after a Bash command or an Agent call has run (PostToolUse)."""
import re
import time

import guard_state
from hook_support import base_role

from checks import check

HIDES_STATUS = re.compile(r"[;\n|]")   # `;`, a new line, `||` or a pipe

WARNING_LINE = re.compile(r"\bwarn(?:ing)?s?\b|\u26a0", re.IGNORECASE)
QUOTE = re.compile(r'"([^"]+)"|\u201c([^\u201d]+)\u201d')
AGENT_TOOLS = ("Agent", "Task")
ASYNC_STATUS = ("async_launched", "running", "started")
SHOWN = 5


def succeeded(ctx):
    """Whether the Bash call's response shows a clean finish (PostToolUse fires only after a tool succeeds; a
    response that carries an exit code or an interruption is read too)."""
    response = ctx.event.get("tool_response")
    if not isinstance(response, dict):
        return True
    for key in ("exit_code", "exitCode", "returncode", "code"):
        if isinstance(response.get(key), int) and response[key] != 0:
            return False
    return not response.get("interrupted")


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
    """Every warning line a check printed is accepted in the profile, or reported. A line that reports one test's
    result (defaults' testResultLinePatterns: a TAP test point or subtest, a spec reporter's mark, pytest's verbose
    result) names the test, so a test called "warns on ..." is not a warning; a warning the test prints is."""
    if not ctx.is_bash or not ctx.check_runs():
        return None
    accepted = accepted_patterns(ctx.profile.get("acceptedWarnings") or [])
    quiet = [re.compile(p, re.IGNORECASE) for p in ctx.defaults.get("quietWarningPatterns", [])]
    results = [re.compile(p) for p in ctx.defaults.get("testResultLinePatterns", [])]
    lines = [line.strip() for line in ctx.whole_output().splitlines()
             if WARNING_LINE.search(without(quiet, line)) and not any(r.search(line) for r in results)]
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
    if not ctx.is_bash or not succeeded(ctx) or HIDES_STATUS.search(ctx.tool_input.get("command") or "") or \
            started_in_background(ctx):
        return None
    units = ctx.repeat_units()
    tree = ctx.tree_fingerprint() if units else None
    if tree is None:
        return None
    for unit in units:
        if unit["files"]:
            files = ctx.state.setdefault("passedFiles", {}).setdefault(unit["key"], {})
            files.update(dict.fromkeys(unit["files"], tree))
        else:
            ctx.state["passed"][unit["key"]] = tree
    return None


def started_in_background(ctx):
    """Whether the call only started its work in the background (an agent, or a Bash command): it has not run yet."""
    response = ctx.event.get("tool_response")
    if ctx.tool_input.get("run_in_background"):
        return True
    return isinstance(response, dict) and (bool(response.get("isAsync")) or response.get("status") in ASYNC_STATUS
                                           or bool(response.get("backgroundTaskId")))


@check()
def record_agent_owner(ctx):
    """Links the brief's owner to the agent's id (the Agent tool's response). A foreground agent has finished when
    this runs, so a review or comparison role is noted done here; a background one is noted when it stops
    (agent-stop stage)."""
    if ctx.tool not in AGENT_TOOLS:
        return None
    pending = ctx.state["pendingAgents"].pop(ctx.event.get("tool_use_id"), None)
    role = (pending or {}).get("role") or base_role(ctx.tool_input.get("subagent_type"))
    if not started_in_background(ctx):
        guard_state.note_finished(ctx.state, role, ctx.defaults)
    response = ctx.event.get("tool_response")
    agent_id = response.get("agentId") if isinstance(response, dict) else None
    if ctx.first_use("agentId", agent_id):
        return ctx.warn_only("the Agent tool's response carries no agentId, so a subagent's own calls can't be linked "
                             "to its owner (one owner per file fails open).")
    if agent_id and pending:
        ctx.state["agents"][agent_id] = pending
    return None


@check()
def hook_time_share(ctx):
    """The hooks' time against the time since the sprint's first yes: the timings are the sprint's, kept across a
    rewrite of the plan in hand, so the latest yes alone would compare a whole sprint's hook time with minutes."""
    started = ctx.state.get("startedAt") or ctx.state.get("confirmedAt")
    if not isinstance(started, (int, float)):
        return None
    elapsed = time.time() - started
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
