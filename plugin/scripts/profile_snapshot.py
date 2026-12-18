"""Dovestar profile reader: the one parser of a project profile's machine-read sections.

parse(text) turns a profile's text into the dict the plan file keeps as its "profile" (and the guards
read); load_disk(cwd) reads .dovestar/profile.md from CLAUDE_PROJECT_DIR or cwd. The sections it reads:

  ## Checks            fullCommands: bullets "- `cmd`: …" (or, in plain text, every backticked command)
  ## Checks by path    commandsByPath: bullets "- `glob`: `cmd`, `cmd`" ("*" means every file)
  ## User interface    uiPaths: bullets with one backticked glob ("None" gives none)
  ## Shared paths      sharedPaths: bullets with one backticked glob (the shared components, builders and styles)
  ## Other projects    otherProjects: one name per bullet
  ## Accepted warnings, ## Delivery tools, ## Delivery commands: the bullets' text (a "none" line is no item)
  ## Extra audit checks   extraAudit: the lines of its fenced block ("label | regex | glob")
  ## Practices         practices: bullets "- NNNN: followed" or "- NNNN: not followed"
  ## Guard modes       guardModes: bullets "- check: block" or "- check: warn, N sprints left"
  ## Models            models: the table's Level, Model and Start value columns, its prices (in / out, cache
                       read / write) and context window

Usage: python3 profile_snapshot.py PROFILE.md   (prints the parsed JSON)
"""
import json
import os
import re
import sys

BACKTICKED = re.compile(r"`([^`]+)`")
RULE_WORDS = 2   # a path rule has a glob and at least one command
TABLE_ROWS = 3   # a table has its header, its rule and at least one row
PAIR = 2         # a price cell holds two prices: "in / out" or "read / write"
USAGE_ARGS = 2
BULLET = re.compile(r"^[ \t]*[-*][ \t]+(.+)$", re.MULTILINE)


def section(text, heading):
    """The body of "## heading" (up to the next "## "), or None when the profile has no such section."""
    found = re.search(r"^## " + re.escape(heading) + r"[ \t]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return found.group(1) if found else None


def bullets(body):
    return [m.strip() for m in BULLET.findall(body or "")]


def items(body):
    """Bullet texts without backticks; a "none" line is no item."""
    cleaned = [b.strip("`").strip() for b in bullets(body)]
    return [c for c in cleaned if c.lower().rstrip(".") != "none"]


def full_commands(body):
    if body is None:
        return []
    listed = [BACKTICKED.search(b).group(1) for b in bullets(body) if BACKTICKED.search(b)]
    return listed or BACKTICKED.findall(body)


def commands_by_path(body):
    rules = []
    for b in bullets(body):
        ticks = BACKTICKED.findall(b)
        if len(ticks) >= RULE_WORDS and b.lstrip().startswith("`"):
            rules.append({"paths": [ticks[0]], "commands": ticks[1:]})
    return rules


def ui_paths(body):
    return [m.group(1) for b in bullets(body) if (m := BACKTICKED.search(b))]


def fenced_lines(body):
    lines = []
    for block in re.findall(r"```[^\n]*\n(.*?)```", body or "", re.DOTALL):
        lines += [line.strip() for line in block.splitlines() if line.strip() and not line.strip().startswith("#")]
    return lines


def practices(body):
    return {m.group(1): m.group(2) == "followed"
            for m in re.finditer(r"^[ \t]*[-*][ \t]+(\d{4}):[ \t]*(not followed|followed)", body or "", re.MULTILINE)}


def guard_modes(body):
    modes = {}
    for b in bullets(body):
        m = re.match(r"`?([a-z][a-z0-9_]*)`?:\s*(block|warn)(?:,\s*(\d+)\s+sprints?\s+left)?", b)
        if m:
            modes[m.group(1)] = {"mode": m.group(2)}
            if m.group(3) is not None:
                modes[m.group(1)]["sprintsLeft"] = int(m.group(3))
    return modes


def models(body):
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in (body or "").splitlines()
            if line.strip().startswith("|")]
    if len(rows) < TABLE_ROWS:
        return {}
    header = [c.lower() for c in rows[0]]
    col = {name: i for i, name in enumerate(header)}
    if "level" not in col:
        return {}
    found = {}
    for row in rows[2:]:
        if len(row) < len(header):
            continue
        cell = {name: row[i] for name, i in col.items()}
        entry = {"model": cell.get("model", ""), "start": cell.get("start value", "")}
        entry.update(prices(cell))
        found[cell["level"].lower()] = entry
    return found


def amount(text):
    """A number 0 or more written in a table cell, else None."""
    try:
        value = float(text.replace(",", "").strip())
    except ValueError:
        return None
    return value if 0 <= value < float("inf") else None


def pair(text):
    """"4 / 20" → (4.0, 20.0); a side that isn't a number is None."""
    sides = (text or "").split("/")
    return (amount(sides[0]), amount(sides[1])) if len(sides) == PAIR else (None, None)


def prices(cell):
    """The row's prices (USD per 1M tokens) and context window (tokens), each None when the table lacks it."""
    price = next((v for k, v in cell.items() if k.startswith("price in / out")), "")
    cache = next((v for k, v in cell.items() if k.startswith("cache read / write")), "")
    window = next((v for k, v in cell.items() if k.startswith("context window")), "")
    (i, o), (r, w) = pair(price), pair(cache)
    size = tokens(window)
    return {"input": i, "output": o, "cacheRead": r, "cacheWrite": w, "window": int(size) if size else None}


def tokens(text):
    """A token count, written out or with K or M after it ("1000000", "1M", "200K"), else None."""
    text = (text or "").strip().upper()
    scale = {"K": 1_000, "M": 1_000_000}.get(text[-1:], 1)
    value = amount(text[:-1] if scale > 1 else text)
    return value * scale if value is not None else None


def parse(text, source="snapshot"):
    """The profile's machine-read sections as one dict (empty lists and maps for what's missing)."""
    def pick(heading):
        return section(text, heading)

    return {
        "source": source,
        "commandsByPath": commands_by_path(pick("Checks by path")),
        "fullCommands": full_commands(pick("Checks")),
        "uiPaths": ui_paths(pick("User interface")),
        "sharedPaths": ui_paths(pick("Shared paths")),
        "otherProjects": items(pick("Other projects")),
        "acceptedWarnings": [b for b in bullets(pick("Accepted warnings")) if b.lower().rstrip(".") != "none"],
        "extraAudit": fenced_lines(pick("Extra audit checks")),
        "deliveryTools": items(pick("Delivery tools")),
        "deliveryCommands": items(pick("Delivery commands")),
        "practices": practices(pick("Practices")),
        "guardModes": guard_modes(pick("Guard modes")),
        "models": models(pick("Models")),
    }


def project_root(cwd=None):
    """The project's folder: the nearest folder at or above CLAUDE_PROJECT_DIR, else at or above cwd, that holds
    .dovestar/profile.md; with no profile on disk, CLAUDE_PROJECT_DIR, else cwd. The hooks read the profile and
    the project's files from this one folder, so a session started above a clone still checks that clone."""
    starts = [s for s in (os.environ.get("CLAUDE_PROJECT_DIR"), cwd) if s]
    for start in starts:
        folder = os.path.abspath(start)
        while True:
            if os.path.isfile(os.path.join(folder, ".dovestar", "profile.md")):
                return folder
            parent = os.path.dirname(folder)
            if parent == folder:
                break
            folder = parent
    return starts[0] if starts else os.getcwd()


def disk_path(cwd=None):
    """The profile file on disk, in the project's folder (project_root); None when there is none."""
    path = os.path.join(project_root(cwd), ".dovestar", "profile.md")
    return path if os.path.isfile(path) else None


def load_disk(cwd=None):
    """The parsed profile on disk, or None when there is none or it can't be read."""
    path = disk_path(cwd)
    if not path:
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return parse(f.read(), "disk")
    except OSError:
        return None


if __name__ == "__main__":
    if len(sys.argv) != USAGE_ARGS:
        sys.stderr.write("usage: profile_snapshot.py PROFILE.md\n")
        sys.exit(2)
    with open(sys.argv[1], encoding="utf-8", errors="replace") as source:
        print(json.dumps(parse(source.read()), ensure_ascii=False, indent=1))
