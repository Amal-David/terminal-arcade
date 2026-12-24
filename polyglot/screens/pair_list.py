"""Pair list — pick one of N language pairs from a scrolling, filterable list."""

from __future__ import annotations

import curses

from polyglot.data.content_loader import ALL_PAIRS, get_pair
from polyglot.data.pairs import LanguagePair
from polyglot.storage import load_config
from polyglot.ui.widgets import OPEN_KEYS, draw_centered, draw_too_small, first_visible, init_colors, safe_addstr
from terminal_arcade.ui import prepare_screen

LIST_TOP = 5
ESC = 27
QUIT_KEYS = {ord("q"), ord("Q")}
INSTALL_KEYS = {ord("i"), ord("I")}
CADENCE_KEYS = {ord("c"), ord("C")}
BACKSPACE_KEYS = {curses.KEY_BACKSPACE, 127, 8}
MOVES = {
    curses.KEY_UP: -1,
    curses.KEY_DOWN: 1,
    curses.KEY_PPAGE: -10,
    curses.KEY_NPAGE: 10,
    curses.KEY_HOME: -len(ALL_PAIRS),
    curses.KEY_END: len(ALL_PAIRS),
    ord("k"): -1,
    ord("K"): -1,
    ord("j"): 1,
    ord("J"): 1,
}


def _ordered_pairs(config: dict) -> tuple[list[LanguagePair], dict[str, str]]:
    """Return every pair, active then recent first, and the badges by pair id."""
    active_id, history = config.get("active_pair_id"), config.get("pair_history")
    badges = {}
    for pair_id in [active_id, *(reversed(history) if isinstance(history, list) else ())]:
        if isinstance(pair_id, str) and get_pair(pair_id):
            badges.setdefault(pair_id, "● active" if pair_id == active_id else "recent")
    first = [get_pair(i) for i in badges]
    return first + [p for p in ALL_PAIRS if p.id not in badges], badges


def _matches(pair: LanguagePair, query: str) -> bool:
    # Match from the start: "is" (Icelandic) is inside "English", so inside every pair.
    names = f"{pair.id} {pair.target_code} {pair.source_lang} {pair.target_lang}".lower().split()
    return all(any(name.startswith(word) for name in names) for word in query.lower().split())


def _render(
    stdscr,
    pairs: list[LanguagePair],
    selected: int,
    badges: dict[str, str],
    query: str,
    typing: bool,
    has_color: bool,
) -> None:
    stdscr.erase()
    height, width = stdscr.getmaxyx()

    title_attr = curses.color_pair(2) | curses.A_BOLD if has_color else curses.A_BOLD
    draw_centered(stdscr, 1, "POLYGLOT — pick a language to learn", title_attr)
    draw_centered(stdscr, 2, "The installed hook shows a phrase from the active pair as you work.", curses.A_DIM)

    left = max(2, (width - 76) // 2)
    if typing or query:
        safe_addstr(stdscr, 3, left, f"/{query}{'_' if typing else ''}", curses.A_BOLD)
    if not pairs:
        safe_addstr(stdscr, LIST_TOP, left, "No language name or code matches.")

    visible = height - LIST_TOP - 4
    top = first_visible(selected, visible, len(pairs))
    for row, pair in enumerate(pairs[top : top + visible]):
        y = LIST_TOP + row
        attr = curses.color_pair(4) if has_color else 0
        if top + row == selected:
            attr = (curses.color_pair(1) if has_color else 0) | curses.A_BOLD
            safe_addstr(stdscr, y, left, "›", attr)
        badge_attr = curses.color_pair(3) | curses.A_BOLD if has_color else curses.A_BOLD
        safe_addstr(stdscr, y, left + 2, pair.label, attr)
        safe_addstr(stdscr, y, left + 28, pair.id, curses.A_DIM)
        safe_addstr(stdscr, y, left + 36, badges.get(pair.id, ""), badge_attr)
        # Last, because terminals disagree on the width of flags and native scripts.
        safe_addstr(stdscr, y, left + 48, f"{pair.display_native}  {pair.flag}", attr)

    position = f"{selected + 1 if pairs else 0} of {len(pairs)}"
    draw_centered(stdscr, height - 3, position, curses.A_DIM)
    footer = (
        "type a language name or code   ↑/↓ move   Enter open   Esc clear filter"
        if typing
        else "↑/↓ PgUp/PgDn move   / filter   Enter open   I install   C cadence   Q quit"
    )
    draw_centered(stdscr, height - 2, footer, curses.A_DIM)
    stdscr.refresh()


def open_pair_list(stdscr, pair_id: str | None = None, query: str = "") -> tuple[str, str | None, str]:
    """Return (action, pair id, filter); action is 'quit', 'open', 'install' or 'cadence'."""
    prepare_screen()
    stdscr.keypad(True)
    stdscr.timeout(150)
    has_color = init_colors()

    ordered, badges = _ordered_pairs(load_config())
    typing = False
    while True:
        if draw_too_small(stdscr):
            if stdscr.getch() in QUIT_KEYS | {ESC}:
                return "quit", pair_id, query
            continue
        pairs = [p for p in ordered if _matches(p, query)]
        ids = [p.id for p in pairs]
        selected = ids.index(pair_id) if pair_id in ids else 0
        _render(stdscr, pairs, selected, badges, query, typing, has_color)
        key = stdscr.getch()
        if key == -1:
            continue
        if key == ESC:
            if not (typing or query):
                return "quit", pair_id, query
            if pairs:
                pair_id = ids[selected]
            typing, query = False, ""
        elif typing and key in BACKSPACE_KEYS:
            query, pair_id = query[:-1], None
        elif typing and ord(" ") <= key <= ord("~"):
            query, pair_id = query + chr(key), None
        elif key in QUIT_KEYS:
            return "quit", pair_id, query
        elif key == ord("/"):
            typing = True
        elif key in CADENCE_KEYS:
            return "cadence", pair_id, query
        elif pairs:
            pair_id = ids[selected]
            if key in OPEN_KEYS:
                return "open", pair_id, query
            if key in INSTALL_KEYS:
                return "install", pair_id, query
            pair_id = ids[max(0, min(selected + MOVES.get(key, 0), len(ids) - 1))]
