"""Drawing helpers reused across polyglot screens."""

from __future__ import annotations

import curses

from terminal_arcade.ui import display_width, safe_addstr

MIN_WIDTH = 80
MIN_HEIGHT = 24
OPEN_KEYS = {curses.KEY_ENTER, 10, 13, ord(" ")}


def draw_box(stdscr, y: int, x: int, width: int, height: int, attr: int = 0) -> None:
    if width < 2 or height < 2:
        return
    safe_addstr(stdscr, y, x, "╔" + "═" * (width - 2) + "╗", attr)
    for row in range(1, height - 1):
        safe_addstr(stdscr, y + row, x, "║", attr)
        safe_addstr(stdscr, y + row, x + width - 1, "║", attr)
    safe_addstr(stdscr, y + height - 1, x, "╚" + "═" * (width - 2) + "╝", attr)


def init_colors() -> bool:
    if not curses.has_colors():
        return False
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)
    curses.init_pair(2, curses.COLOR_YELLOW, -1)
    curses.init_pair(3, curses.COLOR_GREEN, -1)
    curses.init_pair(4, -1, -1)
    curses.init_pair(5, curses.COLOR_MAGENTA, -1)
    return True


def draw_centered(stdscr, y: int, text: str, attr: int = 0) -> None:
    width = stdscr.getmaxyx()[1]
    safe_addstr(stdscr, y, max(0, (width - display_width(text)) // 2), text, attr)


def draw_too_small(stdscr) -> bool:
    """Explain a window below the minimum size; return whether it was too small."""
    height, width = stdscr.getmaxyx()
    if height >= MIN_HEIGHT and width >= MIN_WIDTH:
        return False
    stdscr.erase()
    draw_centered(stdscr, max(0, height // 2 - 1), f"Polyglot needs {MIN_WIDTH}x{MIN_HEIGHT}", curses.A_BOLD)
    draw_centered(stdscr, height // 2, f"This window is {width}x{height}. Q quits.")
    stdscr.refresh()
    return True


def first_visible(selected: int, visible: int, total: int) -> int:
    """Return the first row to draw so the selected one stays in view."""
    return max(0, min(selected - visible // 2, total - visible))
