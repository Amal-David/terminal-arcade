"""Polyglot cabinet — curses launcher for browsing 70 language pairs."""

from __future__ import annotations

import curses
import sys

from polyglot.data.content_loader import get_pair
from polyglot.screens.installer_screen import run_install_flow
from polyglot.screens.pair_detail import open_detail
from polyglot.screens.pair_list import open_pair_list


def _run_cadence_outside_curses() -> None:
    from polyglot.skill.cadence import main as cadence_main
    print()
    print("Current cadence:")
    cadence_main([])
    print()
    try:
        raw = input("New cadence value (blank to keep, append ' c' for codex-only or ' b' for both): ").strip()
    except EOFError:
        raw = ""
    if not raw:
        return
    parts = raw.split()
    try:
        value = int(parts[0])
    except ValueError:
        print(f"Invalid cadence: {parts[0]}")
        try:
            input("Press Enter to continue...")
        except EOFError:
            pass
        return
    suffix = parts[1].lower() if len(parts) > 1 else ""
    args = [str(value)]
    if suffix.startswith("c"):
        args.append("--codex")
    elif suffix.startswith("b"):
        args.append("--both")
    cadence_main(args)
    print()
    try:
        input("Press Enter to return to the cabinet...")
    except EOFError:
        pass


def _curses_main(stdscr, pair_id: str | None, query: str) -> tuple[str, str | None, str]:
    while True:
        action, pair_id, query = open_pair_list(stdscr, pair_id, query)
        if action == "open":
            action = open_detail(stdscr, get_pair(pair_id))
        if action != "back":
            return action, pair_id, query


def run() -> None:
    """Entry point — wrap curses, dispatch out-of-curses install/cadence flows."""
    pair_id, query = None, ""
    while True:
        try:
            action, pair_id, query = curses.wrapper(_curses_main, pair_id, query)
            if action == "quit":
                return
            if action == "cadence":
                _run_cadence_outside_curses()
            else:
                run_install_flow(get_pair(pair_id), print_only=action == "print")
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        sys.exit(0)
