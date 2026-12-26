"""Checks of the delivery stage: before any tool call that hands work over. The stage runs on every tool
call, so each check first asks ctx.handover() (cheap, and decided once); only a hand-over goes further.
The mechanical audit (audit.sh) runs at most once per call, before the lock (prefetch), within the time the
stage has left; a failure is kept, not repeated, and its findings are read by label."""
import importlib
import os
import re
import shlex
import subprocess
import tempfile
from collections import Counter

import conditions
import github_writes
import hosts
import plan_file
from hook_support import GIT, base_role, glob_match, record_error
from open_points import open_points, path_for

from checks import check

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIT = os.path.join(HERE, "audit.sh")
SHOWN_POINTS = 8   # open points named in the finding
SHOWN_FINDINGS = 5
SHOWN = 3   # changed lock files named in the finding
GENERATED_NOTE_LINES = 5
USAGE_ERROR = 2   # audit.sh's exit status for a bad call or no repository
NO_TIME = "the stage has no time left for it"


class AuditFailed(RuntimeError):
    def __init__(self, detail):
        super().__init__(f"audit.sh failed: {detail.strip()[:200]}")


def delivering(ctx):
    """The hand-over's reason when the plan is confirmed (at any hand-over after that, not only at the delivery
    state), else None: the Misses, the review and the comparison apply then."""
    what = ctx.handover()
    return what if what and plan_file.in_work(ctx.plan) else None


def end_plan(ctx):
    """A hand-over the guards let through ends a plan being delivered: the next work needs its own plan."""
    if plan_file.end_at_handover(ctx.plan):
        ctx.plan_dirty = True
        ctx.state["finishedRoles"] = {}


def handover_agreed(ctx, still_open):
    """Whether the work owner's yes covers this call: given since his last message, for the same plan, with every
    point that is open now already open then, to a tool that sends files. A yes that no longer holds for the plan or
    the points is dropped; one given while the list couldn't be read (points None) holds only for such a list. (Any
    other call is agreed to on its own, once, by the engine's pass.)"""
    plan = plan_file.identity(ctx.plan)

    def holds(given):
        points = given.get("points")
        if given.get("plan") != plan or (points is None) != (still_open is None):
            return False
        return still_open is None or not Counter(still_open) - Counter(points)

    ctx.state["passes"] = [p for p in ctx.state["passes"] if p.get("check") != "done_gate" or holds(p)]
    return any(p.get("check") == "done_gate" and p.get("tool") and p["tool"] == file_tool(ctx)
               for p in ctx.state["passes"])


HANDOFF = "the handoff document"


def handoff(ctx):
    """The handoff's name when this call writes it. It hands no work over (decision 0025), so only the open points are
    asked about (decision 0044): no other check of the stage applies, and the plan does not end."""
    return HANDOFF if hosts.current().writes_handoff(ctx.event.tool, ctx.event.raw_input) else None


def file_tool(ctx):
    """What a yes covers for the rest of the hand-over: a tool that only sends files to the work owner, or the handoff
    document. None for any other call, such as a command, a merge or a deletion: the next one may do something else,
    and may not be undone."""
    if ctx.event.tool in hosts.current().FILE_TOOLS:
        return ctx.event.tool
    return None if ctx.handover() else handoff(ctx) or unknown(ctx)   # a project may list the Projects tool too


def unknown(ctx):
    """The tool's name when the guards know it neither as one that hands work over nor as one that sends nothing out: it
    counts as a hand-over while points are open, until it is decided which it is. It never ends the plan."""
    tool = ctx.event.tool
    known = not isinstance(tool, str) or not tool or ctx.handover() \
        or hosts.current().sends_nothing(tool, ctx.event.raw_input)
    return None if known else tool


def doing(ctx, what):
    if what:
        return f"{what} hands work over"
    return f"this call writes {HANDOFF}" if handoff(ctx) else f"{unknown(ctx)} may hand work over"


@check(fail_closed=True)
def done_gate(ctx):
    """Runs the Done conditions of the cards (conditions.py)."""
    what = ctx.handover()
    if what:
        ctx.after_allow.append(lambda: end_plan(ctx))   # runs only if nothing denies the hand-over
    elif not handoff(ctx) and (not unknown(ctx) or conditions.of("done_gate") is None):
        return None   # a tool that may send nothing isn't stopped for a list of conditions that can't be read
    ctx.cache["pointsOpen"] = lambda: points_open(ctx, what)
    return conditions.run(ctx, "done_gate")


def points_open(ctx, what):
    """The hand-over's question while a point is open, or None when none is, or the work owner's yes covers it."""
    try:
        still_open = open_points(ctx.session)
    except OSError as error:
        handover_agreed(ctx, None)   # a yes to a list that could be read is no yes to one that can't
        return {"finding": f"{doing(ctx, what)}, but the open-points list {path_for(ctx.session)} can't be read "
                           f"({error.__class__.__name__}).", "fix": "fix or remove the list first",
                "holds": {"points": None, "plan": plan_file.identity(ctx.plan)},
                "covers": f"the next {what} call, whichever files it sends" if what and file_tool(ctx) else None}
    if not still_open or handover_agreed(ctx, still_open):
        return None
    shown = "; ".join(still_open[:SHOWN_POINTS]) + ("; ..." if len(still_open) > SHOWN_POINTS else "")
    calls = f"write of {HANDOFF}" if handoff(ctx) and not what else f"{what or unknown(ctx)} call"
    return {"finding": f"{doing(ctx, what)}, but {len(still_open)} point(s) are still open in "
                       f"{path_for(ctx.session)}: {shown}.",
            "fix": "settle each one with the user (done, decided, or set aside by them) and tick it ('- [x]') first; "
                   "one he put off is written '- [ ] Later: ...'"
                   if not handoff(ctx) or what else
                   "write it once, when the work moves to another chat or stops, or after a final release, not after "
                   "each step",
            "holds": {"tool": file_tool(ctx), "points": still_open, "plan": plan_file.identity(ctx.plan)},
            "covers": f"every {calls} for this plan until your next message, unless another point is opened"
                      if file_tool(ctx) else None}


@check(fail_closed=True, override=False)
def connector_writes(ctx):
    """A connector that changes a repository on GitHub pushes by another name: it is the user's, whatever is done."""
    changed = github_writes.tool_reason(ctx.event.tool, ctx.event.raw_input)
    if not changed or os.environ.get("DOVESTAR_ALLOW_PUSH") == "1":
        return None
    return {"finding": github_writes.LEFT.format(what=changed), "fix": "deliver the work as the project profile says"}


@check(override=False)
def reader_alone(ctx):
    """While a reader judges the work owner's answer, no message goes to an agent: none may lead it."""
    if not ctx.state["reading"] or ctx.event.tool not in hosts.current().MESSAGE_TOOLS:
        return None
    return {"finding": "a reader is judging the work owner's answer, and nothing may be said to it.",
            "fix": "wait until it has ended"}


@check()
def misses_logged(ctx):
    if not delivering(ctx) or ctx.state["misses"]:
        return None
    return {"finding": "the sprint's Misses entry is not recorded (the misses found, or none).",
            "fix": "record it with guard_state.py miss --file <state file> --text \"...\" (or --none), then hand over"}


@check()
def review_after_last_edit(ctx):
    if not delivering(ctx):
        return None
    row = ctx.allowance()
    planned = [t for t in ctx.plan.get("team", []) if base_role(t.get("role")) in ctx.defaults.get("reviewRoles", [])]
    last, reviewed = ctx.state.get("lastEditAt"), ctx.state.get("reviewedAt")
    if not (row and row["agents"] and planned) or last is None or (reviewed is not None and reviewed > last):
        return None
    return {"finding": "the code was edited after the last independent review finished"
                       if reviewed else "no independent review has run on this work.",
            "fix": "have a fresh reviewer read the final state before handing over"}


def changed_files(ctx):
    if "changed" not in ctx.cache:
        names = set()
        for args in (["diff", "--name-only", "-z", "HEAD"], ["ls-files", "-o", "-z", "--exclude-standard"]):
            out = subprocess.run([*GIT, "-C", ctx.project_dir, *args], capture_output=True, text=True, timeout=10,
                                 check=False)
            names.update(out.stdout.split("\0"))
        ctx.cache["changed"] = sorted(names - {""})
    return ctx.cache["changed"]


@check()
def ui_comparison(ctx):
    ui = ctx.profile.get("uiPaths") or []
    if not ui or not delivering(ctx):
        return None
    touched = [f for f in changed_files(ctx) if any(glob_match(g, f) for g in ui)]
    last, compared = ctx.state.get("lastEditAt"), ctx.state.get("comparedAt")
    if not touched or (compared is not None and last is not None and compared > last):
        return None
    return {"finding": f"user-interface files changed ({', '.join(touched[:3])}) and no before-and-after comparison "
                       "ran after the last edit.",
            "fix": "run the comparison and explain every difference before handing over"}


def blocked_names(ctx):
    """The names in .git/info/dovestar-blocked-names (one per line), which the commit hook reads too."""
    where = subprocess.run([*GIT, "-C", ctx.project_dir, "rev-parse", "--git-path", "info/dovestar-blocked-names"],
                           capture_output=True, text=True, timeout=5, check=False).stdout.strip()
    if not where:
        return []
    try:
        with open(where if os.path.isabs(where) else os.path.join(ctx.project_dir, where), encoding="utf-8",
                  errors="replace") as f:
            return [line.strip() for line in f if line.strip() and not line.lstrip().startswith("#")]
    except OSError:
        return []


def name_pattern(name):
    """A name as an expression for grep -E that matches in any letter case, and every other character as itself."""
    def one(c):
        if c.isascii() and c.isalpha():
            return f"[{c.lower()}{c.upper()}]"
        if c.isascii() and not c.isalnum():
            return "\\" + c if c in "^\\" else f"[{c}]"
        return c
    return "".join(one(c) for c in name)


def run_audit(ctx):
    """[(label, text)] from audit.sh over the work so far (uncommitted changes); raises when it can't run."""
    plan = ctx.plan or {}
    left = min(ctx.defaults.get("auditTimeoutSeconds", 0), ctx.seconds_left())
    if left <= ctx.defaults.get("auditMinSeconds", 0):
        raise AuditFailed(NO_TIME)
    with tempfile.TemporaryDirectory() as scratch:
        args = ["bash", AUDIT, "--base", plan.get("base") or "HEAD"]
        rows = list(ctx.profile.get("extraAudit") or [])
        names = [n for n in [*(ctx.profile.get("otherProjects") or []), *blocked_names(ctx)] if n]
        if names:
            pattern = "|".join(name_pattern(n) for n in names)
            rows.append(f"names another project | (^|[^A-Za-z0-9_])({pattern})([^A-Za-z0-9_]|$) | *")
        if rows:
            extra = os.path.join(scratch, "extra")
            with open(extra, "w", encoding="utf-8") as f:
                f.write("\n".join(rows) + "\n")
            args += ["--extra", extra]
        reuse = [r["reuses"].split("::")[0] for r in plan.get("reuse", []) if isinstance(r, dict)]
        reuse_file = os.path.join(scratch, "reuse")
        with open(reuse_file, "w", encoding="utf-8") as f:
            f.write("\n".join(reuse) + "\n")
        args += ["--reuse", reuse_file]
        for glob in ctx.defaults.get("recordsGlobs", []):
            args += ["--records", glob]
        for glob in ctx.profile.get("sharedPaths") or []:
            args += ["--shared", glob]
        done = subprocess.run(args, cwd=ctx.project_dir, capture_output=True, text=True, timeout=left, check=False)
    if done.returncode == USAGE_ERROR and "not inside a git repository" in done.stderr:
        return []
    if done.returncode not in (0, 1):
        raise AuditFailed(done.stderr)
    return [tuple(line.split(": ", 1)) for line in done.stdout.splitlines()
            if ": " in line and not line.startswith("audit:")]


def audit_findings(ctx):
    """The audit's findings, run once per call; a failure is kept (one warning, no second try)."""
    if "audit" not in ctx.cache:
        ctx.cache["audit"] = []
        if os.path.isdir(ctx.project_dir):
            try:
                ctx.cache["audit"] = run_audit(ctx)
            except (AuditFailed, OSError, subprocess.SubprocessError) as error:
                log = record_error("guard delivery audit")
                ctx.cache["audit_error"] = (f"the audit did not run ({error.__class__.__name__}: {str(error)[:160]}"
                                            + (f"; details: {log}" if log else "")
                                            + "), so its checks let this call through unchecked.")
    return ctx.cache["audit"]


def by_label(ctx, labels, extra_labels=()):
    wanted = set(labels) | set(extra_labels)
    return [f"{label}: {text}" for label, text in audit_findings(ctx)
            if label.split(" (")[0] in wanted or label in wanted]


def audit_check(ctx, name, fix):
    what = ctx.handover()
    if not what:
        return None
    rows = ctx.profile.get("extraAudit") or []
    extra = [row.split(" | ")[0] for row in rows] if name == "guards_not_loosened" else []
    found = by_label(ctx, ctx.defaults.get("auditLabels", {}).get(name, []), extra)
    if not found:
        return None
    shown = "; ".join(found[:SHOWN_FINDINGS]) + ("; ..." if len(found) > SHOWN_FINDINGS else "")
    return {"finding": f"{what} hands work over, but the audit found {len(found)}: {shown}.", "fix": fix}


@check()
def guards_not_loosened(ctx):
    return audit_check(ctx, "guards_not_loosened",
                       "fix the change, not the guard; or have the work owner decide the exception and record the "
                       "reason next to it")


@check()
def projects_self_contained(ctx):
    return audit_check(ctx, "projects_self_contained", "remove the other project's name; say it in generic terms")


@check()
def records_linked(ctx):
    return audit_check(ctx, "records_linked", "name the paths the decision touches in the record")


@check()
def reuse_map_followed(ctx):
    return audit_check(ctx, "reuse_map_followed",
                       "list what it reuses in the plan's reuse map, or reuse what is already there")


NOT_LOOKED_UP = "not looked up"   # what a yes to a hand-over without the check is kept as


def lookup():
    return importlib.import_module("vulnerabilities")   # late: this stage runs on every call, and few hand over


def lock_files(ctx):
    """(the project, its lock files that the work changed, what a result about them is tied to), looked up once, before
    the lock (prefetch); no file where the plan was confirmed with the check off, or where
    nothing is handed over."""
    if "lockFiles" not in ctx.cache:
        found = None, [], None
        if delivering(ctx) and not lookup().is_off(ctx.profile):
            project = lookup().repository(ctx.project_dir)
            base = lookup().base_of(project, (ctx.plan or {}).get("base"), ctx.state["startedAt"])
            files = lookup().changed(project, base)
            found = project, sorted(files), lookup().key(files)
        ctx.cache["lockFiles"] = found   # only once it is known: a failure is no empty answer
    return ctx.cache["lockFiles"]


def take_yes(ctx, plan, seen):
    """What the work owner accepted for this plan, a yes given since his last message included: exactly what its
    question named, whatever was found after it."""
    accepted = seen.get("accepted") if (seen.get("accepted") or {}).get("plan") == plan else None
    names = list((accepted or {}).get("serious", []))
    for given in [p for p in ctx.state["passes"] if p.get("check") == "vulnerabilities_checked"]:
        ctx.state["passes"].remove(given)
        if given.get("plan") == plan:
            names += given.get("asked") or []
    seen["accepted"] = {"plan": plan, "serious": sorted(set(names))}
    return names


@check()
def vulnerabilities_checked(ctx):
    """A hand-over whose lock files changed: the check ran on them as they are, and the work owner decides about a
    serious vulnerability that the change adds, and about a hand-over without the check where he turned it off after his
    yes to the plan. No service is asked here."""
    project, files, key = lock_files(ctx)
    if not files:
        return None
    seen, plan = ctx.state["vulnerabilities"], plan_file.identity(ctx.plan)
    names = ", ".join(lookup().shown(f) for f in files[:SHOWN])
    off = seen.get("key") != key and lookup().turned_off(project)
    if seen.get("key") != key and not off:
        base = ctx.plan.get("base")   # one that is unknown here was left aside, and the command would refuse it
        return {"finding": f"the project's packages changed ({names}), and they were not looked up as they are now for "
                           "known vulnerabilities.", "deny": True,
                "fix": f"run guard_state.py vulnerabilities --file <state file> --project {shlex.quote(project)}"
                       + (f" --base {shlex.quote(base)}" if lookup().commit(project, base) else "")
                       + ", and tell the work owner what it finds"}
    serious = [NOT_LOOKED_UP] if off else seen.get("serious") or []
    accepted = take_yes(ctx, plan, seen) if serious else []
    left = [s for s in serious if s not in accepted]
    if not left:
        return None
    holds = {"plan": plan, "asked": left}
    if off:
        return {"finding": f"the project's packages changed ({names}), and the vulnerability check was turned off "
                           "after this plan was confirmed with it on.", "holds": holds,
                "fix": "turn it on again and run it", "covers": "handing over without it, for the rest of this plan"}
    return {"finding": f"this change adds {len(left)} serious known vulnerabilities: {'; '.join(left)}.",
            "fix": "use a version without them, or leave the package out", "holds": holds,
            "covers": "these vulnerabilities for the rest of this plan"}


# A generated file's note: a line near its top that begins with "Generated by" (or "@generated"), alone or after one
# comment mark (`<!--`, `#`, `//`, `/*`, `*`, `;`, `%`, `--`, `..`) or the JSON key `"_":` (`{"_": "Generated by …`).
# A sentence that only mentions the words, or a list item (`- **Generated by** …`), is not one.
GENERATED_NOTE = re.compile(r'^\s*(?:<!--|#+|//|/\*+|\*|;+|%+|--|\.\.|\{?\s*"_"\s*:)?\s*"?'
                            r'(?:generated by\b|@generated\b)', re.IGNORECASE)


def generator_named(line):
    low = line.lower()
    at = low.find("generated by")
    return line[at + len("generated by"):].strip(" :*/#<>-\n\r\t") if at >= 0 else None


def inputs_named(line):
    """The paths or globs a generated-by note names after "from" (prose words are not paths and are left out)."""
    found = re.search(r"\bfrom\b(.*)", line, re.IGNORECASE)
    words = [w.strip("`'\"<>(),;:").rstrip(".") for w in (found.group(1).split() if found else [])]
    return [w for w in words if re.search(r"[/*]|\w\.\w", w)]


THIS_FOLDER = re.compile(r"\bin this (?:folder|directory)\b", re.IGNORECASE)


def in_own_folder(rel, changed_file):
    """Whether a changed file of the same type sits in the generated file's own folder (its note says it is made from
    files "in this folder", as an index of the records beside it is): a file of another type beside it is no input,
    and neither is one that says it is generated too (two such files can't stand for each other)."""
    return os.path.dirname(changed_file) == os.path.dirname(rel) and \
        os.path.splitext(changed_file)[1] == os.path.splitext(rel)[1]


def is_input(rel, changed_file, inputs):
    """Whether a changed file is one of the files a generated file is said to be made from (a path, a folder or a
    glob, written from the project's root or from the generated file's folder)."""
    here = os.path.dirname(rel)
    names = {os.path.normpath(n) for given in inputs for n in (given, os.path.join(here, given))}
    return any(changed_file == n or changed_file.startswith(n.rstrip("/") + "/") or glob_match(n, changed_file)
               for n in names)


@check()
def generated_current(ctx):
    """A changed file that says it is generated, whose generator did not change too, looks hand-edited, unless one
    of the files it says it is made from changed: a path or glob its note names, or, for a note that says "in this
    folder", a file of its type beside it (an index regenerated because a record beside it changed). A note that
    names no generator and no input proves nothing, so the file is reported. Whether the generator was really run
    is not judged: a project's own check of its generated files does that."""
    if not ctx.handover():
        return None
    changed = changed_files(ctx)
    generated = []   # (path, generator, inputs, made from its own folder)
    for rel in changed:
        try:
            with open(os.path.join(ctx.project_dir, rel), encoding="utf-8", errors="replace") as f:
                head = [f.readline() for _ in range(GENERATED_NOTE_LINES)]
        except OSError:
            continue
        note = next((line for line in head if GENERATED_NOTE.match(line)), None)
        if note:
            generated.append((rel, generator_named(note) or "", inputs_named(note), bool(THIS_FOLDER.search(note))))
    stale = []
    made = {g[0] for g in generated}
    for rel, generator, inputs, own_folder in generated:
        others = [c for c in changed if c != rel]
        named = generator.split()[0].rstrip(":,;.") if generator.split() else ""
        sources = [c for c in others if c not in made]   # a generated file is no one's input
        regenerated = any(c == named or c.endswith("/" + named) for c in others) if named else False
        regenerated = regenerated or any(is_input(rel, c, inputs) or (own_folder and in_own_folder(rel, c))
                                         for c in sources)
        if not regenerated:
            stale.append(rel)
    if not stale:
        return None
    return ctx.warn_only(f"{', '.join(stale[:SHOWN_FINDINGS])} look hand-edited: they say they are generated, and "
                         "their generator did not change.",
                         "regenerate them with their generator instead of editing them")


def prefetch(ctx):
    """Before the lock: the hand-over decision and, for a hand-over, the audit and the changed files."""
    if ctx.handover():
        audit_findings(ctx)
        changed_files(ctx)
        lock_files(ctx)
