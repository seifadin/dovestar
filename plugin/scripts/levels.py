"""Dovestar levels: which level (lite, entry, middle, top) the model of a session or an agent is.

The settings' Models rows (models.json, or an overrides file's) name one model per level. This is the one place that
matches a model to its row.
"""
ORDER = ("lite", "entry", "middle", "top")


def row_of(models, model):
    """(level, row) of the row whose model this is: its ID, or the longest ID it starts with (claude-opus-5-5 before
    claude-opus-5; a dated snapshot is its model's). (None, None) when no row names it."""
    if not isinstance(model, str) or not model:
        return None, None
    found = [(len(row["model"]), level) for level, row in (models or {}).items()
             if isinstance(row, dict) and isinstance(row.get("model"), str) and row["model"]
             and model.startswith(row["model"])]
    level = max(found)[1] if found else None
    return level, models[level] if level is not None else None
