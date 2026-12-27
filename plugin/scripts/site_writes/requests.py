"""A web request, read from the command that makes it: which addresses it asks, whether it only reads, what it sends.
curl, wget and httpie's programs, the api command of a site's own program, and PowerShell's own requests. Which address
is whose is for the sites to say."""
import json
import re
from typing import NamedTuple

from shell_commands import SUB

from site_writes.port import READS

IN_CODE = "http-request"   # program_code.py gives a request that code makes as this command, with curl's options
PROGRAMS = {IN_CODE, "curl", "wget", "wget2", "http", "https", "httpie", "xh", "xhs"}


class Request(NamedTuple):
    addresses: list
    reads: bool        # whether it only reads
    data: list         # what it sends, as far as it is written out
    configured: bool   # whether a file or a setting says how it is made


# curl's short options that take a value, by their long names.
CURL_VALUES = {
    "d": "data", "F": "form", "H": "header", "A": "user-agent", "e": "referer", "b": "cookie", "o": "output",
    "u": "user", "w": "write-out", "x": "proxy", "X": "request", "T": "upload-file", "K": "config", "c": "cookie-jar",
    "D": "dump-header", "E": "cert", "m": "max-time", "r": "range", "C": "continue-at", "U": "proxy-user",
    "P": "ftp-port", "Q": "quote", "t": "telnet-option", "y": "speed-time", "Y": "speed-limit", "z": "time-cond",
}
# Long options whose value is no address asked for.
NO_ADDRESS = ("data", "form", "json", "header", "user-agent", "referer", "cookie", "output", "write-out", "request",
              "user", "config", "proxy", "dump-header", "cookie-jar", "upload-file")
WGET_SENDS = ("method", "post-", "body-", "execute", "config")


def is_option(name, among):
    """Whether a long option is one of these: it, a longer one that starts so, or it cut short."""
    return any(name.startswith(o) or (len(name) > 1 and o.startswith(name)) for o in among)


def curl_option(arg):
    """(a curl word's option by its long name, the value written with it or None, whether it asks by GET)."""
    if arg.startswith("--"):
        name, equals, value = arg[2:].partition("=")
        return name, value if equals else None, name == "get"
    if ":" in arg.split("=")[0] and not re.match(r"-\w*[" + "".join(CURL_VALUES) + "]", arg):   # -: is --next
        return "next", "", "G" in arg
    for at, letter in enumerate(arg[1:], 2):
        if letter in CURL_VALUES:
            return CURL_VALUES[letter], arg[at:] or None, "G" in arg[:at]
    return "", "", "G" in arg


def curl_call(args):
    """(addresses, methods asked for, the data given, whether it sends something, whether a file or a setting says
    how)."""
    addresses, options, asks, rest = [], [], False, list(args)
    while rest:
        arg = rest.pop(0)
        if not arg.startswith("-") or arg == "-":
            addresses.append(arg)
            continue
        name, value, get = curl_option(arg)
        asks = asks or get
        if value is None and rest and (name in CURL_VALUES.values() or name == "url" or is_option(name, NO_ADDRESS)):
            value = rest.pop(0)
        if name == "url":
            addresses.append(value or "")
        elif name:
            options.append((name, value or ""))

    def given(*among):
        return [v for n, v in options if is_option(n, among)]
    # -G turns data into a question, for one request alone: --next begins another. -X GET sends it with a read.
    asks = asks or (bool(given("request")) and all(m.upper() in READS for m in given("request")))
    sends = given("form", "json", "upload-file") or (given("data") and (not asks or given("next")))
    how = given("config", "expand-", "variable", "quote") or "request-target" in dict(options)
    return addresses, given("request"), given("json", "data") if sends else [], bool(sends), bool(how)


def read(program, args, known):
    """The Request a command makes. known: whether a word is an address of a site that is looked for."""
    configured, data = False, []
    if program in ("curl", IN_CODE):
        addresses, methods, data, sends, configured = curl_call(args)
        reads = all(m.upper() in READS for m in methods) and not configured and not sends
    else:
        addresses = plain = [a for a in args if not a.startswith("-")]
        if program in ("wget", "wget2"):
            reads = not any(is_option(a[2:].partition("=")[0], WGET_SENDS) for a in args if a.startswith("--")) \
                and not any(re.match(r"-(?!-)[bcdhKkLlmNnpqrSvx]*e", a) for a in args)
        else:   # httpie: an optional method, the address, and what is sent
            if plain and args[max(args.index(plain[0]) - 1, 0)].startswith("-"):   # it may be that option's value
                plain = plain[1:] if not known(plain[0]) else plain
            method = plain[0] if plain and re.fullmatch(r"[A-Za-z]+", plain[0]) else ""
            data = sent = [a for a in plain[2 if method else 1:] if re.search(r"=|@", a) and "==" not in a]
            reads = method.upper() in READS or (not method and not sent
                                                and not any(re.match("--(?:raw|form|multipart)|-f$", a) for a in args))
    return Request(addresses, reads, data, configured)


# ----- the api command of a site's own program
class Options(NamedTuple):
    letters: dict   # its short options by their long names
    values: set     # the long ones that take a value
    alone: set      # and those that don't


def api_option(arg, options):
    """(the options that one word of a site's api command holds, the value written with the last one or None): -iXPUT,
    --method=PUT."""
    if arg.startswith("--"):
        name, equals, value = arg[2:].partition("=")
        return [name], value if equals else None
    names = []
    for at, letter in enumerate(arg[1:], 2):
        names.append(options.letters.get(letter, letter))
        if names[-1] in options.values:
            return names, arg[at:].removeprefix("=") or None
    return names, None


def api_call(args, options):
    """(address, {option: [its values]}) of a site's api command, or None when an option isn't among its Options."""
    words, given, rest = [], {}, list(args)
    while rest:
        arg = rest.pop(0)
        if arg == "--":
            words, rest = words + rest, []
        elif not arg.startswith("-") or arg == "-":
            words.append(arg)
        else:
            names, value = api_option(arg, options)
            if not set(names) <= options.values | options.alone:
                return None
            if names[-1] in options.values and value is None:
                if not rest:
                    return None
                value = rest.pop(0)
            for name in names:
                given.setdefault(name, []).append(value or "")
    return (words[0] if words else ""), given


# ----- GraphQL
TEXTS = re.compile(r'"""(?:[^\\]|\\.)*?"""|"(?:[^"\\\n]|\\.)*"|#[^\n\r]*', re.DOTALL)   # strings and comments
# What a query declares and its directives: names before a bracket that are no change.
AROUND = re.compile(r"\b(?:mutation|query|subscription)\b\s*\w*\s*\([^()]*\)|@\w+\s*\([^()]*\)")


def query_kind(query, talks):
    """"read", "talk" or "other" for a GraphQL query; one that isn't written out is "other". talks: whether a
    change of this name is talk about the work."""
    text = TEXTS.sub(" ", query).replace(",", " ").strip()
    if not re.match(r"\{|(?:query|mutation|subscription|fragment)\b", text) or SUB in query or '"' in text:
        return "other"
    if not text.isascii() or (re.search(r"\bfragment\b", text) and re.search(r"\bmutation\b", text, re.IGNORECASE)):
        return "other"
    if not re.search(r"\bmutation\b", text):
        return "read"
    named = re.findall(r"\b(\w+)\s*\(", AROUND.sub(" ", text))
    return "talk" if named and all(map(talks, named)) and "agentassignment" not in text.lower() else "other"


def asks_graphql(data, talks):
    """Whether the data of a request to a site's GraphQL address, written out as JSON, only reads or talks."""
    if data and all(re.match(r"\w+=", d) for d in data):   # HTTPie's fields
        data = [json.dumps(dict(d.split("=", 1) for d in data))]
    try:
        queries = [json.loads(d)["query"] for d in data]
    except (ValueError, TypeError, KeyError):
        return False
    return len(queries) == 1 and isinstance(queries[0], str) and query_kind(queries[0], talks) in ("read", "talk")


# ----- PowerShell
WEB_CLIENTS = re.compile(r"\b(?:curl|wget|irm|iwr|invoke-(?:restmethod|webrequest)|start-bitstransfer"
                         r"|(?:web|http|rest)client|webrequest|requests|httpx|urllib|fetch|axios)\b", re.IGNORECASE)
# A method other than GET, a body or a file sent along, or a web client's own call, wherever it stands.
POWERSHELL_SENDS = re.compile(r"\s-(?:me\w*|cu\w*)[\s:=]+(?!get\b|head\b)[^\s:=]|\bmethod\s*[=:]\s*(?!get\b|head\b)\w"
                              r"|\b(?:body|infile)\s*=|\s-(?:bo\w*|inf\w*|for?m?)[\s:]"
                              r"|\.(?:put|post|patch|delete|upload|send)\w*\(", re.IGNORECASE)


def in_powershell(text, site):
    """Whether PowerShell's own web request in this text writes to a site where that doesn't go on: by the whole text,
    since address and method may be set before."""
    for name, address in re.findall(r"\$(\w+)\s*=\s*(https?://[^\s;|]+)", text):   # $base='https://…'; irm "$base/…"
        used = re.sub(rf"\${name}(?=/)", lambda _m, put=address: put.rstrip("/"), text)
        text = used.replace(address, "", 1) if used != text else text
    addresses = [w for w in re.split(r"[\s;|(),=]+|@\{|\}", text) if w and site.is_its(w)]
    return bool(WEB_CLIENTS.search(text) and addresses and POWERSHELL_SENDS.search(text)
                and not all(site.address_goes_on(a) for a in addresses))
