"""The host Dovestar runs in: the program that starts the sessions, fires the hooks and runs the tools
(decision 0030). port.py says what the guards need from a host; one adapter per host answers it, and
everything a host names its own way (events, fields, tools, replies, its transcript, its version) lives in
that adapter only (decision 0059). A hook is told its host by its own wiring: guard.sh passes it on as
DOVESTAR_HOST. A script run from a session's shell is told by a variable the host sets there."""
import importlib
import os

ADAPTERS = {"claude-code": "claude_code", "copilot": "copilot", "codex": "codex", "gemini-cli": "gemini_cli",
            "grok": "grok", "grok-desktop": "grok_desktop", "antigravity": "antigravity"}
# What each host sets in the shell commands it runs (seen in Copilot CLI 1.0.129, Codex 0.180.0 and Grok 1.0.116; Gemini
# CLI's own documentation). The Grok desktop app and Antigravity name none in theirs. A host started from another one's
# shell inherits that one's too, so Claude Code's is not asked for. Grok sets its own to 1; with another value it is the
# user's, who chooses one of his agents with it.
IN_SHELL = (("COPILOT_CLI", "copilot"), ("CODEX_THREAD_ID", "codex"), ("GEMINI_CLI", "gemini-cli"),
            ("GROK_AGENT", "grok"))


def name():
    """The host's name: as its hook was told, else as its shell shows, else Claude Code."""
    told = os.environ.get("DOVESTAR_HOST")
    if told in ADAPTERS:
        return told
    return next((host for variable, host in IN_SHELL if os.environ.get(variable)
                 and (host != "grok" or os.environ[variable] == "1")), "claude-code")


def current():
    """The adapter of the host that runs this session."""
    return importlib.import_module(f"hosts.{ADAPTERS[name()]}")
