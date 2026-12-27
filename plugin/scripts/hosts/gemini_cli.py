"""The Gemini CLI adapter: its hooks (docs/hooks/reference.md of google-gemini/gemini-cli; seen in 0.74.1) have names of
their own, and stdout may hold nothing but JSON:

  - BeforeAgent is the work owner's message, BeforeTool and AfterTool a call, PreCompress a compaction; there is no
    hook for an agent's end, a batch of calls, a changed settings file or the usage limit;
  - what a hook before a call has to say reaches the model only when it stops the call: a note is kept for the next
    message (UNHEARD);
  - the plugin's agents are not loaded (their tool names are Claude Code's): an agent of its own is given the role by
    the brief's "Role:" line; a call that an agent makes is not told from the main session's."""
import json
import os
import re
import sys

from hosts import plain, port
from hosts.plain import (  # noqa: F401 - the port's answers that this host shares with the others
    CARRIES,
    FILE_TOOLS,
    HANDOVER_TOOLS,
    KNOWS_LEVELS,
    LOADS_AGENTS,
    MAIN_SHELL,
    MESSAGE_TOOLS,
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

NAME = "Gemini CLI"
WIRING = ("..", "hooks", "hooks.json")   # Gemini CLI reads it at the top of the repository, beside its manifest
ABSENT = ("tool-batch", "config-change", "turn-failed", "agent-stop")   # the stages it has no hook for
EVENTS = {"PreToolUse": "BeforeTool", "PostToolUse": "AfterTool", "UserPromptSubmit": "BeforeAgent",
          "PreCompact": "PreCompress"}
UNHEARD = ("PreToolUse", "PreCompact")
PUSHES_OFF = "on"
UNSEEN = "which call an agent makes"
START_NOTE = ("In Gemini CLI the plugin's agents are not loaded. To give a role to an agent, start invoke_agent with "
              "the agent generalist and a brief that has the line \"Role: <role>\" and tells it to read "
              "{root}/agents/<role>.md first and to follow it. "
              "No agent can judge a yes given in other words here: ask the user for a plain yes to the plan.")
TOOLS = {"write_file": "Write", "replace": "Edit", "run_shell_command": "Bash", "invoke_agent": "Agent",
         "activate_skill": "Skill"}
OWN_AGENTS = ("generalist", "codebase_investigator", "cli_help", "browser_agent")   # none of Dovestar's roles
QUIET = (r"read_\w+|list_\w+|get_\w+|glob|grep_search|search_file_content|google_web_search|web_fetch|save_memory"
         r"|write_todos|update_topic|ask_user|(?:enter|exit)_plan_mode|complete_task|tracker_\w+")
EXIT_CODE = re.compile(r"(?m)^Exit Code: (-?\d+)")
UNFINISHED = re.compile(r"Command (?:was (?:automatically )?cancelled|moved to background)")


def powershell():
    """Whether its shell tool runs PowerShell, as it does on Windows."""
    return sys.platform == "win32"


def read(data):
    given = data.get("tool_input")
    fields, tool = given if isinstance(given, dict) else {}, data.get("tool_name")
    shaped = {**data, "tool_name": TOOLS.get(tool, tool)}
    if tool == "run_shell_command":
        shaped["tool_name"] = "PowerShell" if powershell() else "Bash"
        folder = fields.get("dir_path") or fields.get("directory")
        if isinstance(folder, str) and isinstance(data.get("cwd"), str):
            shaped["cwd"] = os.path.normpath(os.path.join(data["cwd"], folder))
        shaped["tool_input"] = {**fields, "run_in_background": bool(fields.get("is_background"))} if fields else given
    elif tool == "invoke_agent":
        name, brief = fields.get("agent_name"), fields.get("prompt")
        brief = brief if isinstance(brief, str) else ""
        shaped["tool_input"] = {"prompt": brief,
                                "subagent_type": plain.role_in(brief) or (None if name in OWN_AGENTS else name)}
    elif tool == "activate_skill":
        shaped["tool_input"] = {"skill": fields.get("name")}
    elif isinstance(data.get("mcp_context"), dict):
        server, own = data["mcp_context"].get("server_name"), data["mcp_context"].get("tool_name")
        if isinstance(server, str) and isinstance(own, str):
            shaped["tool_name"] = f"mcp__{server}__{own}"
    if isinstance(data.get("tool_response"), dict):
        shaped["tool_response"] = answered(data["tool_response"])
    return plain.Event(shaped, given)


def answered(response):
    """What a call gave back: its text, and the exit code that a failed command's text names."""
    said = response.get("llmContent")
    text = said if isinstance(said, str) else json.dumps(said, ensure_ascii=False) if said else ""
    codes = EXIT_CODE.findall(text)   # the last is its own: the command's output stands before it
    ended = not response.get("error") and not UNFINISHED.match(text) and "\nSignal: " not in text
    return {"stdout": text, "exit_code": 1 if not ended else int(codes[-1]) if codes else 0}


def reply(entry, denial, text, shown=None):
    """A denial goes to stderr with exit 2; everything else is JSON."""
    if denial:
        return port.Reply("", f"{denial}\n{text}\n" if text else f"{denial}\n", 2)
    said = {"systemMessage": shown} if shown else {}
    if text and entry["event"] not in UNHEARD:
        event = EVENTS.get(entry["event"], entry["event"])
        said["hookSpecificOutput"] = {"hookEventName": event, "additionalContext": text}
    return port.Reply(json.dumps(said, ensure_ascii=False) + "\n" if said else "", "", 0)


def with_command(answer, event, command):
    return plain.with_command(answer, event, command, "tool_input", hookEventName="BeforeTool")


def sends_nothing(tool, given=None):
    return plain.quiet(tool, given, QUIET)
