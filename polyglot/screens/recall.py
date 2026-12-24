"""Phrase cards — one phrase in full, and five-card recall."""

from __future__ import annotations

import curses
import textwrap

from polyglot.data.pairs import LanguagePair, PhraseEntry
from polyglot.skill.phrase_picker import recall_cards, record_recall
from polyglot.ui.widgets import OPEN_KEYS, draw_centered, draw_too_small, safe_addstr

CARD_COUNT = 5
QUIT_KEYS = {ord("q"), ord("Q"), 27}
KNEW_KEYS = {ord("y"), ord("Y")}
MISSED_KEYS = {ord("n"), ord("N")}


def _ask(stdscr, draw, keys: set[int]) -> int:
    """Redraw until one of *keys* or a quit key is pressed, and return it."""
    while True:
        too_small = draw_too_small(stdscr)
        if not too_small:
            stdscr.erase()
            draw()
            stdscr.refresh()
        key = stdscr.getch()
        if key in QUIT_KEYS or (key in keys and not too_small):
            return key


def _draw_card(stdscr, entry: PhraseEntry, has_color: bool, *, revealed: bool = True) -> None:
    width = stdscr.getmaxyx()[1]
    colors = [curses.color_pair(n) if has_color else 0 for n in (2, 4, 5)]
    parts = [(entry.target, colors[0] | curses.A_BOLD)]
    if revealed:
        parts += [
            (entry.source, colors[1]),
            (entry.pronunciation and f"[{entry.pronunciation}]", colors[2]),
            (entry.note and f"note: {entry.note}", curses.A_DIM),
        ]
    y = 5
    for text, attr in parts:
        lines = textwrap.wrap(text, min(100, width - 8))
        for line in lines:
            safe_addstr(stdscr, y, 4, line, attr)
            y += 1
        y += bool(lines)


def open_card(stdscr, entry: PhraseEntry, has_color: bool) -> None:
    """Show everything about one phrase until a key closes it."""
    def draw() -> None:
        _draw_card(stdscr, entry, has_color)
        draw_centered(stdscr, stdscr.getmaxyx()[0] - 2, "Enter/Q back", curses.A_DIM)

    _ask(stdscr, draw, OPEN_KEYS)


def open_recall(stdscr, pair: LanguagePair, has_color: bool) -> None:
    """Ask for up to five phrases already shown for the pair."""
    shown, unseen = recall_cards(pair, CARD_COUNT)
    if unseen:
        def offer() -> None:
            count = f"{len(shown)} phrase{'' if len(shown) == 1 else 's'}"
            draw_centered(stdscr, 5, f"You have seen {count} from {pair.label} so far.", curses.A_BOLD)
            draw_centered(stdscr, 7, f"Recall needs {CARD_COUNT}. Fill up with {len(unseen)} you have not seen?")
            draw_centered(stdscr, stdscr.getmaxyx()[0] - 2, "Space start   Q back", curses.A_DIM)

        if _ask(stdscr, offer, OPEN_KEYS) in QUIT_KEYS:
            return

    cards = shown + unseen
    for number, entry in enumerate(cards, 1):
        for revealed, keys, hint in (
            (False, OPEN_KEYS, "Space reveal   Q stop"),
            (True, KNEW_KEYS | MISSED_KEYS, "Y knew it   N did not   Q stop"),
        ):
            def draw() -> None:
                draw_centered(stdscr, 1, f"Recall — {pair.label}   card {number} of {len(cards)}", curses.A_BOLD)
                _draw_card(stdscr, entry, has_color, revealed=revealed)
                draw_centered(stdscr, stdscr.getmaxyx()[0] - 2, hint, curses.A_DIM)

            key = _ask(stdscr, draw, keys)
            if key in QUIT_KEYS:
                return
        record_recall(pair.id, entry.target, key in KNEW_KEYS)
