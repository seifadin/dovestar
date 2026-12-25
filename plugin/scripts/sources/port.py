"""The sources port's shape (decision 0049): what the catalogue (catalogue.json) says of a standard, a guide or a body
of knowledge, and which labels it may carry.

The labels are the practice cards' own (category, applies to, when and where), with two more: the knowledge areas of
SWEBOK Guide 4.0, which shelve a source by its subject, and the scale of the work it is made for. A source with an MCP
server names it; reading one through its server or API is an adapter's work, and there is none yet, since none has shown
that it pays off.
"""
from dataclasses import dataclass

AREAS = ("requirements", "architecture", "design", "construction", "testing", "operations", "maintenance",
         "configuration", "management", "process", "models", "quality", "security", "professional-practice",
         "economics", "computing", "mathematics", "engineering")
SCALES = ("one", "small-team", "organisation")
CATEGORIES = ("process", "review", "testing", "security", "docs", "release", "tooling")   # the cards'


class NotASource(ValueError):
    def __init__(self, name, why):
        super().__init__(f"{name}: not allowed: {why}")


@dataclass(frozen=True)
class Source:
    id: str
    title: str
    link: str
    licence: str       # what may be done with it, in a sentence
    readable: bool     # whether an assistant may read it for the user; False: the link is for the user alone
    categories: tuple
    areas: tuple
    scales: tuple
    applies_to: str
    applies_when: str
    applies_where: str
    checked: str       # when its link and licence were last looked at
    server: str = ""   # its MCP server's page


KEYS = {"appliesTo": "applies_to", "appliesWhen": "applies_when", "appliesWhere": "applies_where"}
LISTS = {"categories": CATEGORIES, "areas": AREAS, "scales": SCALES}


def source(entry):
    """An entry of the catalogue as a Source; NotASource, saying why, for one with a wrong label or link."""
    given = {KEYS.get(k, k): tuple(v) if k in LISTS else v for k, v in entry.items()}
    try:
        made = Source(**given)
    except TypeError as error:
        raise NotASource(entry.get("id"), error) from error
    wrong = [v for k, known in LISTS.items() for v in getattr(made, k) if v not in known]
    wrong += [k for k in LISTS if not getattr(made, k)]
    if wrong or not made.link.startswith("https://") or not isinstance(made.readable, bool) or not made.licence:
        raise NotASource(made.id, ", ".join(wrong) or "its link, licence or readable")
    return made
