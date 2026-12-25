"""The adapter for OSV.dev, the open database of vulnerabilities (decision 0050): free, with no key, for every kind of
package. It is sent names and versions, nothing else.

A batch gives identifiers only (seen in a real answer on 2026-12-25, from the owner's Codespace), so each one's record
is read for its level and its aliases.
"""
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from vulnerabilities.port import WRONG_FORM, Finding, Unreachable, fetch, highest, ids_in, level_named

NAME = "OSV.dev"
BATCH = "https://api.osv.dev/v1/querybatch"
RECORD = "https://api.osv.dev/v1/vulns/"
AT_ONCE = 500    # packages in one request (up to 1,000 are taken)
PAGES = 20       # of one batch: past it the answer counts as unreadable, never as complete
READERS = 8
OTHER_NUMBER, TOO_MANY = "it answered for another number of packages", "its answer has too many pages"

# CVSS 3.0 and 3.1 base score (FIRST, Common Vulnerability Scoring System v3.1: Specification Document, 7.1 and 7.4).
METRICS = {"AV": {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}, "AC": {"L": 0.77, "H": 0.44},
           "UI": {"N": 0.85, "R": 0.62}, "C": {"H": 0.56, "L": 0.22, "N": 0.0}}
PRIVILEGES = {"U": {"N": 0.85, "L": 0.62, "H": 0.27}, "C": {"N": 0.85, "L": 0.68, "H": 0.5}}
RATINGS = ((9.0, "critical"), (7.0, "high"), (4.0, "medium"), (0.1, "low"))


def base_score(vector):
    """The base score of a CVSS 3 vector, or None."""
    if not re.match(r"CVSS:3\.[01]/", vector):
        return None
    given = dict(part.split(":", 1) for part in vector.split("/")[1:] if ":" in part)
    try:
        impact = 1 - (1 - METRICS["C"][given["C"]]) * (1 - METRICS["C"][given["I"]]) * (1 - METRICS["C"][given["A"]])
        changed = given["S"] == "C"
        ease = (8.22 * METRICS["AV"][given["AV"]] * METRICS["AC"][given["AC"]] * PRIVILEGES[given["S"]][given["PR"]]
                * METRICS["UI"][given["UI"]])
    except KeyError:
        return None
    total = 7.52 * (impact - 0.029) - 3.25 * (impact - 0.02) ** 15 if changed else 6.42 * impact
    if total <= 0:
        return 0.0
    score = round(min((1.08 if changed else 1) * (total + ease), 10) * 100_000)
    return (score if score % 10_000 == 0 else (score // 10_000 + 1) * 10_000) / 100_000


def level(record):
    """A record's level: malware by its identifier, else the higher of its database's own word and its CVSS 3 score."""
    if record["id"].startswith("MAL-"):
        return "malware"
    own = record.get("database_specific")
    found = [level_named(own.get("severity")) if isinstance(own, dict) else "unknown"]
    for given in record.get("severity") or []:
        score = base_score(given["score"]) if given.get("type") == "CVSS_V3" else None
        if score is not None:
            found.append(next((name for least, name in RATINGS if score >= least), "low"))
    return highest(found)


def hits(packages):
    """{identifier: the packages it is about}, every page of the answer read."""
    found, waiting = {}, [(p, None) for p in packages]
    for _ in range(PAGES):
        if not waiting:
            return found
        body = {"queries": [{"package": {"ecosystem": p.ecosystem, "name": p.name}, "version": p.version,
                             **({"page_token": token} if token else {})} for p, token in waiting]}
        results = fetch(BATCH, body)["results"]
        if len(results) != len(waiting):
            raise Unreachable(OTHER_NUMBER)
        later = []
        for (package, _), result in zip(waiting, results):
            if set(result) - {"vulns", "next_page_token"} or not isinstance(result.get("vulns", []), list):
                raise Unreachable(WRONG_FORM)
            for one in result.get("vulns", []):
                found.setdefault(one["id"], set()).add(package)
            if result.get("next_page_token"):
                later.append((package, result["next_page_token"]))
        waiting = later
    raise Unreachable(TOO_MANY)


def ask(packages):
    packages, found = sorted(packages), {}
    try:
        for start in range(0, len(packages), AT_ONCE):
            for name, about in hits(packages[start:start + AT_ONCE]).items():
                found.setdefault(name, set()).update(about)
        with ThreadPoolExecutor(READERS) as pool:
            records = list(pool.map(lambda name: fetch(RECORD + quote(name, safe="")), sorted(found)))
        return [Finding(package, ids_in([record["id"], *(record.get("aliases") or [])]), level(record), NAME)
                for name, record in zip(sorted(found), records) if not record.get("withdrawn")
                for package in sorted(found[name])]
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise Unreachable(WRONG_FORM) from error
