"""The Antigravity adapter: its app from 2.39.0 and its terminal tool from 1.6.1, through the portable hooks of the open
Agent Plugins format, version 1.1.0 (antigravity.google/docs/build-plugins). Written from that documentation; not tried
in Antigravity itself. The differences:

  - a hook is never told by its exit code: a stop is JSON with exit 0, and a hook that fails lets the call through;
  - a hook can't choose its tools, so one script asks the stages that a tool needs (guard-call.sh);
  - what a hook before a call has to say reaches the model only when it stops the call: a note is kept for the next
    message (UNHEARD);
  - there is no hook for an agent's end or a compaction, and a call that an agent makes is not told from the main
    session's; one call can start several agents, whose work goes on after it;
  - how a command ended is not told;
  - a hook can't change a command, so git's own pushes stay on there (pushes_off.py)."""
import json
import os
import re

from hosts import plain, port
from hosts.plain import (  # noqa: F401 - the port's answers that this host shares with the others
    CARRIES,
    FILE_TOOLS,
    HANDOVER_TOOLS,
    KNOWS_LEVELS,
    MAIN_SHELL,
    PUSHES_OFF,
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
    with_command,
    writes_handoff,
)

NAME = "Antigravity"
WIRING = ("..", "hooks.json")   # it is read at the top of the plugin, which is the repository here
ABSENT = ("tool-batch", "config-change", "turn-failed", "agent-stop", "compaction")   # the stages it has no hook for
UNHEARD = ("PreToolUse",)
LOADS_AGENTS = False
UNSEEN = "text sent to a command that already runs, how a command ended, and which call an agent makes"
START_NOTE = ("In Antigravity the plugin's agents are not loaded. To give a role to an agent, start invoke_subagent "
              "with a Prompt that has the line \"Role: <role>\" and tells it to read {root}/agents/<role>.md first and "
              "to follow it. No agent can judge a yes given in other words here: ask the user for a plain yes to the "
              "plan. An agent's role counts as done from its start, so wait for its result before you hand anything "
              "over.")
MESSAGE_TOOLS = ("send_message",)
# The names in its documentation, and those that its versions before had.
TOOLS = {"run_command": "Bash", "write_file": "Write", "write_to_file": "Write", "edit_file": "Edit",
         "replace_file_content": "Edit", "multi_replace_file_content": "Edit", "invoke_subagent": "Agent"}
FIELDS = {"CommandLine": "command", "Path": "file_path", "TargetFile": "file_path", "Content": "content",
          "CodeContent": "content", "Replacement": "new_string", "ReplacementContent": "new_string",
          "Target": "old_string", "TargetContent": "old_string"}
# A server's tool that is always loaded is mcp_<server>_<tool>: the server's name ends with the part that names a known
# service, else with its first part.
SERVER_TOOL = re.compile(rf"mcp_((?:[^_]+_)*?[^_]*(?:{plain.SITES})[^_]*|[^_]+)__?(.+)", re.IGNORECASE)
QUIET = (r"read_\w+|view_\w+|list_\w+|find_by_name|grep_search|codebase_search|search_web|command_status|manage_\w+"
         r"|schedule|define_subagent|send_message|ask_question|generate_image|browser_\w+")


def read(data):
    given, tool = data.get("tool_input"), data.get("tool_name")
    fields = {FIELDS.get(k, k): v for k, v in given.items()} if isinstance(given, dict) else {}
    shaped, inputs = {**data, "tool_name": TOOLS.get(tool, tool) if isinstance(tool, str) else tool}, []
    if tool == "multi_replace_file_content":
        fields["content"] = json.dumps(fields.get("ReplacementChunks"), ensure_ascii=False)
    elif tool == "edit_file" and fields.get("Edits"):
        fields["content"] = json.dumps(fields["Edits"], ensure_ascii=False)
    elif tool == "invoke_subagent":
        inputs = [started(one) for one in fields.get("Subagents") or [] if isinstance(one, dict)] or [started(fields)]
        fields = inputs[0]
    elif tool == "call_mcp_tool":
        shaped["tool_name"] = f"mcp__{fields.get('ServerName')}__{fields.get('ToolName')}"
        fields = fields.get("Arguments") if isinstance(fields.get("Arguments"), dict) else {}
    elif isinstance(tool, str) and SERVER_TOOL.fullmatch(tool):
        shaped["tool_name"] = "mcp__" + "__".join(SERVER_TOOL.fullmatch(tool).groups())
    if tool == "run_command" and isinstance(fields.get("Cwd"), str) and isinstance(data.get("cwd"), str):
        shaped["cwd"] = os.path.normpath(os.path.join(data["cwd"], fields["Cwd"]))
    if isinstance(given, dict):
        shaped["tool_input"] = fields
    if "tool_result" in data:
        result = data["tool_result"]
        said = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
        shaped["tool_response"] = {"stdout": said, "exit_code": None}
    return plain.Event(shaped, given, inputs=inputs)


def started(one):
    """What one agent is given, as Claude Code's Agent tool has it."""
    brief = one.get("Prompt") if isinstance(one.get("Prompt"), str) else ""
    return {"prompt": brief, "subagent_type": plain.role_in(brief), "description": one.get("Role")}


def reply(entry, denial, text, shown=None):
    if denial:
        said = {"decision": "deny", "reason": f"{denial}\n{text}" if text else denial}
        return port.Reply(json.dumps(said, ensure_ascii=False) + "\n", "", 0)
    if text and entry["event"] not in UNHEARD:
        return port.Reply(json.dumps({"additional_context": text}, ensure_ascii=False) + "\n", "", 0)
    return port.Reply("", "", 0)   # nothing at all: an empty object is no valid answer


def sends_nothing(tool, given=None):
    return plain.quiet(tool, given, QUIET)
