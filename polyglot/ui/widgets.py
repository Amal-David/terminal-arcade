"""Drawing helpers reused across polyglot screens."""

from __future__ import annotations

import curses

from terminal_arcade.ui import safe_addstr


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
    curses.init_pair(4, curses.COLOR_WHITE, -1)
    curses.init_pair(5, curses.COLOR_MAGENTA, -1)
    return True
