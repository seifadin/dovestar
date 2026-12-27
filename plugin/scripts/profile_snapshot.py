"""Dovestar profile reader: the one parser of a project profile's machine-read sections.

parse(text) turns a profile's text into the dict the plan file keeps as its "profile" (and the guards
read); load_disk(cwd) gives the settings in layers (layered: built-in, detected, then the project's
.dovestar/profile.md, found from CLAUDE_PROJECT_DIR or cwd). The sections it reads:

  ## Checks            fullCommands: bullets "- `cmd`: …" (or, in plain text, every backticked command)
  ## Checks by path    commandsByPath: bullets "- `glob`: `cmd`, `cmd`" ("*" means every file)
  ## User interface    uiPaths: bullets with one backticked glob ("None" gives none)
  ## Shared paths      sharedPaths: bullets with one backticked glob (the shared components, builders and styles)
  ## Other projects    otherProjects: one name per bullet
  ## Accepted warnings, ## Delivery tools, ## Delivery commands: the bullets' text (a "none" line is no item)
  ## Extra audit checks   extraAudit: the lines of its fenced block ("label | regex | glob")
  ## Practices         practices: bullets "- NNNN: followed" or "- NNNN: not followed"
  ## Guard modes       guardModes: bullets "- check: block" or "- check: warn, N sprints left"
  ## Caps              caps: levels, efforts, budgets, learned limits and the vulnerability check, one
                       "- setting: value" line each
  ## Models            models: the table's Level, Model and Start value columns, its prices (in / out, cache
                       read / write) and context window

Usage: python3 profile_snapshot.py PROFILE.md          (prints one file, parsed)
       python3 profile_snapshot.py --layers PROJECT_DIR (prints the settings the guards read: built-in values,
                                                        the project's detected facts, its overrides file)
"""
import json
import os
import re
import sys

import levels
import project_facts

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
        m = re.match(r"`?([a-z][a-z0-9_]*)`?:\s*(block|warn|deny)(?:,\s*(\d+)\s+sprints?\s+left)?", b)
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
        entry.update({k: v for k, v in {"effort": default_effort(cell), "efforts": level_at(cell),
                                        "longPrompt": long_prompt(cell)}.items() if v})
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


def default_effort(cell):
    given = cell.get("default effort", "").lower()
    return given if given in levels.EFFORTS else None


def level_at(cell):
    """"xhigh: entry, max: entry" → the levels an effort gives this model (levels.level_of keeps them in bounds)."""
    found = {}
    for said in cell.get("level at effort", "").lower().split(","):
        effort, _, level = (part.strip() for part in said.partition(":"))
        if effort in levels.EFFORTS and level in levels.ORDER:
            found[effort] = level
    return found


def long_prompt(cell):
    """"100000: 0.5 / 2.5, 0.05 / 0.625" → the prices past that many prompt tokens (in / out, cache read / write)."""
    above, _, said = next((v for k, v in cell.items() if k.startswith("past a prompt length")), "").partition(":")
    price, _, cache = said.partition(",")
    size, given = tokens(above), (*pair(price), *pair(cache))
    return {"above": int(size), **dict(zip(levels.RATES, given))} if size and None not in given else None


# The Caps section's lines, "- <setting>: <value>". Those a script reads are below; the others are read by the skills.
CAPS_READ_BY_SKILLS = ("agents running at once", "stall time")
CAPS_NUMBERS = {"agent runs": "agentRuns", "budget in tokens": "tokens", "budget in usd": "usd"}


def caps(body):
    """The Caps section: {roleLevels, roleEfforts, levels, effort, agentRuns, tokens, usd, learned,
    vulnerabilities, pushesOff, unread}. Each key only when a line gives it; unread: the lines no script and no skill
    knows, for the session's health check."""
    found = {}
    for line in items(body):
        name, _, value = (part.strip().lower().rstrip(".") for part in line.replace("`", "").partition(":"))
        of = re.fullmatch(r"(level|effort) of (?:the )?([a-z-]+)", name)
        if of and of[2] in levels.ROLES and value in (levels.ORDER if of[1] == "level" else levels.EFFORTS):
            found.setdefault("roleLevels" if of[1] == "level" else "roleEfforts", {})[of[2]] = value
        elif name == "levels allowed" and all(v.strip() in levels.ORDER for v in value.split(",")):
            found["levels"] = [v.strip() for v in value.split(",")]
        elif name == "highest effort" and value in levels.EFFORTS:
            found["effort"] = value
        elif name == "learned limits" and value in ("on", "off"):
            found["learned"] = value == "on"
        elif name == "vulnerability check" and re.match(r"(?:on|off)\b", value):   # off, whatever is said after it
            found["vulnerabilities"] = not value.startswith("off")
        elif name == "pushes off in programs" and value in ("on", "off"):
            found["pushesOff"] = value == "on"
        elif name in CAPS_NUMBERS and tokens(value.lstrip("$")) is not None:
            found[CAPS_NUMBERS[name]] = tokens(value.lstrip("$"))
        elif name not in CAPS_READ_BY_SKILLS:
            found.setdefault("unread", []).append(line)
    return found


def tokens(text):
    """A token count, written out or with K or M after it ("1000000", "1M", "200K"), else None."""
    text = (text or "").strip().upper()
    scale = {"K": 1_000, "M": 1_000_000}.get(text[-1:], 1)
    value = amount(text[:-1] if scale > 1 else text)
    return value * scale if value is not None else None


def parse(text, source="snapshot"):
    """The profile's machine-read sections as one dict (empty lists and maps for what's missing)."""
    text = text.replace("\r\n", "\n")
    def pick(heading):
        return section(text, heading)

    found = {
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
        "caps": caps(pick("Caps")),
    }
    found["present"] = [key for key, heading in SECTIONS.items() if pick(heading) is not None]
    return found


# Each machine-read key and the profile heading it comes from: a key whose heading the file has is the file's,
# however short; one it lacks comes from the layers below (decision 0023).
SECTIONS = {"commandsByPath": "Checks by path", "fullCommands": "Checks", "uiPaths": "User interface",
            "sharedPaths": "Shared paths", "otherProjects": "Other projects", "acceptedWarnings": "Accepted warnings",
            "extraAudit": "Extra audit checks", "deliveryTools": "Delivery tools",
            "deliveryCommands": "Delivery commands", "practices": "Practices", "guardModes": "Guard modes",
            "models": "Models", "caps": "Caps"}


def built_in():
    """The plugin's own layer: every key empty but the model levels, read from the vendor's pages and shipped
    with the plugin (models.json)."""
    shipped = read_shipped("models.json")
    layer = {key: ({} if key in ("practices", "guardModes", "models", "caps") else []) for key in SECTIONS}
    layer["models"] = shipped.get("levels") if isinstance(shipped.get("levels"), dict) else {}
    return layer


def with_shipped(row, shipped):
    """An overrides row, with what it leaves out about efforts and long prompts taken from the built-in row of the same
    model (a table written before these columns existed says nothing of them)."""
    if not isinstance(shipped, dict) or shipped.get("model") != row.get("model"):
        return row
    return {**{k: shipped[k] for k in ("effort", "efforts", "longPrompt") if k in shipped}, **row}


def read_shipped(name):
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), name), encoding="utf-8") as f:
            found = json.load(f)
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def layered(file_text=None, root=None, source="layers", hooks=False):
    """The settings every guard reads, in layers (decisions 0023 and 0025): the plugin's built-in values, then what
    the project's own files declare (project_facts: checks, the checks for each path, interface and shared paths,
    practices), then an overrides file the owner asked for, each key from the highest layer that sets it.
    "from" names each key's layer, for the settings skill."""
    result, origin = built_in(), dict.fromkeys(SECTIONS, "built-in")
    facts = project_facts.detect(root, hooks) if root else {}
    for key in ("fullCommands", "commandsByPath", "uiPaths", "sharedPaths"):
        if facts.get(key):
            result[key], origin[key] = facts[key], "detected"
    if facts.get("practices"):
        result["practices"], origin["practices"] = {**result["practices"], **facts["practices"]}, "detected"
    if file_text is not None:
        given = parse(file_text, source)
        for key in given.get("present", []):
            if key == "models":   # rows replace the built-in levels they name; a level they don't name stays
                if (section(file_text.replace("\r\n", "\n"), "Models") or "").strip().lower().rstrip(".") == "none":
                    result["models"], origin["models"] = {}, "file"   # "none", as in every section: no levels
                elif given["models"]:
                    result["models"], origin["models"] = {**result["models"], **{
                        level: with_shipped(row, result["models"].get(level)) for level, row in given["models"].items()
                    }}, "file"
                continue
            result[key], origin[key] = given[key], "file"
    result.update({"source": source, "from": origin, "factSources": facts.get("factSources", {}),
                   "hooksInstalled": facts.get("hooksInstalled")})
    return result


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


def load_disk(cwd=None, explicit=False, hooks=False):
    """The settings as the layers give them for the project at cwd: built-in, detected, and its overrides file
    when it has one (a file that can't be read counts as none). With explicit, cwd is the project's folder itself,
    whatever CLAUDE_PROJECT_DIR says. With hooks, the layers also say whether the project's git hooks run (None
    without it)."""
    if explicit:
        root = os.path.abspath(cwd)
        found = os.path.join(root, ".dovestar", "profile.md")
        path, text = (found if os.path.isfile(found) else None), None
    else:
        root, path, text = project_root(cwd), disk_path(cwd), None
    if path:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            text = None
    return layered(text, root, "disk", hooks)


if __name__ == "__main__":
    if len(sys.argv) == USAGE_ARGS + 1 and sys.argv[1] == "--layers":
        print(json.dumps(load_disk(sys.argv[2], explicit=True, hooks=True), ensure_ascii=False, indent=1))
        sys.exit(0)
    if len(sys.argv) != USAGE_ARGS:
        sys.stderr.write("usage: profile_snapshot.py PROFILE.md | --layers PROJECT_DIR\n")
        sys.exit(2)
    with open(sys.argv[1], encoding="utf-8", errors="replace") as source:
        print(json.dumps(parse(source.read()), ensure_ascii=False, indent=1))
