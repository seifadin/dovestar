"""The Model Context Protocol, as far as a stateless server with three read-only tools needs it: Streamable HTTP,
one JSON answer per POST, no session and no stream.

Two kinds of client are answered on the one endpoint. A modern one (revision 2026-07-28) says its version in each
request's _meta and repeats version, method and tool name in headers, which must match. An older one (2025-11-25
or 2025-06-18) opens with initialize. The kind is told by what the request carries, as the specification's Versioning
page says. Specification: https://modelcontextprotocol.io/specification/2026-07-28
"""
import base64
import json

import tools

PATH = "/mcp"
MODERN = "2026-07-28"
LEGACY = ("2025-11-25", "2025-06-18")   # newest first: offered to a client asking for another (2025-03-26 had batches)
MOST_BYTES = 65_536
MOST_LISTS, MOST_ITEMS = 500, 3_000   # brackets and commas: nesting too deep stops the Worker's Python for good
ORIGINS = {"https://claude.ai", "https://claude.com"}   # a browser page's; a server or an app sends none
META = "io.modelcontextprotocol/"
CACHED = {"ttlMs": 3_600_000, "cacheScope": "public"}   # the tools change only with a deployment
PARSE_ERROR, INVALID_REQUEST, NO_METHOD, INVALID_PARAMS, INTERNAL = -32700, -32600, -32601, -32602, -32603
HEADER_MISMATCH, UNSUPPORTED_VERSION, TOO_MANY = -32020, -32022, -32000
INFO = {"name": "dovestar", "title": "Dovestar", "version": tools.VERSION}
CAPABILITIES = {"tools": {"listChanged": False}}
# Every session of the plugin loads this text (decision 0035), so it is short, and says first when not to call.
INSTRUCTIONS = ("Dovestar's sizing and plan checks, only for a chat where its hooks and scripts don't run (no Dovestar "
                "reminder comes with a message); elsewhere use the plugin's scripts. " + tools.MODE + " size_work "
                "before planning, check_plan on the plan you wrote, read_rules for the ladder and the cards.")


class Refused(Exception):
    def __init__(self, status, code, message, data=None):
        super().__init__(message)
        self.status, self.error = status, {"code": code, "message": message, **({"data": data} if data else {})}


def answer(status, body=None, **headers):
    text = "" if body is None else json.dumps(body, separators=(",", ":"))   # ASCII: any text a client sent can go back
    kind = {"content-type": "application/json"} if text else {}
    return status, {"cache-control": "no-store", **kind, **headers}, text


def error(status, code, message, request_id=None, data=None):
    found = {"code": code, "message": message, **({"data": data} if data else {})}
    return answer(status, {"jsonrpc": "2.0", "id": request_id, "error": found})


def before_body(method, path, headers):
    """The answer to a request that needs no reading, or None. headers: lower-case names."""
    if path != PATH:
        return answer(404)
    if headers.get("origin") and headers["origin"] not in ORIGINS:
        return error(403, INVALID_REQUEST, "this origin may not call the server")
    if method != "POST":
        return answer(405, None, allow="POST")
    size = headers.get("content-length") or "0"
    if not (size.isascii() and size.isdigit() and len(size) <= len(str(MOST_BYTES))) or int(size) > MOST_BYTES:
        return error(413, INVALID_REQUEST, f"a request holds at most {MOST_BYTES} bytes")
    return None


def too_many():
    return answer(429, {"jsonrpc": "2.0", "id": None, "error": {"code": TOO_MANY, "message": "too many calls just now; "
                  "try again in a minute"}}, **{"retry-after": "60"})


def header_value(value):
    """A mirrored header's value, decoded when it is in the specification's Base64 form; None when it can't be."""
    if value and value.startswith("=?base64?") and value.endswith("?="):
        try:
            return base64.b64decode(value[len("=?base64?"):-len("?=")], validate=True).decode()
        except ValueError:   # not Base64, or not text
            return None
    return value


def check_modern(message, meta, headers):
    """A modern request's headers repeat its body, and its version is the one served."""
    asked = meta[META + "protocolVersion"]
    if headers.get("mcp-protocol-version") != asked:
        raise Refused(400, HEADER_MISMATCH, "Header mismatch: MCP-Protocol-Version and the body's version differ")
    if asked != MODERN:
        raise Refused(400, UNSUPPORTED_VERSION, "Unsupported protocol version",
                      {"supported": [MODERN, *LEGACY], "requested": str(asked)[:40]})
    if headers.get("mcp-method") != message["method"]:
        raise Refused(400, HEADER_MISMATCH, "Header mismatch: Mcp-Method and the body's method differ")
    if message["method"] == "tools/call" and header_value(headers.get("mcp-name")) != message["params"].get("name"):
        raise Refused(400, HEADER_MISMATCH, "Header mismatch: Mcp-Name and the body's tool name differ")


def initialize(params):
    asked = params.get("protocolVersion")
    return {"protocolVersion": asked if asked in LEGACY else LEGACY[0], "capabilities": CAPABILITIES,
            "serverInfo": INFO, "instructions": INSTRUCTIONS}


def tool_call(params):
    name, args = params.get("name"), params.get("arguments", {})
    if not isinstance(name, str) or name not in tools.RUNS:
        raise Refused(200, INVALID_PARAMS, f"Unknown tool: {str(name)[:80]}")
    if not isinstance(args, dict):
        raise Refused(200, INVALID_PARAMS, "arguments must be an object")
    text, failed = tools.call(name, args)
    return {"content": [{"type": "text", "text": text}], "isError": failed}


def result_of(message, modern):
    method, params = message["method"], message["params"]
    if method == "tools/call":
        found = tool_call(params)
    elif method == "tools/list":
        found = {"tools": tools.TOOLS, **(CACHED if modern else {})}
    elif method == "server/discover" and modern:
        found = {"supportedVersions": [MODERN, *LEGACY], "capabilities": CAPABILITIES, "instructions": INSTRUCTIONS,
                 **CACHED}
    elif method == "initialize" and not modern:
        found = initialize(params)
    elif method == "ping" and not modern:
        found = {}
    else:
        raise Refused(404 if modern else 200, NO_METHOD, "Method not found")
    return {**found, "resultType": "complete", "_meta": {META + "serverInfo": INFO}} if modern else found


def read_message(body):
    """The one request or notification a body holds, its params always an object."""
    if len(body.encode(errors="replace")) > MOST_BYTES:
        raise Refused(413, INVALID_REQUEST, f"a request holds at most {MOST_BYTES} bytes")
    if body.count("[") + body.count("{") > MOST_LISTS or body.count(",") > MOST_ITEMS:
        raise Refused(400, INVALID_REQUEST, "the request holds too many lists or items")
    try:
        message = json.loads(body)
    except (ValueError, RecursionError):
        raise Refused(400, PARSE_ERROR, "Parse error") from None
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        raise Refused(400, INVALID_REQUEST, "Invalid Request: one JSON-RPC 2.0 request or notification is expected")
    if "id" in message and (isinstance(message["id"], bool) or not isinstance(message["id"], (str, int))):
        raise Refused(400, INVALID_REQUEST, "Invalid Request: id must be text or a whole number")
    message["params"] = message.get("params") if message.get("params") is not None else {}
    return message


def result_for(message, headers):
    """The result of a request, once its version and headers are in order."""
    if not isinstance(message["params"], dict):
        raise Refused(400, INVALID_PARAMS, "params must be an object")
    meta = message["params"].get("_meta")
    modern = isinstance(meta, dict) and META + "protocolVersion" in meta
    if modern:
        check_modern(message, meta, headers)
    elif headers.get("mcp-protocol-version", LEGACY[0]) not in LEGACY:
        raise Refused(400, HEADER_MISMATCH, "Header mismatch: the version in the header is not in the body's _meta")
    return result_of(message, modern)


def handle(headers, body):
    """(status, headers, text) for one POST's body."""
    message = {}
    try:
        message = read_message(body)
        if "id" not in message:   # a notification: nothing to do for any of them
            return answer(202)
        return answer(200, {"jsonrpc": "2.0", "id": message["id"], "result": result_for(message, headers)})
    except Refused as why:
        return error(why.status, why.error["code"], why.error["message"], message.get("id"), why.error.get("data"))
    except (ArithmeticError, AttributeError, LookupError, RecursionError, TypeError, ValueError):
        return error(500, INTERNAL, "the server could not work this out", message.get("id"))
