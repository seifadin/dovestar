"""Dovestar levels: which level (lite, entry, middle, top) a model running at an effort is, what it costs, and which
effort each role runs at (decision 0032).

The settings' Models rows (models.json, or an overrides file's) name one model per level, with its default effort. A
level belongs to the pair of a model and an effort: the model's row gives it, and an effort moves it only where the row
says so (`efforts`: {effort: level}, written only when the vendor's own page compares the two), by one step at most and
never to top. No row says so today. Both are read from the host, never from what a model says of itself.
"""
ORDER = ("lite", "entry", "middle", "top")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
# Agents that check work run at this effort when a part is high-risk; every other agent at its model's default.
HIGH_RISK_EFFORT = "high"
CHECKING_ROLES = ("tester", "visual-checker", "reviewer", "auditor")
ROLES = ("explorer", "researcher", "orchestrator", "developer", *CHECKING_ROLES)   # those an agent can hold
RATES = ("input", "output", "cacheRead", "cacheWrite")
MILLION = 1_000_000


def plain(value):
    """A model's name or alias as compared: lower case, with no context size after it (opus[1m]); "" for no text."""
    text = value.strip().lower() if isinstance(value, str) else ""
    return text[:text.index("[")] if text.endswith("]") and "[" in text else text


def full_names(row):
    """A row's whole IDs: its model, and its start value when that is one too (an alias holds no digit)."""
    start = plain(row.get("start"))
    return [n for n in (plain(row.get("model")), start if any(c.isdigit() for c in start) else "") if n]


def held_names(models, model):
    """{level: the longest whole ID of its row that the model's name starts with} (claude-opus-5-5 before claude-opus-5;
    a dated snapshot is its model's), for the rows that have the longest of all; {} when none does."""
    name = plain(model)
    held = {level: max((n for n in full_names(row) if name.startswith(n)), key=len, default="")
            for level, row in (models or {}).items() if isinstance(row, dict)}
    longest = max(held.values(), key=len, default="")
    return {level: found for level, found in held.items() if longest and found == longest}


def row_of(models, model):
    """(level, row) of the row whose model this is (held_names); (None, None) when no row names it. Two levels on one
    model: the last by name."""
    level = max(held_names(models, model), default=None)
    return level, models[level] if level is not None else None


def runs_row(models, model, row):
    """Whether a model is this row's: the row that names it best (row_of) has the same model, so two levels on one model
    are both its, and claude-opus-5-6 is not claude-opus-5's."""
    found = row_of(models, model)[1]
    return found is not None and plain(found.get("model") or found.get("start")) == \
        plain(row.get("model") or row.get("start"))


def named(models, given, family=True):
    """The levels whose rows a call's model value names: those it is the alias or the ID of; else those of the row whose
    whole ID it starts with, the longest (a dated ID); else, with family, every row whose alias it holds,
    since an ID no row has can't be told from another way of writing one."""
    value = plain(given)
    rows = {level: row for level, row in (models or {}).items() if isinstance(row, dict)}
    exact = [level for level, row in rows.items()
             if value and value in (plain(row.get("start")), plain(row.get("model")))]
    if exact:
        return exact
    best = list(held_names(rows, value))
    if best or not family:
        return best
    return [level for level, row in rows.items() if plain(row.get("start")) and plain(row["start"]) in value]


def moved(level, row, effort):
    """The level a row's model is at an effort: the row's own, or the one its `efforts` give, kept within one step and
    below top; anything else in its place is ignored."""
    given = row.get("efforts") if isinstance(row, dict) else None
    if level not in ORDER or effort not in EFFORTS or not isinstance(given, dict):
        return level
    to = given.get(effort)
    if to not in ORDER or to == "top" or abs(ORDER.index(to) - ORDER.index(level)) > 1:
        return level
    return to


def level_of(models, model, effort=None):
    """The level of a model at an effort, or None when no row names the model."""
    level, row = row_of(models, model)
    return moved(level, row, effort)


def effort_for(role, high_risk, row=None, chosen=None):
    """The effort a role's agent runs at: the project's own choice for the role (Caps), else HIGH_RISK_EFFORT for an
    agent that checks high-risk parts, else its model's default (None when the row doesn't give one)."""
    if (chosen or {}).get(role) in EFFORTS:
        return chosen[role]
    if high_risk and role in CHECKING_ROLES:
        return HIGH_RISK_EFFORT
    default = (row or {}).get("effort")
    return default if default in EFFORTS else None


def capped(effort, *caps):
    """The effort under the lowest of the caps given (None: no cap)."""
    return min([effort, *(c for c in caps if c in EFFORTS)], key=EFFORTS.index)


def rates(row, prompt_tokens=0):
    """The row's prices (USD per 1M tokens) for a request of this many prompt tokens, cache reads and writes included:
    its longPrompt prices past their threshold, for the whole request."""
    long = row.get("longPrompt")
    if isinstance(long, dict) and isinstance(long.get("above"), (int, float)) and prompt_tokens > long["above"]:
        return {key: long.get(key) for key in RATES}
    return {key: row.get(key) for key in RATES}


def cost(row, usage):
    """The list price in USD of one request's tokens ({input, output, cacheRead, cacheWrite}), or None when the row
    lacks a price it needs."""
    price = rates(row, usage["input"] + usage["cacheRead"] + usage["cacheWrite"])
    if any(price[key] is None for key in RATES if usage[key]):
        return None
    return sum(usage[key] * price[key] for key in RATES if usage[key]) / MILLION
