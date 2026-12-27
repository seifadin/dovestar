"""Gitea and Forgejo, on whichever server (decision 0061): tea, their web interface, which is one, and a connector's
tools. port.py says what a site answers.

From Gitea's own published description of its interface, which scripts/site-writes.js compares the places with, and
tea 0.9.2's own help. A verb that a later tea adds counts as a write until it is listed here."""
import re

from site_writes.port import HERE, LEFT_ALONE, READ, READS, TALK, Program, host_and_path, is_plain, told
from site_writes.requests import Options, api_call

NAME = "Gitea"
REQUEST = "pull request"

# ----- the web interface
FORM = re.compile(r".*?/api/v1/(?=repos/)")
A_HOST = re.compile(r"(?:.*\.)?(?:gitea|forgejo)(?:\..*)?|(?:.*\.)?codeberg\.org")
SIGN_IN = re.compile(r"/login/oauth/access_token")
PLACES = re.compile(r"(?:issues|labels|milestones|subscription|notifications)(?:/.+)?"
                    r"|pulls(?:/[^/]+)?|pulls/[^/]+/(?:reviews|requested_reviewers|comments)(?:/.+)?|pulls/comments/.+")
OUTSIDE = re.compile(r"(?:notifications|markdown|markup|user/starred|user/subscriptions|orgs/[^/]+/labels)(?:/.+)?")
INSIDE = re.compile(r"repos/(?:\$\{?\w+\}?|[^/]+/[^/]+)/(.+)")

# ----- tea
TEA = Program(
    # tea issues --state all: a group alone lists, so its lists' options count too
    "tea", {"-l", "--login", "-r", "--repo", "-R", "--remote", "-o", "--output", "-f", "--fields", "--state", "-K",
            "--kind", "-k", "--keyword", "-L", "--labels", "--milestones", "-A", "--author", "-a", "--assignee",
            "-M", "--mentions", "-F", "--from", "-u", "--until", "-p", "--page", "--limit", "--lm", "--states",
            "--types", "-T", "--type"},
    {"issue": "issues", "i": "issues", "pull": "pulls", "pr": "pulls", "label": "labels", "milestone": "milestones",
     "ms": "milestones", "release": "releases", "r": "releases", "time": "times", "t": "times",
     "organization": "organizations", "org": "organizations", "repo": "repos", "branch": "branches", "b": "branches",
     "c": "comment", "notification": "notifications", "n": "notifications", "a": "admin", "webhook": "webhooks"},
    {"C", "autocomplete", "clone", "h", "help", "login", "logins", "logout", "man", "o", "open", "shellcompletion",
     "whoami"},
    {"actions", "admin", "branches", "comment", "issues", "labels", "milestones", "notifications", "organizations",
     "pulls", "releases", "repos", "times", "webhooks"},
    {"checkout", "co", "get", "help", "list", "logs", "ls", "s", "search", "view"},
    {"issues": {"c", "close", "create", "e", "edit", "open", "reopen"},
     "pulls": {"a", "approve", "c", "close", "create", "e", "edit", "lgtm", "open", "reject", "reopen", "review"},
     "labels": None, "milestones": None, "times": None, "comment": None, "notifications": None},
    {"runs", "secrets", "users", "variables", "workflows"})
API = Options({"X": "method", "H": "header", "f": "raw-field", "F": "field", "d": "data", "l": "login", "r": "repo",
               "R": "remote", "o": "output", "i": "include", "h": "help"},
              {"method", "header", "raw-field", "field", "data", "login", "repo", "remote", "output"},
              {"include", "help"})

TOOL = re.compile(r"mcp__.*(?:gitea|forgejo|codeberg).*?__(.+)", re.IGNORECASE)
# A connector's tool that takes what to do in a field of its own: "merge" and "update_branch" aren't talk.
TALK_TOOLS = re.compile(r"(?:add|create|update|edit|delete|remove|replace|submit|dismiss|close|reopen)_(?:.*_)?"
                        r"(?:issues?|comments?|labels?|milestones?|pull_requests?|pull_request_reviews?|reviewers?"
                        r"|reactions?|stopwatch|tracked_times?)|(?:issue|label|milestone|notification|timetracking"
                        r"|pull_request|pull_request_review)_write")
READ_TOOLS = re.compile(r"(?:get|list|search)_(?!.*(?:or|and|then)_).+|\w+_(?:read|get|list|search)")
CODE_METHOD = re.compile(r"merge|branch|commit", re.IGNORECASE)


def is_its(address):
    """Gitea's by its host, or by the form of the address; never this machine's."""
    host, path = host_and_path(address)
    return not HERE.fullmatch(host) and bool(A_HOST.fullmatch(host) or FORM.match(path))


def place_goes_on(place):
    """Whether a write to this address of the web interface, from after api/v1/, may go on."""
    place = re.split(r"[?#]", re.sub(r"\{(owner|repo)\}", r"\1", place))[0].removeprefix("/")
    found = INSIDE.fullmatch(place)
    return is_plain(place) and bool(PLACES.fullmatch(found[1]) if found else OUTSIDE.fullmatch(place))


def address_goes_on(address):
    path = host_and_path(address)[1]
    return bool(SIGN_IN.fullmatch(path)) or place_goes_on(re.split(r"/api/v1/", path, maxsplit=1)[-1])


def data_goes_on(addresses, _data):
    return all(address_goes_on(a) for a in addresses)


def by_api(args):
    call = api_call(args, API)
    if call is None:
        return LEFT_ALONE, "tea api with an option that isn't known here"
    address, given = call
    sends = {"raw-field", "field", "data"} & set(given)
    methods = given.get("method") or ["POST" if sends else "GET"]
    if "help" in given or not address or all(m.upper() in READS for m in methods):
        return READ, "tea api"
    if place_goes_on(re.sub(r"^(?:https?://[^/]+)?/?(?:api/v1/)?", "", address)):
        return TALK, "tea api"
    return LEFT_ALONE, f"tea api with {methods[-1]} to {address}"


def of_tea(args):
    if [a for a in args if not a.startswith("-")][:1] == ["api"]:
        return by_api(args[args.index("api") + 1:])
    kind, says = told(TEA, args)
    if kind == TALK and any(a.startswith("--agit") for a in args):
        return LEFT_ALONE, f"{says} with --agit, which pushes,"
    return kind, says


def by_tea(args):
    kind, says = of_tea(args)
    return says if kind == LEFT_ALONE else None


def tool_goes_on(name, given):
    """Whether a call of a connector's tool may go on."""
    does = f"{given.get('method')} {given.get('action')}"
    return bool(READ_TOOLS.fullmatch(name) or (TALK_TOOLS.fullmatch(name) and not CODE_METHOD.search(does)))


def own_tool(_name, _given):
    return False


PROGRAMS = {"tea": by_tea, "tea-cli": by_tea}   # the second: Debian's name for it
TOLD = {"tea": of_tea, "tea-cli": of_tea}
