"""Put Dovestar into Grok Build's desktop app (once Cursor), or take it out (decision 0060):

    python3 setup.py install|remove

The app takes a plugin for one person from a folder, and its Agents Window runs no hook of a plugin, only those of the
person's own hooks file. So this copies the plugin's folder, and moves its hooks from there into that file, where both
windows run them, once. Other hooks in the file stay, and the file as it was is kept beside it. Run it again to update.
For an app that runs the hooks of plugins in both windows, the folder alone will do: it holds them as they are."""
import json
import os
import shutil
import sys

SOURCE = os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)), *[os.pardir] * 3))
WIRING = os.path.join("hooks", "grok-desktop.json")
HOME = os.path.join(os.path.expanduser("~"), ".cursor")
PLUGIN = os.path.join(HOME, "plugins", "local", "dovestar")
HOOKS = os.path.join(HOME, "hooks.json")
KEPT = HOOKS + ".before-dovestar"
IN_PLUGIN, IN_HOME = "${CURSOR_PLUGIN_ROOT}", "$HOME/.cursor/plugins/local/dovestar"


def stop(reason):
    sys.exit(f"Dovestar: not done: {reason}.")


def read(path, missing=None):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        return missing
    except ValueError as error:
        return stop(f"{path} can't be read as JSON ({error})")


def write(path, data):
    """Whole or not at all: the app may read the file at any moment."""
    path = os.path.realpath(path)   # a hooks file that is a link stays one
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    if os.path.exists(path):
        shutil.copymode(path, path + ".new")
    os.replace(path + ".new", path)


def others(found):
    """The hooks in the person's file that are not Dovestar's, by event."""
    kept = {event: [one for one in given if IN_HOME not in str(one.get("command"))] for event, given in found.items()}
    return {event: given for event, given in kept.items() if given or not found[event]}


def person_hooks():
    """The person's hooks file, or a stop: one that can't be read is never written over."""
    data = read(HOOKS, {"version": 1, "hooks": {}})
    hooks = data.get("hooks", {}) if isinstance(data, dict) else None
    if not isinstance(hooks, dict) or not all(isinstance(g, list) and all(isinstance(o, dict) for o in g)
                                              for g in hooks.values()):
        stop(f"{HOOKS} is not a hooks file")
    return {"version": 1, **data, "hooks": hooks}


def clear_folder():
    if os.path.islink(PLUGIN) or not os.path.isdir(PLUGIN):
        if os.path.lexists(PLUGIN):
            stop(f"{PLUGIN} is a link or a file: remove it first")
        return
    if (read(os.path.join(PLUGIN, ".cursor-plugin", "plugin.json"), {}) or {}).get("name") != "dovestar":
        stop(f"{PLUGIN} is not Dovestar's: move it away first")
    shutil.rmtree(PLUGIN)


def install():
    if os.path.realpath(PLUGIN) == SOURCE:
        stop("this is the installed copy: run the one in the repository's folder")
    wiring, data = read(os.path.join(SOURCE, WIRING)), person_hooks()
    os.makedirs(HOME, exist_ok=True)
    if not os.access(os.path.dirname(os.path.realpath(HOOKS)), os.W_OK):   # before anything is copied
        stop(f"{HOOKS} can't be written")
    clear_folder()
    shutil.copytree(SOURCE, PLUGIN, ignore=shutil.ignore_patterns("__pycache__"))
    write(os.path.join(PLUGIN, WIRING), {**wiring, "hooks": {}})
    hooks = others(data["hooks"])
    if os.path.exists(HOOKS) and hooks == data["hooks"]:   # without Dovestar's: as the person has it now
        shutil.copy(HOOKS, KEPT)
    for event, given in wiring["hooks"].items():
        ours = [{**one, "command": one["command"].replace(IN_PLUGIN, IN_HOME)} for one in given]
        hooks[event] = hooks.get(event, []) + ours
    write(HOOKS, {**data, "hooks": hooks})
    return f"Dovestar is in {PLUGIN}, and its hooks are in {HOOKS}. In the app, run \"Developer: Reload Window\"."


def remove():
    data = person_hooks()
    if os.path.exists(HOOKS):
        write(HOOKS, {**data, "hooks": others(data["hooks"])})
    clear_folder()
    return f"Dovestar is out of {PLUGIN} and {HOOKS}."


def main(args):
    steps = {"install": install, "remove": remove}
    if len(args) != 1 or args[0] not in steps:
        print("usage: python3 setup.py install|remove", file=sys.stderr)
        return 2
    try:
        print(steps[args[0]]())
    except (OSError, ValueError) as error:
        stop(error)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
