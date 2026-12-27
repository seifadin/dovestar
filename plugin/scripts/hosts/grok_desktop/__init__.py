"""The adapter of Grok Build's desktop app, which was Cursor until 2026-11-30 and still names its files and fields so.
Written from its reference (docs.grok.com/build/agents-window/hooks) and from what others recorded in it (decision
0060). Not tried in the app itself, only in Grok Build's terminal tool, which can run the same hooks file. The
differences:

  - its Agents Window runs no hook of a plugin: setup.py puts them where both windows run them;
  - a stop is JSON with exit 0, and its reason reaches the model as agent_message;
  - before a call, and at the start of the session, a hook can't tell the model anything; at the work owner's message
    it can in one of the windows: what it had to say is kept too, and told with the result of the next call (the stage
    `carried`);
  - a server's tool comes to a hook of its own, beforeMCPExecution, which names the server;
  - an agent's calls carry an id of their own that nothing else names, and an agent has no message of its own: see
    follow."""
import contextlib
import json
import os
import time

from hook_support import chat_file, data_folder, locked, read_json

from hosts import plain, port
from hosts.plain import (  # noqa: F401 - the port's answers that this host shares with the others
    FILE_TOOLS,
    HANDOVER_TOOLS,
    KNOWS_LEVELS,
    MAIN_SHELL,
    MESSAGE_TOOLS,
    SHELL_TOOLS,
    forced_effort,
    judges_call,
    keep,
    keeps_record,
    loosened,
    policy,
    process,
    protects,
    sandbox,
    settings_files,
    take,
    turns,
    typed,
    usage,
    variables_file,
    writes_handoff,
)

NAME = "Grok Build's desktop app"
WIRING = ("hooks", "grok-desktop.json")
ABSENT = ("tool-batch", "config-change", "turn-failed")   # the stages it has no hook for
EVENTS = {"SessionStart": "sessionStart", "UserPromptSubmit": "beforeSubmitPrompt", "PreToolUse": "preToolUse",
          "PostToolUse": "postToolUse", "SubagentStop": "subagentStop", "PreCompact": "preCompact"}
UNHEARD = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PreCompact", "SubagentStop")
CARRIES = LOADS_AGENTS = True
START_NOTE = None
UNSEEN = "text sent to a shell that already runs (WriteShellStdin), and an agent that can't be placed"
PUSHES_OFF = "asked"   # its reference names updated_input, and no more: not tried


HEARD = 12 * 3600   # seconds: an agent nobody can place may be of a chat that was heard from within them
KNOWN = 200   # how many chats and agents of a project's folder are kept, the latest


def concerns(entry, event):
    """A server's tool is judged at its own hook, which names the server."""
    return not (event.tool or "").startswith("MCP:") and plain.concerns(entry, event)


def began(_data):
    """Not wired: the hook of an agent's start was not seen to fire everywhere, and names nothing more than the call."""


def follow(data, own, project):
    """(chat, role, stray) of a call. A chat of the work owner's is known by its start or his message, which an agent
    doesn't have; one taken for an agent before is his again then. A call by another id, while one chat in this folder
    waits for the agents it started, is by one of those; of what role, only when all that wait have the same. In any
    other case the id is judged as a chat of its own, and stray names the chats lately heard from here (awake.py)."""
    event, tool = data.get("hook_event_name"), data.get("tool_name")
    path = notes_file(project)
    notes = known(path)
    owned, waiting, agents = notes["chats"], notes["waiting"], notes["agents"]
    if event in ("beforeSubmitPrompt", "sessionStart"):
        owned = {**{k: v for k, v in owned.items() if k != own}, own: time.time()}
        waiting = {k: v for k, v in waiting.items() if v[0] != own}
        agents = {k: v for k, v in agents.items() if k != own}
    elif event == "subagentStop":
        waiting = {k: v for k, v in waiting.items() if k != data.get("subagent_id")}
    elif event == "preToolUse" and not {own} & {*owned, *agents} and len({chat for chat, _ in waiting.values()}) == 1:
        roles = {role for _, role in waiting.values()}
        first = next(iter(waiting))
        agents = {**agents, own: [waiting[first][0], roles.pop() if len(roles) == 1 else None]}
        waiting = {k: v for k, v in waiting.items() if k != first or agents[own][1] is None}
    chat, role = agents.get(own, (own, None))
    if event == "preToolUse" and tool == "Task" and own not in agents:   # also one whose message was not seen
        owned = {**owned, own: time.time()}
    if event == "preToolUse" and tool == "Task":
        given = loaded(data.get("tool_input"))
        role_given = (given.get("subagent_type") or given.get("agent_type")) if isinstance(given, dict) else None
        waiting = {**waiting, str(data.get("tool_use_id")): [chat, role_given]}
    now = {"chats": latest(owned), "waiting": waiting, "agents": latest(agents)}
    if now != notes:
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump(now, f)
        os.replace(path + ".new", path)
    lately = tuple(k for k, heard in owned.items() if time.time() - heard < HEARD)
    return chat, role, None if {own} & {*owned, *agents} else lately or None


PAIRS = ([str, str], [str, type(None)])   # a chat, and the role of an agent of it


def notes_file(project):
    return chat_file(os.path.join(data_folder(), "agents"), project, ".json")


def known(path):
    """The notes of a project's folder; a file that holds anything else starts anew."""
    try:
        found = read_json(path, {})
    except (OSError, ValueError):
        found = {}
    found = found if isinstance(found, dict) else {}
    kept = {key: found.get(key) if isinstance(found.get(key), dict) else {} for key in ("chats", "waiting", "agents")}
    pairs = {key: {k: v for k, v in kept[key].items() if isinstance(v, list) and [type(one) for one in v] in PAIRS}
             for key in ("waiting", "agents")}
    return {"chats": {k: v for k, v in kept["chats"].items() if isinstance(v, (int, float))}, **pairs}


def latest(notes):
    return dict(list(notes.items())[-KNOWN:])


def loaded(value):
    """A value that comes as JSON text, or as it is."""
    try:
        return json.loads(value) if isinstance(value, str) else value
    except ValueError:
        return value


def read(data):
    given, tool = loaded(data.get("tool_input")), data.get("tool_name")
    own = data.get("conversation_id") or data.get("session_id")
    roots = data.get("workspace_roots")
    project = roots[0] if isinstance(roots, list) and roots else None
    chat, role, stray = own, None, None
    with contextlib.suppress(OSError):   # no notes can be kept: each id is a chat of its own, an agent's too
        if own:
            with locked(notes_file(project)):
                chat, role, stray = follow(data, own, project)
    shaped = {**data, "session_id": chat,
              "tool_name": plain.CURSOR_TOOLS.get(tool, tool) if isinstance(tool, str) else tool,
              "agent_id": data.get("subagent_id") or (own if chat != own else None),
              "agent_type": data.get("subagent_type") or role, "prompt_id": data.get("generation_id"),
              "cwd": data.get("cwd") or project, "stray": stray}
    if data.get("hook_event_name") == "beforeMCPExecution":
        shaped["tool_name"] = f"mcp__{data.get('mcp_server_name') or 'unknown'}__{tool}"
    if isinstance(given, dict):
        shaped["tool_input"] = {plain.CURSOR_FIELDS.get(k, k): v for k, v in given.items()}
        shaped["cwd"] = plain.folder(given, shaped["cwd"])
        if tool == "Task":   # its end is a hook of its own, but one in the background was seen to have none
            shaped["tool_input"]["run_in_background"] = given.get("run_in_background") is not False
    result = loaded(data.get("tool_output"))
    if isinstance(result, dict):
        shaped["tool_response"] = {**result, "exit_code": result.get("exitCode", result.get("exit_code"))}
    elif result is not None:
        shaped["tool_response"] = {"stdout": str(result), "exit_code": None}
    return plain.Event(shaped, given)


def reply(entry, denial, text, shown=None):
    if denial:
        said = f"{denial}\n{text}" if text else denial
        return port.Reply(json.dumps({"permission": "deny", "user_message": denial, "agent_message": said},
                                     ensure_ascii=False) + "\n", "", 0)
    if text and (entry["event"] not in UNHEARD or entry["event"] == "UserPromptSubmit"):
        return port.Reply(json.dumps({"additional_context": text}, ensure_ascii=False) + "\n", "", 0)
    return port.Reply("", "", 0)


def with_command(answer, event, command):
    changed = plain.new_input(event, command)
    said = json.loads(answer.out) if answer.out.strip() else {}
    return answer if changed is None else \
        port.Reply(json.dumps({**said, "updated_input": changed}, ensure_ascii=False) + "\n", "", 0)


def telling(event, data, text):
    if event.agent_id or data.get("hook_event_name") != "postToolUse":
        return ""
    return json.dumps({"additional_context": text}, ensure_ascii=False) + "\n"


def version():
    return ""


def sends_nothing(tool, given=None):
    return plain.quiet(tool, given, plain.CURSOR_QUIET)
