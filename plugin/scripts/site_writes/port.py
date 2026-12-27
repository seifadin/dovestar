"""The port of the sites that keep repositories: what the guards ask about one (decision 0061).

Three steps for every site (decision 0057). A call that reads goes on. One that writes goes on where nothing but talk
about the work can change: issues, labels, milestones, and a proposed change's own text, comments and reviews. Any other
write is left to the user, a kind that the site adds later included. A write whose form isn't fully known (an unknown
option, an address with marks in it, a query in a file) counts as any other.

A site is a module with these names:
  NAME                         the site's name, for a message
  REQUEST                      what the site calls a proposed change: "pull request"
  PROGRAMS                     {a program of the site's: a function(args) that names what it changes, or None}
  is_its(address)              whether a web address is the site's
  address_goes_on(address)     whether a write to this address of the site's may go on
  data_goes_on(addresses, data)  the same for a request to these addresses, with what it sends
  TOOL                         a pattern for the names of its connector's tools; its last group is the tool's own name
  tool_goes_on(name, given)    whether a call of that tool, its name in small letters with _ between the words, may go
                               on; given: its input, the names of its fields in small letters
  own_tool(name, given)        whether a tool of a connector with any name is plainly this site's
  TOLD                         {a program of the site's: a function(args) -> (READ, TALK or LEFT_ALONE, the command)},
                               for the hand-over's reading, which counts talk too; {} where that has its own
"""
import re
import unicodedata
from typing import NamedTuple
from urllib.parse import unquote

READS = {"GET", "HEAD"}
READ, TALK, LEFT_ALONE = "read", "talk", "left alone"   # the three steps
# An address with nothing in it that a program would work out, and no hidden dot, slash or percent.
WRITTEN_OUT = re.compile(r"(?:[\w.~$:/@+-]|%(?!2[ef5]))+", re.ASCII | re.IGNORECASE)
HERE = re.compile(r"localhost|127(?:\.\d+){3}|\[?::1\]?")   # this machine: a server someone tries things on
LEFT = ("{what} changes a repository on {site}, and that is the user's to do, like a push. Reading goes on, and so do "
        "issues, comments, labels, reviews and opening a {request}, each written out plainly.")


def left(site, what):
    """The sentence that leaves a change to the user."""
    return LEFT.format(what=what, site=site.NAME, request=site.REQUEST)


def is_plain(place):
    """Whether an address, without its host, is written out and names one place."""
    return bool(WRITTEN_OUT.fullmatch(place)) and "//" not in place and not {".", ".."} & set(place.split("/"))


def host_and_path(address):
    """(the host in small letters, without a name, a port or a dot at its end; the rest up to a question mark)."""
    rest = re.sub(r"^\w*:/*", "", address)
    host, path = re.fullmatch(r"([^/?#]*)([^?#]*).*", rest, re.DOTALL).groups()
    host = unicodedata.normalize("NFKC", unquote(host)).lower().rpartition("@")[2]
    return re.sub(r"\.?(?::\d*)?$", "", host), path


# ----- a site's own program: <program> <group> <verb>
class Program(NamedTuple):
    name: str       # as a message names it
    valued: set     # options that may stand before its words and take a value
    aliases: dict   # other names of a group
    local: set      # groups that change nothing on the site but the sign-in
    groups: set     # the other groups it is known to have
    reads: set      # verbs that read, of any group
    talk: dict      # {group: the verbs that write and go on; None for every one}
    nested: set     # groups below a group: "agent" in `cluster agent list`


# Options known to take no value.
ALONE = {"-h", "--help", "-v", "--version", "--debug", "--verbose", "--mine", "-m", "--watched", "--starred",
         "--comments"}


def plain_words(args, valued):
    """(the words that are no option or an option's value, whether an option that isn't known stands before the second
    of them: the program may take the next word as its value, so the command can't be told)."""
    words, unknown, rest = [], False, list(args)
    while rest:
        arg = rest.pop(0)
        if arg in valued:
            del rest[:1]
        elif not arg.startswith("-"):
            words.append(arg)
        elif not words[1:] and "=" not in arg and arg not in ALONE:
            unknown = True
    return words, unknown


def asks_help(args):
    """Whether the last word asks for help, and isn't the value of an option before it (-m --help)."""
    return args[-1:] in (["--help"], ["-h"]) and not re.match(r"-[^=]*$", "".join(args[-2:-1]))


def told(program, args):
    """(READ, TALK or LEFT_ALONE, the command by its words) for a command of a site's own program."""
    words, unknown = plain_words(args, program.valued)
    group, verb, third = (*words, "", "", "")[:3]
    group = program.aliases.get(group, group)
    if not group or asks_help(args) or group in program.local:
        return READ, program.name
    if unknown:
        return LEFT_ALONE, f"{program.name} with an option before its command"
    inner = verb in program.nested
    says = " ".join([program.name, group, verb, *([third] if inner else [])]).rstrip()
    verbs = program.talk.get(group, ())
    reads = not verb or verb in program.reads or (inner and (not third or third in program.reads)) \
        or (verbs is not None and re.fullmatch(r"#?\d+|[^/]+/.+", verb))   # tea issues 3
    if group in program.groups and reads:
        return READ, says
    return (TALK if verbs is None or verb in verbs else LEFT_ALONE), says
