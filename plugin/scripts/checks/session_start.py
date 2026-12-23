"""Checks of the session-start stage: when a session starts, resumes, clears, compacts or forks."""
import contextlib
import hashlib
import json
import os
import re
import time

import hosts
from guard_context import guards_path
from hook_support import data_folder, fixed_time, read_json, write_json
from project_facts import git_hooks_installed

from checks import check, everything
from checks.compaction import snapshot_path

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# What the code reads from defaults.json: a key missing there is a finding at session start, not a surprise later.
DEFAULTS_KEYS = ("allowance", "hookShare", "hookShareMinSeconds", "yes", "confirmation", "readOnlyRoles", "briefLabels",
                 "ownerRoles", "reviewRoles", "comparisonRoles", "truncatingCommands", "writeCommands", "gitWriteVerbs",
                 "installCommands", "packageManagers", "recordsGlobs", "auditLabels", "auditTimeoutSeconds",
                 "auditMinSeconds", "quietWarningPatterns", "stageSeconds", "stageMarginSeconds",
                 "fingerprintFileLimit", "blockFromStart", "no", "notificationMarkers",
                 "readyChecks", "readOnlyCommands", "goAhead", "commandAliases", "dataKeptByShell",
                 "parentDestroyingCommands", "pipeFedCommands", "textCommands")


def plugin_root():
    return os.environ.get("CLAUDE_PLUGIN_ROOT") or os.path.dirname(HERE)


def plugin_version():
    return (read_json(os.path.join(plugin_root(), ".claude-plugin", "plugin.json"), {}) or {}).get("version")


def watched_hash():
    """One digest of the files the guards are wired and fed by (hooks.json, stages.json, the secret patterns,
    defaults.json); a missing file counts as its own value."""
    digest = hashlib.sha256()
    for path in (os.path.join(plugin_root(), "hooks", "hooks.json"),
                 *(os.path.join(HERE, name) for name in ("stages.json", "secret-patterns.txt", "defaults.json"))):
        try:
            with open(path, "rb") as f:
                content = hashlib.sha256(f.read()).hexdigest()
        except OSError:
            content = "missing"
        digest.update(f"{os.path.basename(path)}\0{content}\n".encode())
    return digest.hexdigest()


def defaults_problems():
    data = read_json(os.path.join(HERE, "defaults.json"), None)
    if not isinstance(data, dict):
        return ["defaults.json can't be read"]
    found = [f"defaults.json lacks {key}" for key in DEFAULTS_KEYS if key not in data]
    for row in data.get("allowance", []) if isinstance(data.get("allowance"), list) else []:
        found += [f"defaults.json's allowance row {row.get('size')} lacks {key}"
                  for key in ("size", "agents", "checkRuns", "rounds") if key not in row]
    return found


def integrity_problems():
    """Whether the guards agree with themselves: every guard has its function and every function its guard,
    every stage is wired in hooks.json, defaults.json has the keys the code reads, and the secret patterns
    compile."""
    found = []
    stages = read_json(os.path.join(HERE, "stages.json"), {}).get("stages", [])
    registry = everything()
    listed = {g["check"] for g in (read_json(guards_path(), {}) or {}).get("guards", [])}
    found += [f"guard {c} has no function" for c in sorted(listed - set(registry))]
    found += [f"function {c} has no guard in guards.json" for c in sorted(set(registry) - listed)] if listed else []
    hooks = json.dumps(read_json(os.path.join(plugin_root(), "hooks", "hooks.json"), {}))
    found += [f"stage {s['name']} is not wired in hooks.json" for s in stages
              if f"guard.sh\\\" {s['name']}\"" not in hooks]
    found += defaults_problems()
    try:
        with open(os.path.join(HERE, "secret-patterns.txt"), encoding="utf-8") as f:
            for line in f:
                if line.strip() and not line.startswith("#"):
                    pattern = line.partition(" | ")[2].strip()
                    re.compile(pattern.removesuffix(" | case"))
    except (OSError, re.error) as error:
        found.append(f"the secret patterns can't be read ({error.__class__.__name__})")
    return found


def known(ctx, name, compute):
    """A value found before the lock (prefetch) or, when that did not happen, now."""
    if name not in ctx.cache:
        ctx.cache[name] = compute()
    return ctx.cache[name]


def prefetch(ctx):
    """Before the lock: what needs a program run (claude --version, git)."""
    known(ctx, "claudeVersion", hosts.current().version)
    known(ctx, "gitHooks", lambda: git_hooks_installed(ctx.project_dir))


@check()
def self_integrity(ctx):
    """Runs its full look only when the plugin version, the guards' hash, the hash of the files that wire and feed
    them, or the Claude Code version changed; it saves that fingerprint only when the look found nothing."""
    path = os.path.join(data_folder(), "integrity.json")
    try:
        with open(guards_path(), "rb") as f:
            guards_hash = hashlib.sha256(f.read()).hexdigest()
    except OSError:
        guards_hash = None
    current = {"pluginVersion": plugin_version(), "guardsHash": guards_hash, "filesHash": watched_hash(),
               "claudeVersion": known(ctx, "claudeVersion", hosts.current().version)}
    warnings = []
    if current["claudeVersion"] is None:
        warnings.append("`claude --version` gave nothing, so the Claude Code version could not be recorded")
    stored = read_json(path, {}) or {}
    if all(stored.get(k) == v for k, v in current.items()):
        return ctx.warn_only("; ".join(warnings) + ".") if warnings else None
    problems = integrity_problems()
    if not problems:
        write_json(path, {**stored, **current, "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    warnings += problems
    if not warnings:
        return None
    return ctx.warn_only("the guards' self-check found: " + "; ".join(warnings) + ".",
                         "fix what it names, then start a new session so it runs again")


@check()
def fixed_clock(ctx):
    """The hooks' clock is fixed by DOVESTAR_NOW (hook_support.now): meant for tests, where it makes timings exact.
    In real use every stored time is the same, so the stall rule, the sprint's minutes and the review guards (which
    then block, comparing with >) stop measuring anything. No standard signal tells a test run from real use, so the
    value is still honoured and the session is told (the guards say when they can't do their job)."""
    fixed = fixed_time()
    if fixed is None:   # unset, or not a number: the hooks read the real clock
        return None
    return {"finding": f"the hooks' clock is fixed at {fixed:.0f} by DOVESTAR_NOW, a setting for tests: every time "
                       "the guards store is the same, so the stall rule and the sprint's minutes don't measure, and "
                       "the review guards block.",
            "fix": "unset DOVESTAR_NOW in the environment Claude Code starts with (its settings' env, or the launching "
                   "shell), then start a new session"}


@check()
def hooks_wired(ctx):
    why = known(ctx, "gitHooks", lambda: git_hooks_installed(ctx.project_dir))
    if not why:
        return None
    return {"finding": f"the project's checks do not run from hooks: {why}.",
            "fix": "install the project's hooks with the one command its contributing guide documents"}


def stage_rules():
    """{stage name: whether its event can deny a call}."""
    stages = read_json(os.path.join(HERE, "stages.json"), {}).get("stages", [])
    return {st["name"]: st.get("canBlock", True) for st in stages}


def guard_mode_problems(ctx):
    """What the profile's Guard modes get wrong: a name that is no check, a block where the stage can't deny a call,
    and the blocking guards that have no line (those run as warn until a line says block)."""
    modes = ctx.profile.get("guardModes") or {}
    known_checks = everything()
    found = [f"the guard mode names {c}, which is no check" for c in modes if c not in known_checks]
    try:
        guards = (read_json(guards_path(), {}) or {}).get("guards", [])
    except (OSError, ValueError):
        return found
    can_block = stage_rules()
    for guard in guards:
        mode = modes.get(guard["check"], {}).get("mode")
        if mode == "block" and not can_block.get(guard["stage"], True):
            found.append(f"the guard mode sets {guard['check']} to block, but its stage ({guard['stage']}) cannot "
                         "deny anything")
    followed = ctx.profile.get("practices") or {}
    from_start = ctx.defaults.get("blockFromStart", [])   # these block with no line: nothing to set
    unset = [g["check"] for g in guards
             if g["mode"] == "block" and g["check"] in known_checks and known_checks[g["check"]].override
             and g["check"] not in modes and g["check"] not in from_start
             and (g.get("priority") == "Core" or followed.get(g["card"]))]
    if unset and unset_list_is_new(ctx, unset):
        found.append("no Guard modes line for " + ", ".join(unset) + " (each warns until a line sets it to block)")
    return found


def unset_list_is_new(ctx, unset):
    """Whether this list of guards without a Guard modes line differs from the one last reported for the project (its
    hash is kept in integrity.json): the same list is not reported at every session start."""
    path = os.path.join(data_folder(), "integrity.json")
    stored = read_json(path, {}) or {}
    seen = stored.get("unsetModes") if isinstance(stored.get("unsetModes"), dict) else {}
    digest = hashlib.sha256("\n".join(sorted(unset)).encode()).hexdigest()
    if seen.get(ctx.project_dir) == digest:
        return False
    with contextlib.suppress(OSError):   # then it is reported again next time
        write_json(path, {**stored, "unsetModes": {**seen, ctx.project_dir: digest}})
    return True


@check()
def profile_health(ctx):
    profile = ctx.profile
    origin = profile.get("from") if profile else None
    if not profile or (origin and "file" not in origin.values()):
        return None   # no overrides file: the built-in and detected values are no profile to correct
    unread = (profile.get("caps") or {}).get("unread") or []
    found = [f"the Caps line {line!r} is none of the settings skill's Advanced settings" for line in unread]
    if origin and all(key in ("caps", "models") for key, layer in origin.items() if layer == "file"):
        # only a few settings of the owner's: not a profile that should list its checks and modes
        return {"finding": "the overrides file has problems: " + "; ".join(found) + ".",
                "fix": "correct them in the file"} if found else None
    if not profile.get("commandsByPath") and not profile.get("fullCommands"):
        found.append("it lists no checks")
    for section in ("deliveryTools", "deliveryCommands"):
        for pattern in profile.get(section) or []:
            try:
                re.compile(pattern)
            except re.error:
                found.append(f"{pattern!r} under {section} is not a valid pattern")
    rows = profile.get("extraAudit") or []
    found += [f"the extra audit row {row!r} is not 'label | expression | glob'" for row in rows if " | " not in row]
    found += guard_mode_problems(ctx)
    if not found:
        return None
    return {"finding": "the profile has problems: " + "; ".join(found) + ".", "fix": "correct them in the profile"}


@check()
def snapshot_restored(ctx):
    source = ctx.event.source
    if source not in ("compact", "resume"):
        return None
    try:
        with open(snapshot_path(ctx), encoding="utf-8") as f:
            return {"note": "Dovestar: the snapshot saved before the last compaction:\n" + f.read()}
    except OSError:
        if source == "compact":
            return {"finding": "no snapshot was saved before this compaction, so the plan and open points were "
                               "not restored.",
                    "fix": "read the plan file and the open-points file named in the reminder"}
    return None
