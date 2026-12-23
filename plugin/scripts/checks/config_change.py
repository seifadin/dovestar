"""Checks of the config-change stage: when a settings file of the host changes during a session (ConfigChange). A stop
here skips the reload, so the running session keeps its settings; the file keeps its new text. The host shows nobody
what this stage says, so it is kept in the state and said at the next message or batch (guard_engine.py)."""
import hosts

from checks import check


def settings_say(host, path):
    """What a settings file says for and against the guards, as the state keeps it."""
    return {"loosens": host.loosened(path), "protects": host.protects(path)}


@check()
def settings_not_loosened(ctx):
    """A settings file that starts to turn the guards off, or a limit they count on, while a session runs: the hooks,
    this plugin, a variable the guards or git's push setting read, the sandbox (turned off, or opened to every folder,
    every host or a program that runs anything; a narrower opening, such as one folder or one tool, is not judged). What
    the file already said when the session started is not new. It can't tell who changed the file. A policy the
    administrator sends is not judged: the host lets nothing stop it. A permission rule taken out is not judged: no
    guard counts on one."""
    host = hosts.current()
    paths = [ctx.event.changed_file] if ctx.event.changed_file else host.settings_files(ctx.project_dir)
    new = []
    for path in paths:
        known, says = ctx.state["settings"].get(path) or {}, settings_say(host, path)
        found = [phrase for phrase in says["loosens"] if phrase not in known.get("loosens", [])]
        found += [f"{kept} is no longer set" for kept in known.get("protects", []) if kept not in says["protects"]
                  and not any(phrase.startswith(kept.split(".")[0]) for phrase in found)]
        new += [f"{path}: {phrase}" for phrase in found]
        if ctx.mode == "warn" or not found:   # taken on; a stopped change is said again until it is undone
            ctx.state["settings"][path] = says
    if not new:
        return None
    finding = f"a settings file changed during the session and loosens the guards: {'; '.join(new)}."
    kept = "The running session keeps its earlier settings; the next one would take these." \
        if ctx.mode == "deny" else "The session goes on with them."
    ctx.state["notices"].append(f"Dovestar settings_not_loosened: {finding} {kept} Suggested fix: undo the "
                                "change, unless the work owner made it himself; tell him either way.")
    return {"finding": finding, "fix": "undo the change, unless the work owner made it himself"}
