"""Main bookshelf application — curses entry point and screen manager."""

from __future__ import annotations

import curses
import sys

from terminal_arcade.ui import prepare_screen

from bookshelf.data.books import load_all_books
from bookshelf.data.quotes import QUOTES
from bookshelf.screens.book_detail import BookDetailScreen
from bookshelf.screens.collection import CollectionScreen
from bookshelf.screens.search import SearchScreen
from bookshelf.screens.shelf import ShelfScreen
from bookshelf.skill.config import load_recent_quotes
from bookshelf.storage import (
    format_quote,
    increment_stats,
    load_state,
    set_mark,
    set_quote_saved,
)
from bookshelf.ui.clipboard import copy_text
from bookshelf.ui.colors import init_colors
from bookshelf.ui.widgets import draw_help_overlay

MIN_WIDTH = 80
MIN_HEIGHT = 24

HELP_BINDINGS = [
    ("↑/↓ j/k", "Navigate books"),
    ("Enter/→", "Open book"),
    ("Esc q", "Back / Quit"),
    ("Tab", "Cycle genre filter"),
    ("/", "Search books"),
    ("f", "Toggle favorite"),
    ("c", "My collection"),
    ("r", "Random book"),
    ("←/→ n/p", "Browse quotes (detail)"),
    ("m", "Read on/off (detail)"),
    ("w", "Want to read on/off (detail)"),
    ("y", "Copy quote (detail)"),
    ("s", "Save or remove (Quotes tab)"),
    ("PgUp/PgDn", "Scroll fast"),
    ("?", "This help"),
]

MARK_ACTIONS = {
    "toggle_fav": "favorites",
    "toggle_read": "read",
    "toggle_want": "want_to_read",
}


def _quotes_by_title() -> dict[str, list]:
    grouped: dict[str, list] = {}
    for quote in QUOTES:
        grouped.setdefault(quote.book_title, []).append(quote)
    return grouped


def main(stdscr) -> None:
    # Setup
    prepare_screen()
    stdscr.nodelay(True)
    stdscr.timeout(50)  # 20 FPS
    init_colors()

    # Load data
    all_books = load_all_books()
    state = load_state()
    quotes = _quotes_by_title()

    # Screen stack
    shelf = ShelfScreen(all_books, state, quotes)
    screen_stack: list = [shelf]
    show_help = False

    while True:
        h, w = stdscr.getmaxyx()

        # Size check
        if h < MIN_HEIGHT or w < MIN_WIDTH:
            stdscr.erase()
            msg = f"Terminal too small ({w}x{h}). Need {MIN_WIDTH}x{MIN_HEIGHT}."
            try:
                stdscr.addstr(h // 2, max(0, (w - len(msg)) // 2), msg)
            except curses.error:
                pass
            stdscr.refresh()
            key = stdscr.getch()
            if key in (ord("q"), ord("Q"), 27):
                break
            continue

        current = screen_stack[-1]

        # Render
        current.render(stdscr)

        if show_help:
            draw_help_overlay(stdscr, HELP_BINDINGS)

        stdscr.refresh()

        # Input
        key = stdscr.getch()
        if key == -1:
            continue

        # Help toggle
        if show_help:
            show_help = False
            continue

        action = current.handle_input(key)

        if action == "quit":
            break
        elif action == "back":
            screen_stack.pop()
        elif action in ("open", "random"):
            book = current.random_book() if action == "random" else current.selected_book()
            if book:
                state.update(increment_stats(books_explored=1))
                screen_stack.append(BookDetailScreen(book, quotes.get(book.title, []), state))
        elif action == "search":
            screen_stack.append(SearchScreen(all_books))
        elif action == "collection":
            state.update(load_state())
            screen_stack.append(CollectionScreen(all_books, state, load_recent_quotes()))
        elif action in MARK_ACTIONS:
            mark = MARK_ACTIONS[action]
            title = current.selected_book().title
            state.update(set_mark(mark, title, title not in state[mark]))
        elif action == "copy":
            quote = current.selected_quote()
            current.show_notice(
                copy_text(format_quote(quote.text, quote.book_title, quote.author))
            )
        elif action == "toggle_quote":
            quote = current.selected_quote()
            state.update(set_quote_saved(quote, quote not in state["saved_quotes"]))
        elif action == "help":
            show_help = True
        elif isinstance(current, BookDetailScreen) and key in (
            curses.KEY_RIGHT, ord("n"), ord("N")
        ):
            state.update(increment_stats(quotes_seen=1))


def run() -> None:
    """Entry point for the bookshelf app."""
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    run()
