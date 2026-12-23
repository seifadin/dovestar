"""The host Dovestar runs in: the program that starts the sessions, fires the hooks and runs the tools
(decision 0030). port.py says what the guards need from a host; one adapter per host answers it, and
everything a host names its own way (events, fields, tools, replies, its transcript, its version) lives in
that adapter only. Claude Code is the only host so far; another one is a new adapter, chosen in current()."""
from hosts import claude_code


def current():
    """The adapter of the host that runs this session."""
    return claude_code
