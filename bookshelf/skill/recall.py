#!/usr/bin/env python3
"""Print the last quote the ambient hook showed, and optionally save it.

Usage:
    python3 -m bookshelf.skill.recall           # print the last quote
    python3 -m bookshelf.skill.recall --save    # print it and keep it in the collection
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bookshelf.skill.config import load_recent_quotes  # noqa: E402
from bookshelf.storage import format_quote, set_quote_saved  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bookshelf.skill.recall",
        description="Print the last quote the ambient hook showed.",
    )
    parser.add_argument(
        "--save",
        action="store_true",
        help="Also save it to the Quotes tab of your collection.",
    )
    args = parser.parse_args(argv)

    recent = load_recent_quotes()
    if not recent:
        print("The ambient hook has not recorded a quote yet.", file=sys.stderr)
        return 1

    print(format_quote(**recent[0]))
    if args.save:
        set_quote_saved(recent[0], True)
        print("\nSaved. See the Quotes tab of your collection.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
