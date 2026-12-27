"""What changes a repository on the site that keeps it without git's push: the site's own program, a web request, and a
connector's tools (decisions 0057 and 0061). One place that asks; port.py says what a site answers, requests.py reads a
web request, and each site is an adapter. Every answer is the sentence that leaves the change to the user, or None.

Not seen: a request to a site that isn't listed, one that a program makes itself, and an address held in a file or in a
variable that the line doesn't set."""
import re

import hosts

from site_writes import bitbucket, gitea, github, gitlab, requests
from site_writes.port import left

SITES = (github, gitlab, gitea, bitbucket)


def is_known(address):
    return any(site.is_its(address) for site in SITES)


def by_request(program, args):
    """curl, wget and httpie's programs, when an address asked for is a site's."""
    asked = requests.read(program, args, is_known)
    if asked.reads:
        return None
    for site in SITES:
        its = [a for a in asked.addresses if site.is_its(a)]
        if its and (asked.configured or not site.data_goes_on(its, asked.data)):
            by = "a program" if program == requests.IN_CODE else program
            return left(site, f"{by}'s request to {site.NAME}")
    return None


def reason(program, args):
    """Why this command is left to the user, or None."""
    if program in requests.PROGRAMS:
        return by_request(program, args)
    for site in SITES:
        what = site.PROGRAMS[program](args) if program in site.PROGRAMS else None
        if what:
            return left(site, what)
    return None


def tool_reason(tool, given=None):
    """The same for a connector's tool. A read is told by the host's own words for one."""
    if not isinstance(tool, str):
        return None
    chosen = {k.lower(): v for k, v in given.items() if isinstance(k, str)} if isinstance(given, dict) else {}
    for site in SITES:
        found = site.TOOL.fullmatch(tool)
        if found and not hosts.current().sends_nothing(tool):
            name = in_words(found[found.lastindex])
            return None if site.tool_goes_on(name, chosen) else left(site, f"the {site.NAME} connector's {name}")
    name = in_words(tool.rpartition("__")[2]) if tool.startswith("mcp__") else ""   # a connector of another name
    its = next((site for site in SITES if name and site.own_tool(name, chosen)), None)
    return left(its, f"a connector's {name}") if its else None


def in_words(name):
    """mergePullRequest and merge-pull-request as merge_pull_request."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|[^A-Za-z0-9]+", "_", name).lower()


# ----- PowerShell
ONLY_SAYS = {"echo", "write-host", "write-output", "write-verbose", "#", "select-string", "sls"}
LOOKS_FOR = {"get-command", "gcm", "get-process", "install", "install-module"}   # the name after it isn't run
RUN_BY_NAME = {*requests.PROGRAMS, *(program for site in SITES for program in site.PROGRAMS)}


def in_powershell(text):
    """The same for a PowerShell text, already without quotes and escapes: a program by its name, one part of the line
    at a time, and then PowerShell's own web requests."""
    for part in re.split(r"[;|&\n]+", text):
        starts = re.match(r"\s*(?:start-process|saps|start)\b", part, re.IGNORECASE)   # its arguments are a list
        each = (part.replace(",", " ") if starts else part).split()
        words = [w.strip("(){}") if set(w) & set("()") else w for w in each if w.strip("{}")]
        names = [re.sub(r"\.exe$", "", re.split(r"[\\/]", w)[-1].lower().strip("({")) for w in words]
        at = next((i for i, (before, name) in enumerate(zip(["", *names], names))
                   if name in RUN_BY_NAME and before not in LOOKS_FOR), None) \
            if names and names[0] not in ONLY_SAYS else None
        found = reason(names[at], words[at + 1:]) if at is not None else None
        if found:
            return found
    site = next((s for s in SITES if requests.in_powershell(text, s)), None)
    return left(site, f"a web request to {site.NAME}") if site else None
