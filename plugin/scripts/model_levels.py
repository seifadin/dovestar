"""Model levels: which of a vendor's current models is its top, middle, entry and lite model, read
from the vendor's own pages and never written into the plugin.

One method for every vendor (vendors.json beside this file holds what differs: each vendor's pages,
notes the readers are given about them, and its model list's details for reference). Two readers, on two
different models, each read the vendor's pages and answer the same question (`prompt`). A model's level
counts only when both readers give the same level and both say the pages state it ("stated", not
"inferred"); a model is deprecated only when both say the pages mark it so — never because a page leaves
it out. `table` merges the two answers into the rows the project profile keeps.

    Any command takes --vendors FILE before it: another vendors table (a profile naming other pages).

    python3 model_levels.py pages VENDOR                       the pages a reader reads
    python3 model_levels.py prompt VENDOR [MODEL_ID ...]       the question (all models the pages list, or these)
    python3 model_levels.py price-prompt VENDOR MODEL_ID ...   the price question
    python3 model_levels.py table ANSWER_A ANSWER_B [--prices FILE] [--kept N] [--on DATE]
        ANSWER_x: a JSON file {"reader": "<model that answered>", "answer": "<its whole reply>"}
        FILE:     a JSON file {"reader": "...", "answer": "..."} answering price-prompt
        Prints the profile's Models rows (Markdown), confirmed levels first, then the open ones.

Pure functions below are tested in tests/model-levels.test.js; nothing here calls a network.
"""
import argparse
import json
import math
import os
import re
import sys

from levels import EFFORTS, ORDER

HERE = os.path.dirname(os.path.abspath(__file__))
VENDORS_FILE = os.path.join(HERE, "vendors.json")

# The levels a reader may answer, strongest first; "other" is a model for a special task, "unlisted" one the
# pages don't mention.
LEVELS = ORDER[::-1]
DATE_PARTS_AFTER_YEAR, MONTHS = 2, 12   # a year's month and day; a month is 1 to 12
# A model ID as vendors write them; anything else (a line break, a table bar) could forge a row.
MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}")
ANSWERS = (*LEVELS, "other", "unlisted")
LEVEL_DEFINITIONS = (
    "judged by its position in the vendor's whole current lineup: lite — the lightest, fastest model; "
    "entry — the everyday model, one step above lite; middle — above entry, below the strongest; "
    "top — the strongest; other — a model for a special task (image, audio, video, music, embeddings, "
    "agents, robotics); unlisted — the pages do not mention this model."
)
GENERATIONS_KEPT = 1   # older generations kept beside the newest one at each level
QUOTES_KEPT = 6        # quotes kept per model and reader
PREVIEW_WORDS = ("preview", "exp", "latest")   # a release still being tried, sorted after the stable one


def vendors(path=VENDORS_FILE):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def model_version(model_id):
    """A model's generation from anywhere in its ID: the first number that is a whole part of the name
    ("gemini-3.8-flash" → (3, 8), "claude-sonnet-4-6" → (4, 6)). Dates (2026, 20250929, 04-2026) and
    numbers joined to letters (31b) are not versions; neither are the month and day after a year
    (gpt-5-2025-08-07 → (5, 0)). None when the name carries no version."""
    parts = re.split(r"[-_/]", str(model_id or "").lower().removeprefix("models/"))

    small = [bool(re.fullmatch(r"\d{1,2}", p)) for p in parts]
    date = [bool(re.fullmatch(r"\d{4,}", p)) for p in parts]
    for j, p in enumerate(parts):
        if not re.fullmatch(r"(?:19|20)\d\d", p):
            continue
        after = 0
        while after < DATE_PARTS_AFTER_YEAR and j + after + 1 < len(parts) and small[j + after + 1]:
            after += 1
            date[j + after] = True          # year-month(-day)
        if not after and j > 0 and small[j - 1] and int(parts[j - 1]) <= MONTHS:
            date[j - 1] = True              # month-year

    def is_date(i):
        return i < len(parts) and date[i]

    for i, part in enumerate(parts):
        if not re.fullmatch(r"\d+(?:\.\d+)?", part) or is_date(i):
            continue
        major, _, minor = part.partition(".")
        if not minor and i + 1 < len(parts) and re.fullmatch(r"\d{1,2}", parts[i + 1]) and not is_date(i + 1):
            minor = parts[i + 1]
        return int(major), int(minor or 0)
    return None


def order_key(model_id):
    """Newest first; within a version, a stable release before a preview, then by name."""
    v = model_version(model_id)
    preview = any(w in model_id.lower() for w in PREVIEW_WORDS)
    return (-(v[0] * 100 + v[1]) if v else 1, preview, model_id)


def pages(vendor, table=None):
    v = (table or vendors())[vendor]
    if not isinstance(v, dict) or not isinstance(v.get("docs"), list):
        raise KeyError("docs")
    return [*v["docs"], v["deprecations"]]


def notes(vendor, table=None):
    """What the readers should know about this vendor's pages (vendors.json), as lines of the question."""
    said = (table or vendors())[vendor].get("notes")
    said = said if isinstance(said, list) else []
    return "".join(f"- about these pages: {n}\n" for n in said if isinstance(n, str))


def prompt(vendor, ids=(), table=None):
    """The question both readers answer, about the vendor's own pages only."""
    which = ("Model IDs: " + ", ".join(ids)) if ids else (
        "Model IDs: every model the pages list as currently offered, by its API model ID.")
    return (
        f"Read only these pages: {' , '.join(pages(vendor, table))} . Place each model ID below in a level.\n"
        f"- level: one of {', '.join(ANSWERS)} — {LEVEL_DEFINITIONS} A model ID may appear on the pages under "
        "its display name.\n"
        '- certainty: "stated" if explicit sentences or tables on the pages support the placement, including '
        'explicit comparisons (speed or capability ratings, "faster/cheaper than X", "use Y when X falls short"); '
        '"inferred" if it rests only on the model\'s own description wording.\n'
        "- quotes: every exact sentence or table entry you relied on, with the page it is on.\n"
        "- deprecated: true only if the pages explicitly mark this model deprecated, retired or shut down; "
        "absence from the pages is not deprecation.\n"
        f"{notes(vendor, table)}{which}\n"
        'Answer only JSON, no other text: [{"id":"","level":"","certainty":"","quotes":[],"deprecated":false}]'
    )


def price_prompt(vendor, ids, table=None):
    known = (table or vendors())[vendor]
    url, docs = known["pricing"], " and ".join([*(known.get("docs") or []), *([known["effort"]] if known.get("effort")
                                                                               else [])])
    return (
        f"Read only these pages: {url}" + (f" and {docs}" if docs else "") + " . For each model ID below give, from "
        f"{url}, its standard price in US dollars per 1 million tokens: input, output (including thinking), cache "
        "read (a cache hit) and cache write (the shortest cache lifetime the page lists); and, from the models "
        "page, its context window in tokens. If a page gives no value for a model ID, use null for it. If a "
        "price changes with the prompt's length, give the price for the shortest prompts, and in long_prompt the "
        "length in tokens past which it changes with the prices past it (null when it doesn't change). default_effort: "
        "the reasoning effort the model runs at when none is set, if a page says it, else null.\n"
        f"Model IDs: {', '.join(ids)}\n"
        'Answer only JSON, no other text: [{"id":"","input":0,"output":0,"cache_read":0,"cache_write":0,'
        '"context_window":0,"default_effort":null,"long_prompt":{"above":0,"input":0,"output":0,"cache_read":0,'
        '"cache_write":0}}]'
    )


def number(value):
    """A finite number 0 or more, else None (true and false are not numbers)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except OverflowError:
        return None
    return value if math.isfinite(value) and value >= 0 else None


def json_array(text):
    """The first JSON array in a reply (code fences allowed), or None."""
    t = re.sub(r"```(?:json)?", "", str(text or ""), flags=re.IGNORECASE)
    start, end = t.find("["), t.rfind("]")
    if start < 0 or end <= start:
        return None
    try:
        v = json.loads(t[start:end + 1])
    except (ValueError, RecursionError):
        return None
    return v if isinstance(v, list) else None


def read_answer(text):
    """A reader's reply → {id: {level, certainty, quotes, deprecated}}; unknown levels and repeats dropped."""
    out = {}
    for r in json_array(text) or []:
        if not isinstance(r, dict):
            continue
        raw_id, level = r.get("id"), str(r.get("level") or "").strip().lower()
        model_id = raw_id.strip() if isinstance(raw_id, str) else ""
        if not MODEL_ID.fullmatch(model_id) or model_id in out or level not in ANSWERS:
            continue
        quotes = r.get("quotes") if isinstance(r.get("quotes"), list) else []
        out[model_id] = {
            "level": level,
            "certainty": "stated" if str(r.get("certainty") or "").lower() == "stated" else "inferred",
            "quotes": [str(q) for q in quotes][:QUOTES_KEPT],
            "deprecated": r.get("deprecated") is True,
        }
    return out


def merge(a, b):
    """Two readers' answers about one model → {level, sure, deprecated, quotes}. sure: same level, both
    "stated"; deprecated: both say so. A model one reader left out is not sure (a second reading is due)."""
    if a is None or b is None:
        one = a or b
        # One reader alone, and only inferring: nothing on the pages to weigh, so it isn't offered either.
        return {"level": one["level"], "sure": False, "deprecated": False, "quotes": one["quotes"],
                "weak": one["certainty"] != "stated"}
    agree = a["level"] == b["level"]
    return {
        "level": a["level"] if agree else f"{a['level']}/{b['level']}",
        "sure": agree and a["certainty"] == "stated" and b["certainty"] == "stated",
        "deprecated": a["deprecated"] and b["deprecated"],
        "quotes": list(dict.fromkeys(a["quotes"] + b["quotes"])),
    }


def read_prices(text):
    """A price reply → {id: (input, output, cache read, cache write, context window)}: USD per 1M tokens, and
    tokens for the window; a model without an input and an output price is left out, and any other value the
    reply lacks is None."""
    out = {}
    for r in json_array(text) or []:
        if not isinstance(r, dict):
            continue
        i, o = number(r.get("input")), number(r.get("output"))
        model_id = r.get("id").strip() if isinstance(r.get("id"), str) else ""
        if i is None or o is None or not MODEL_ID.fullmatch(model_id):
            continue
        window = number(r.get("context_window"))
        out[model_id] = (i, o, number(r.get("cache_read")), number(r.get("cache_write")),
                         int(window) if window else None)
    return out


def read_extras(text):
    """A price reply → {id: (default effort or "", long-prompt cell or "")}: the cell is "<tokens>: in / out, cache
    read / write", and only when every number of it is there."""
    out = {}
    for r in json_array(text) or []:
        if not isinstance(r, dict) or not isinstance(r.get("id"), str):
            continue
        effort, long = str(r.get("default_effort") or "").lower(), r.get("long_prompt")
        values = [number(long.get(k)) for k in ("above", "input", "output", "cache_read", "cache_write")] \
            if isinstance(long, dict) else [None]
        cell = ""
        if None not in values and values[0]:
            cell = "{:d}: {:g} / {:g}, {:g} / {:g}".format(int(values[0]), *values[1:])
        out[r["id"].strip()] = (effort if effort in EFFORTS else "", cell)
    return out


def shown(value):
    return "not found" if value is None else f"{value:g}"


def classify(merged, kept=GENERATIONS_KEPT):
    """Merged results → (rows, open_ones). rows: confirmed, current models at each level, newest first,
    within the newest generation at that level and the `kept` before it. open_ones: models whose level
    is still uncertain (readers disagree, or not both "stated"), from the newest generations, for the
    work owner to decide."""
    rows, open_ones = [], []
    for model_id in sorted(merged, key=order_key):
        m = merged[model_id]
        if m["deprecated"] or m["level"] in ("other", "unlisted"):
            continue
        if not m["sure"]:
            if not m.get("weak"):
                open_ones.append(model_id)
            continue
        rows.append((m["level"], model_id))
    # Only models placed at a level, and not by one reader inferring alone, count toward the newest
    # generation (an image model's number says nothing about the lineup), and a model whose name
    # carries no version is always kept: its age can't be told from its name.
    def ranked(i):
        return any(part in LEVELS for part in merged[i]["level"].split("/"))

    def recent(i, newest):
        v = model_version(i)
        return newest is None or v is None or v[0] >= newest - kept

    counted = [i for i in merged if not merged[i]["deprecated"] and not merged[i].get("weak") and ranked(i)]
    current = [model_version(i) for i in counted if model_version(i)]
    newest_all = max((v[0] for v in current), default=None)
    open_ones = [i for i in open_ones if recent(i, newest_all)]
    out = []
    for level in LEVELS:
        here = [i for lv, i in rows if lv == level]
        newest = max((model_version(i)[0] for i in here if model_version(i)), default=None)
        out += [(level, i) for i in here if recent(i, newest)]
    return out, open_ones


def link_urls(text):
    """Bare addresses in angle brackets, so the profile's Markdown shows them as links."""
    return re.sub(r"https?://[^\s|<>]+?(?=[:.,;)]?(?:\s|$))", lambda m: f"<{m.group(0)}>", text)


class NotAnAnswer(ValueError):
    def __init__(self):
        super().__init__('an answer file is {"reader": "<model>", "answer": "<its whole reply>"}')


class NoReader(ValueError):
    def __init__(self):
        super().__init__("an answer file names no reader: a level needs two different models")


class SameReader(ValueError):
    def __init__(self):
        super().__init__("the two answers come from the same reader: a level needs two different models")


def reader_of(answer):
    """The model that wrote an answer file, compared by its letters and digits only (case, spaces,
    punctuation and a dated snapshot's date aside); none named is refused."""
    if not isinstance(answer, dict) or not isinstance(answer.get("answer"), str):
        raise NotAnAnswer
    who = answer.get("reader")
    who = who.lower() if isinstance(who, str) else ""
    who = re.sub(r"\[[^\]]*\]$", "", who.strip())                    # a context-size suffix, as in [1m]
    who = re.sub(r"[-_ ]?(?:(?:19|20)\d\d[-_ ]?\d\d[-_ ]?\d\d|\d{8})$", "", who.strip())   # a dated snapshot
    who = re.sub(r"[^a-z0-9]", "", who)
    if not who:
        raise NoReader
    return who


def table(answer_a, answer_b, prices=None, kept=GENERATIONS_KEPT, read_on=""):
    """The profile's Models rows (Markdown), from two readers' replies and an optional price reply."""
    if reader_of(answer_a) == reader_of(answer_b):
        raise SameReader
    a, b = read_answer(answer_a["answer"]), read_answer(answer_b["answer"])
    merged = {i: merge(a.get(i), b.get(i)) for i in {*a, *b}}
    rows, open_ones = classify(merged, kept)
    reply = prices["answer"] if isinstance(prices, dict) and isinstance(prices.get("answer"), str) else ""
    price, extras = read_prices(reply), read_extras(reply)
    read_on = re.sub(r"[^0-9A-Za-z: .-]", "", str(read_on))
    header = ("| Level | Model | Price in / out (USD per 1M tokens) | Cache read / write (USD per 1M tokens) | "
              "Context window (tokens) | Default effort | "
              "Past a prompt length (tokens: in / out, cache read / write) | Quote | Read |")
    lines = [header, "|---|---|---|---|---|---|---|---|---|"]
    for level, model_id in rows:
        p = price.get(model_id)
        cost = f"{p[0]:g} / {p[1]:g}" if p else "not found"
        cache = f"{shown(p[2])} / {shown(p[3])}" if p else "not found"
        window = f"{p[4]}" if p and p[4] else "not found"
        quote = " ".join((merged[model_id]["quotes"] or [""])[0].split())
        quote = link_urls(quote.replace("\\", "\\\\").replace("|", "\\|"))
        lines.append(f"| {level} | {model_id} | {cost} | {cache} | {window} | "
                     f"{' | '.join(extras.get(model_id, ('', '')))} | {quote} | {read_on} |")
    for model_id in open_ones:
        lines.append(f"| {merged[model_id]['level']}? | {model_id} | {'— | ' * 5}the work owner decides | {read_on} |")
    return "\n".join(lines)


def main(argv):
    p = argparse.ArgumentParser(prog="model_levels.py", description="See this script's header.")
    p.add_argument("--vendors", help="another vendors table")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pages").add_argument("vendor")
    q = sub.add_parser("prompt")
    q.add_argument("vendor")
    q.add_argument("ids", nargs="*")
    pp = sub.add_parser("price-prompt")
    pp.add_argument("vendor")
    pp.add_argument("ids", nargs="+")
    tb = sub.add_parser("table")
    tb.add_argument("answer_a")
    tb.add_argument("answer_b")
    tb.add_argument("--prices")
    tb.add_argument("--kept", type=int, default=GENERATIONS_KEPT)
    tb.add_argument("--on", default="")
    a = p.parse_args(argv)
    if a.cmd == "table":
        return write_table(a)
    try:
        tbl = vendors(a.vendors) if a.vendors else vendors()
    except (OSError, ValueError, RecursionError) as err:
        print(f"model levels: {err}", file=sys.stderr)
        return 1
    if not isinstance(tbl, dict):
        print("model levels: a vendors table is a JSON object", file=sys.stderr)
        return 1
    if a.vendor not in tbl:
        print(f"unknown vendor {a.vendor!r}: one of {', '.join(tbl)}", file=sys.stderr)
        return 2
    try:
        if a.cmd == "pages":
            print("\n".join(pages(a.vendor, tbl)))
        elif a.cmd == "prompt":
            print(prompt(a.vendor, a.ids, tbl))
        else:
            print(price_prompt(a.vendor, a.ids, tbl))
    except (KeyError, TypeError) as err:
        print(f"model levels: vendor {a.vendor!r} in the vendors table is incomplete ({err})", file=sys.stderr)
        return 1
    return 0


def write_table(a):
    if a.kept < 0:
        print("model levels: --kept is 0 or more", file=sys.stderr)
        return 2

    def load(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    try:
        print(table(load(a.answer_a), load(a.answer_b), load(a.prices) if a.prices else None, a.kept, a.on))
    except (OSError, ValueError, RecursionError) as err:
        print(f"model levels: {err}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
