"""Bitbucket, in the cloud and as Data Center on a server of one's own (decision 0061): Atlassian's twg, the web
interfaces of both, and the tools of Atlassian's connector. port.py says what a site answers.

From twg 1.6.2's own help, Atlassian's documentation of the two interfaces, and its list of the connector's tools. That
connector also runs a tool by its name in the input of another (executeWrite); its page doesn't say in which field, so
the name is looked for in all of them. Jira and Confluence are no repository: their tools and commands go on."""
import json
import re

from site_writes.port import HERE, LEFT_ALONE, READ, Program, host_and_path, is_plain, plain_words, told

NAME = "Bitbucket"
REQUEST = "pull request"

# ----- the web interfaces
CLOUD = re.compile(r"(?:/!?api)?/2\.0/repositories/[^/]+/[^/]+/(.+)")
ANYWHERE = re.compile(r"(?:/!?api)?/2\.0/snippets(?:/.+)?")   # in no repository
CLOUD_PLACES = re.compile(r"issues(?:/.+)?|commit/[^/]+/(?:comments(?:/.+)?|approve)|pullrequests(?:/[^/]+"
                          r"(?:/(?:approve|request-changes|decline|comments|tasks)(?:/.+)?)?)?")
OWN_SERVER = re.compile(r".*?/rest/([\w-]+)/(?:\d+\.\d+|latest)/(?:projects|users)/[^/]+/repos/[^/]+(?:/(.+))?")
SERVER_PLACES = re.compile(r"pull-requests(?:/[^/]+(?:/(?:approve|participants|comments|blocker-comments|decline|reopen"
                           r"|review|watch)(?:/.+)?)?)?|commits/[^/]+/(?:comments|watch)(?:/.+)?")
A_HOST = re.compile(r"(?:.*\.)?bitbucket(?:\..*)?")
SIGN_IN = re.compile(r"/site/oauth2/access_token|/rest/oauth2/latest/token")

# ----- twg: its group for Bitbucket alone; what follows it is read as a program of its own
BEFORE = {"-u", "--user", "-s", "--site", "-p", "--profile", "-o", "--output", "--api-version", "--timeout-ms",
          "--agent-fields", "--select", "--output-shape", "--mode"}
TWG = Program(
    "twg bitbucket", {"-w", "--workspace", "-r", "--repo", *BEFORE}, {"pull-requests": "prs"},
    {"help", "inbox", "search"},
    {"branch", "commit", "deployment", "pipeline", "prs", "repo", "workspace"},
    {"activity", "commits", "conflicts", "diff", "diff-line", "diffstat", "effective-default-reviewer", "file",
     "for-commit", "get", "grep", "latest-failure", "list-files", "merge-status", "mergeability", "patch", "query",
     "tail", "url"},
    {"prs": {"approve", "comment", "create", "decline", "remove-request-changes", "request-changes", "task",
             "unapprove", "update"}},
    {"branch-restriction", "comment", "config", "default-reviewer", "environment", "environments", "history", "member",
     "report", "task"})

# ----- Atlassian's connector: https://developer.atlassian.com/cloud/rovo-mcp/guides/supported-tools/
TOOL = re.compile(r"mcp__.*bitbucket.*?__(.+)|mcp__.*__(.*bitbucket.*)|mcp__.*(?:atlassian|rovo).*__(execute.*)",
                  re.IGNORECASE)
TALK_TOOLS = re.compile(r"(?:add|approve|create|decline|delete|remove_request_changes_on|reopen|request_changes_on"
                        r"|resolve|set|unapprove|update)_(?:bitbucket_repo_)?pull_request(?:_comment|_task|_task_state)?"
                        r"|(?:add|create)_comment")
READ_TOOLS = re.compile(r"(?:check|find|get|list|query|read|search)_.*bitbucket.*|bitbucket_\w*?(?:search|list|get)")
# The first version's: one tool for a subject, and what to do in a field.
BY_ACTION = {"bitbucket_pull_request": re.compile(r"(?!.*merge)", re.IGNORECASE)}
READING = re.compile(r"(?:.*\W)?(?:get|list|read|search|diff|view|browse|log|logs|status)\w*", re.IGNORECASE)
TOOL_NAMES = re.compile(r"\b(?:[a-z]+Bitbucket[A-Z]\w+|bitbucket[A-Z]\w+)\b")


def is_its(address):
    """Bitbucket's by its host, or by the form of an address of Data Center's; never this machine's."""
    host, path = host_and_path(address)
    return not HERE.fullmatch(host) and bool(A_HOST.fullmatch(host) or OWN_SERVER.match(path))


def address_goes_on(address):
    path = host_and_path(address)[1]
    if SIGN_IN.fullmatch(path):
        return True
    if not is_plain(re.sub(r"[!{}]|%7[bd]", "", path, flags=re.IGNORECASE)):   # {…} is how Bitbucket writes an id
        return False
    cloud, own = CLOUD.fullmatch(path), OWN_SERVER.fullmatch(path)
    if own:
        return own[1] == "api" and bool(SERVER_PLACES.fullmatch(own[2] or ""))
    return bool(cloud and CLOUD_PLACES.fullmatch(cloud[1])) or bool(ANYWHERE.fullmatch(path))


def data_goes_on(addresses, _data):
    return all(address_goes_on(a) for a in addresses)


def of_twg(args):
    """twg's commands for Bitbucket; its others change no repository."""
    words, unknown = plain_words(args, BEFORE | {"-w", "--workspace", "-r", "--repo"})
    if words[:1] not in (["bb"], ["bitbucket"]):
        hidden = unknown and {"bb", "bitbucket"} & set(args)
        return (LEFT_ALONE, "twg with an option before its command") if hidden else (READ, "twg")
    at = min(args.index(name) for name in ("bb", "bitbucket") if name in args)
    return told(TWG, args[at + 1:])


def by_twg(args):
    kind, says = of_twg(args)
    return says if kind == LEFT_ALONE else None


def tool_goes_on(name, given):
    """Whether a call of the connector's tool may go on; one that runs another tool is judged as that one."""
    if name.startswith("execute"):
        return all(tool_goes_on(one, given) for one in named_in(given))
    if READ_TOOLS.fullmatch(name) or TALK_TOOLS.fullmatch(name):
        return True
    does = str(given.get("action") or given.get("operation") or "")
    return bool(READING.fullmatch(does)) or bool(does and name in BY_ACTION and BY_ACTION[name].match(does))


def named_in(given):
    """The Bitbucket tools that an input names."""
    return {words(found) for found in TOOL_NAMES.findall(json.dumps(given))}


def words(name):
    """createBitbucketRepoBranch as create_bitbucket_repo_branch."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


def own_tool(name, given):
    """TOOL finds the others by their own names."""
    return name.startswith("execute") and not all(tool_goes_on(one, given) for one in named_in(given))


PROGRAMS = {"twg": by_twg}
TOLD = {"twg": of_twg}
