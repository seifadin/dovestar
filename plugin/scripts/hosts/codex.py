"""The Codex adapter (OpenAI's Codex CLI and app): its hooks take Claude Code's shape, with these differences, read in
its source (codex-rs/hooks, codex-rs/core/src/tools) and seen in Codex 0.180.0:

  - a file is written with apply_patch, whose one patch can change several files; a patch given in a shell command
    comes as a call of its own beside that command's;
  - an agent is started with spawn_agent, which knows no agent of a plugin's: the brief's "Role:" line names it;
  - a turn has an id, a message has none of its own;
  - there is no hook after a batch of calls, for a changed settings file, or for a turn ended by the usage limit;
  - text sent to a shell that already runs (write_stdin) comes to no hook."""
import json
import re

from hosts import plain
from hosts.plain import (  # noqa: F401 - the port's answers that this host shares with the others
    CARRIES,
    FILE_TOOLS,
    HANDOVER_TOOLS,
    KNOWS_LEVELS,
    LOADS_AGENTS,
    MAIN_SHELL,
    SHELL_TOOLS,
    began,
    concerns,
    forced_effort,
    judges_call,
    keeps_record,
    loosened,
    policy,
    process,
    protects,
    sandbox,
    settings_files,
    turns,
    typed,
    usage,
    variables_file,
    version,
    writes_handoff,
)

NAME = "Codex"
WIRING = ("hooks", "codex.json")
ABSENT = ("tool-batch", "config-change", "turn-failed")   # the stages it has no hook for
UNHEARD = ("PreCompact", "SubagentStop")   # plain text is ignored at the first, and an error at the second
UNSEEN = "text sent to a shell that already runs (write_stdin)"
PUSHES_OFF = "asked"   # it takes a changed command only with an allowance: see with_command
START_NOTE = ("In Codex the plugin's agents are not loaded. To give a role to an agent, start spawn_agent with a brief "
              "that has the line \"Role: <role>\" and tells it to read {root}/agents/<role>.md first and to follow it. "
              "No agent can judge a yes given in other words here: ask the user for a plain yes to the plan.")
MESSAGE_TOOLS = ("send_input", "send_message", "followup_task")
QUIET = (r"apply_patch|spawn_agent|write_stdin|update_plan|view_image|web_search|webrun|tool_search|sleep|wait"
         r"|wait_agent|close_agent|resume_agent|interrupt_agent|stop_agent|send_input|send_message|followup_task"
         r"|send_message_to_user_async|request_user_input\w*|request_permissions|request_plugin_install|\w+_goals?"
         r"|new_context|curr_time|environment_info|wait_for_environment|skills(?:read|list)|(?:list|read|get)_\w+")
# Codex writes a tool's group and its name together, with nothing between ("multi_agent_v1send_input"); the group of the
# agent tools can be named in its settings. A server's tool keeps its "mcp__server__name".
GROUPS = ("functions", "clock", "additional_context", "message_user", "mcp_utils", "permissions")
AGENT_TOOL = re.compile(r"(?!mcp__)\w*?((?:spawn|wait|close|resume|interrupt|stop)_agent|list_agents|send_input"
                        r"|send_message|followup_task)")


def ours(kind):
    """An agent's type when it is one of Dovestar's. Its own ("default", "worker", "explorer") and the user's are not,
    whatever their name: the brief says the role."""
    return kind if isinstance(kind, str) and kind.startswith("dovestar:") else None


def reply(entry, denial, text, shown=None):
    return plain.reply(entry, denial, "" if entry["event"] in UNHEARD and not denial else text, shown)


def with_command(answer, event, command):
    """Codex takes a changed command only beside "allow". Its sandbox still holds then; whether the user's own rules
    that forbid a command do was not settled by a trial, so this is off until he turns it on (decision 0063)."""
    return plain.with_command(answer, event, command, permissionDecision="allow")


def named(tool):
    """A tool's name without its group."""
    ours = AGENT_TOOL.fullmatch(tool)
    if ours:
        return ours[1]
    group = next((g for g in GROUPS if tool.startswith(g) and tool != g), "")
    return tool[len(group):]


def text_of(items):
    """The text of a brief given as a list of items."""
    return "\n".join(i["text"] for i in items if isinstance(i, dict) and isinstance(i.get("text"), str)) \
        if isinstance(items, list) else ""


def read(data):
    given = data.get("tool_input")
    fields, tool, files = given if isinstance(given, dict) else {}, data.get("tool_name"), ()
    tool = named(tool) if isinstance(tool, str) else tool
    shaped = {**data, "tool_name": tool, "prompt_id": data.get("turn_id")}
    shaped["agent_type"] = ours(data.get("agent_type"))
    if tool == "apply_patch":
        files = plain.patched(fields.get("command"))
        path, text = files[0] if files else (None, "")
        shaped.update(tool_name="Edit", tool_input={"file_path": path, "content": text})
    elif tool == "spawn_agent":
        brief = fields.get("message") if isinstance(fields.get("message"), str) else text_of(fields.get("items"))
        role = plain.role_in(brief) or ours(fields.get("agent_type"))
        shaped.update(tool_name="Agent", tool_response=answered(data.get("tool_response")), tool_input={
            "prompt": brief, "subagent_type": role, "model": fields.get("model"),
            "effort": fields.get("reasoning_effort"), "description": fields.get("task_name"),
            "run_in_background": True})   # the call returns at once; the agent's end is a hook of its own
    return plain.Event(shaped, given, files)


def answered(response):
    """What starting an agent gave back, with its id where Claude Code has it."""
    try:
        found = json.loads(response) if isinstance(response, str) else response
    except ValueError:
        return response
    return {**found, "agentId": found.get("agent_id")} if isinstance(found, dict) else response


def sends_nothing(tool, given=None):
    return plain.quiet(named(tool), given, QUIET)
