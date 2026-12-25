"""python3 <plugin folder>/scripts/sources [--area A,B] [--category C] [--scale S] [--most N]

Prints the few sources of the catalogue that fit the labels of the work, each with its link and licence."""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sources
from sources.port import AREAS, CATEGORIES, SCALES


def labels(known):
    def read(text):
        given = [word.strip() for word in text.split(",") if word.strip()]
        if not given or set(given) - set(known):
            why = f"one or more of: {', '.join(known)}"
            raise argparse.ArgumentTypeError(why)
        return given
    return read


def main():
    asked = argparse.ArgumentParser(prog="sources", description="The sources that fit a piece of work.")
    asked.add_argument("--area", type=labels(AREAS), default=[], help=f"SWEBOK's areas: {', '.join(AREAS)}")
    asked.add_argument("--category", type=labels(CATEGORIES), default=[], help=f"the cards': {', '.join(CATEGORIES)}")
    asked.add_argument("--scale", choices=SCALES, help="who the work is done by")
    asked.add_argument("--most", type=int, default=sources.MOST, help="how many at most")
    given = asked.parse_args()
    if not given.area and not given.category:
        asked.error("give --area, --category or both")
    found = sources.pick(sources.catalogue(), given.area, given.category, given.scale, max(1, given.most))
    print("\n".join(sources.described(one) for one in found) or "No source in the catalogue fits these labels.")


if __name__ == "__main__":
    main()
