"""Shared defensive curses operations."""

from __future__ import annotations

import curses
import unicodedata
from functools import lru_cache


@lru_cache(maxsize=4096)
def _cell_width(ch: str) -> int:
    if unicodedata.category(ch) in ("Mn", "Me", "Cf", "Cc"):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in "WF" else 1


def display_width(text: str) -> int:
    """Return the number of terminal cells *text* occupies."""
    if text.isascii():
        return len(text)
    return sum(map(_cell_width, text))


def clip_to_width(text: str, max_cells: int) -> str:
    """Return the longest prefix of *text* that fits in *max_cells* cells."""
    if text.isascii():
        return text[: max(0, max_cells)]
    used = 0
    for index, ch in enumerate(text):
        used += _cell_width(ch)
        if used > max_cells:
            return text[:index]
    return text


def safe_addstr(stdscr, y: int, x: int, text: str, attr: int = 0) -> None:
    """Draw clipped text without failing on a terminal edge."""
    height, width = stdscr.getmaxyx()
    if y < 0 or y >= height or x >= width:
        return
    if x < 0:
        text = text[-x:]
        x = 0
    text = clip_to_width(text, width - x - 1)
    if not text:
        return
    try:
        # Not addnstr: Python builds without wide curses count its limit in bytes.
        stdscr.addstr(y, x, text, attr)
    except (curses.error, OSError):
        pass


def prepare_screen() -> None:
    """Apply the terminal settings every app needs on entering curses."""
    # ncurses otherwise waits a full second after Esc for an escape sequence.
    curses.set_escdelay(25)
    try:
        curses.curs_set(0)
    except (curses.error, OSError):
        pass


def show_cursor() -> None:
    """Restore the cursor when supported by the active terminal."""
    try:
        curses.curs_set(1)
    except (curses.error, OSError):
        pass
