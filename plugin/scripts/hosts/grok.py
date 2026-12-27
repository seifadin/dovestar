"""The adapter of Grok Build's terminal tool (grok; its source is xai-org/grok-build; seen in 1.0.116). Its hooks take
Claude Code's shape and answers, with these differences:

  - its tools have names of their own, and from 2.0 also Cursor's; a server's tool is server__tool;
  - what the hooks of the session's start and of the work owner's message say is thrown away: it is kept, and told with
    the result of the next call (the stage `carried`);
  - an agent's calls carry the agent's own id as the session, and its type: the start of the agent, a hook of its own,
    says which chat it belongs to;
  - Grok's own messages (a task has finished, a timer fired) come to the hook of the work owner's message too: the
    message's id says so;
  - an input over 128 KB comes cut off, as text;
  - of a stop, the model is shown the first line, and of that the first 256 characters (its source: runner/command.rs):
    a longer one is kept in a file, and the line names it;
  - a hook that fails lets the call through: only a stop that is given holds."""
import contextlib
import hashlib
import json
import os
import re

from hook_support import data_folder

from hosts import plain
from hosts.plain import (  # noqa: F401 - the port's answers that this host shares with the others
    FILE_TOOLS,
    HANDOVER_TOOLS,
    KNOWS_LEVELS,
    MAIN_SHELL,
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
    version,
    with_command,
    writes_handoff,
)

NAME = "Grok Build"
WIRING = ("hooks", "grok.json")
ABSENT = ("tool-batch", "config-change", "turn-failed")   # the stages it has no hook for, or none that says enough
UNHEARD = ("SessionStart", "UserPromptSubmit", "PreCompact", "SubagentStop")
CARRIES = LOADS_AGENTS = True
START_NOTE = None
PUSHES_OFF = "on"
UNSEEN = "text sent to a shell that already runs, and the agents that a workflow starts"
SHOWN = 256   # of a stop, in characters
STOPS_KEPT = 20   # files with the whole of one, the latest
MESSAGE_TOOLS = ("send_subagent_message",)
TOOLS = {"run_terminal_command": "Bash", "run_terminal_cmd": "Bash", "bash": "Bash", "monitor": "Monitor",
         "write": "Write", "search_replace": "Edit", "edit": "Edit", "hashline_edit": "Edit", "apply_patch": "Edit",
         "spawn_subagent": "Agent", "skill": "Skill", **plain.CURSOR_TOOLS}
QUIET = (r"read|read_file|list_dir|glob|grep|grep_files|hashline_(?:read|grep)|web_(?:search|fetch)|search_tool|lsp"
         r"|todo_?write|get_\w+|wait_tasks|kill_\w+|scheduler_\w+|workflow|(?:enter|exit)_plan_mode|ask_user_question"
         r"|update_goal|memory_\w+|image_\w+|reference_to_video|send_subagent_message|" + plain.CURSOR_QUIET)
# How the id of a message that Grok wrote itself starts (its PromptOrigin).
OWN_MESSAGE = re.compile(r"(?:task-completed|subagent-completed|workflow-completed|parent-agent-message|parent-message"
                         r"|notifications|goal-summary|goal-classifier-nudge|scheduler-fired|plan-resume)-")
AGENT_ID = re.compile(r"(?m)^subagent_id: (\S+)")


class Event(plain.Event):
    names_agents = True


def concerns(entry, event):
    """Also not the work owner's: a message Grok wrote itself. An agent's compaction is not the chat's."""
    if entry["name"] == "compaction" and event.agent_id:
        return False
    if entry["name"] == "prompt" and OWN_MESSAGE.match(event.prompt_id or ""):
        return False
    return plain.concerns(entry, event)


def began(data):
    plain.keep_parent(data.get("subagentId"), data.get("sessionId"))


def read(data):
    given, tool = data.get("tool_input"), data.get("tool_name")
    if isinstance(given, str) and data.get("toolInputTruncated"):
        given = plain.readable(given) if TOOLS.get(tool) in ("Write", "Edit") else given
    session, role = data.get("session_id"), data.get("subagentType")
    its_own = role or data.get("hook_event_name") == "PreCompact"   # that one doesn't name an agent's type
    chat = plain.chat_of(session) if its_own else session
    agent = session if role or chat != session else None
    shaped = {**data, "tool_input": given, "tool_name": named(tool), "prompt_id": data.get("promptId"),
              "agent_type": role, "agent_id": agent, "session_id": chat,
              "stray": () if agent and chat == session else None}   # an agent whose start was not kept
    files = ()
    if tool in plain.CURSOR_TOOLS and isinstance(given, dict):
        shaped["tool_input"] = given = {plain.CURSOR_FIELDS.get(k, k): v for k, v in given.items()}
        shaped["cwd"] = plain.folder(given, data.get("cwd"))
    if shaped["tool_name"] == "Agent" and isinstance(given, dict):
        shaped["tool_input"] = {**given, "run_in_background": given.get("background") is not False}
    elif tool == "apply_patch" and isinstance(given, dict):
        files = plain.patched(given.get("patch"))
        shaped["tool_input"] = {"file_path": files[0][0], "content": files[0][1]} if files else {}
    elif tool == "hashline_edit" and isinstance(given, dict) and "edits" in given:
        shaped["tool_input"] = {**given, "content": json.dumps(given.get("edits"), ensure_ascii=False)}
    result = data.get("toolResult")
    if isinstance(result, dict):
        shaped["tool_response"] = answered(result)
        if result.get("type") == "SubagentCompleted":   # it was waited for
            shaped["tool_input"] = {**(given if isinstance(given, dict) else {}), "run_in_background": False}
    return Event(shaped, given, files)


def named(tool):
    """The tool's name as the guards know it."""
    if not isinstance(tool, str) or tool in TOOLS:
        return TOOLS.get(tool, tool)
    return f"mcp__{tool}" if "__" in tool else tool


def answered(result):
    """What a call gave back: its text, a command's exit code, and the id of the agent it started."""
    text = next((result[k] for k in ("output_for_prompt", "text", "output") if isinstance(result.get(k), str)), "")
    began_as = AGENT_ID.search(text) if result.get("type") == "Text" else None
    return {"stdout": text, "exit_code": result.get("exit_code"),
            "agentId": result.get("subagent_id") or (began_as[1] if began_as else None)}


def reply(entry, denial, text, shown=None):
    whole = f"{denial}\n{text}" if denial and text else denial or ""
    if len(whole) > SHOWN or "\n" in whole:
        with contextlib.suppress(OSError):
            where = in_full(whole)
            denial, text = f"Dovestar stopped this. Read the reason in full now: {where} It starts: {denial}", ""
    return plain.reply(entry, denial, text, shown)


def in_full(text):
    """The file that holds the whole of a stop's reason."""
    folder = os.path.join(data_folder(), "stops")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, hashlib.sha256(text.encode(errors="replace")).hexdigest()[:12] + ".txt")
    with open(path, "w", encoding="utf-8", errors="replace") as f:
        f.write(text + "\n")
    for old in sorted(os.scandir(folder), key=written_at)[:-STOPS_KEPT]:
        with contextlib.suppress(OSError):   # another call may have removed it: the reason is kept all the same
            os.remove(old.path)
    return path


def written_at(file):
    try:
        return file.stat().st_mtime
    except OSError:
        return 0


def telling(event, data, text):
    if event.agent_id or data.get("hook_event_name") != "PostToolUse":
        return ""
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}},
                      ensure_ascii=False) + "\n"


def sends_nothing(tool, given=None):
    return plain.quiet(tool, given, QUIET)
