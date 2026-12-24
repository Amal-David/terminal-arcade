"""Collection screen — shows favorites, reading lists and quotes."""

from __future__ import annotations

import curses

from bookshelf.data.books import Book
from bookshelf.ui.ascii_art import GENRE_ICONS, truncate, wrap_text
from bookshelf.ui.colors import (
    BODY_TEXT,
    FAVORITE_HEART,
    GENRE_COLORS,
    QUOTE_TEXT,
    SHELF_FRAME,
    TITLE_HIGHLIGHT,
)
from bookshelf.ui.widgets import draw_centered, draw_status_bar, safe_addstr

TABS = ["Favorites", "Read", "Want to Read", "Quotes", "Stats"]


class CollectionScreen:
    """User's personal book collection."""

    def __init__(self, books: list[Book], state: dict, recent_quotes: list[dict]):
        self.all_books = books
        self.state = state
        self.recent_quotes = recent_quotes
        self.tab_idx = 0
        self.cursor = 0
        self.scroll_offset = 0

    def _current_list(self) -> list[Book]:
        """Get the book list for the current tab."""
        if self.tab_idx == 0:
            titles = set(self.state["favorites"])
        elif self.tab_idx == 1:
            titles = set(self.state["read"])
        elif self.tab_idx == 2:
            titles = set(self.state["want_to_read"])
        else:
            return []

        return [b for b in self.all_books if b.title in titles]

    def selected_book(self) -> Book | None:
        books = self._current_list()
        if 0 <= self.cursor < len(books):
            return books[self.cursor]
        return None

    def _quotes(self) -> list[dict]:
        """Recent quotes, then saved ones, newest first in each part."""
        if TABS[self.tab_idx] != "Quotes":
            return []
        return self.recent_quotes + self.state["saved_quotes"][::-1]

    def selected_quote(self) -> dict | None:
        quotes = self._quotes()
        if 0 <= self.cursor < len(quotes):
            return quotes[self.cursor]
        return None

    def handle_input(self, key: int) -> str | None:
        """Handle input. Returns action string or None.

        Actions: 'back', 'open', 'toggle_quote'
        """
        if key in (27, ord("q"), ord("Q"), curses.KEY_BACKSPACE, 127):
            return "back"
        elif key == 9:  # Tab
            self.tab_idx = (self.tab_idx + 1) % len(TABS)
            self.cursor = 0
            self.scroll_offset = 0
        elif key in (curses.KEY_BTAB,):
            self.tab_idx = (self.tab_idx - 1) % len(TABS)
            self.cursor = 0
            self.scroll_offset = 0
        elif key in (curses.KEY_UP, ord("k")):
            self.cursor = max(0, self.cursor - 1)
        elif key in (curses.KEY_DOWN, ord("j")):
            items = self._quotes() or self._current_list()
            self.cursor = max(0, min(len(items) - 1, self.cursor + 1))
        elif key in (10, 13, curses.KEY_ENTER):
            if self._current_list():
                return "open"
        elif key in (ord("s"), ord("S")) and self.selected_quote():
            return "toggle_quote"

        return None

    def render(self, stdscr) -> None:
        h, w = stdscr.getmaxyx()
        stdscr.erase()

        # Title
        safe_addstr(
            stdscr, 1, 2, " MY COLLECTION ",
            curses.color_pair(TITLE_HIGHLIGHT) | curses.A_BOLD,
        )

        # Tabs
        tab_x = 2
        for i, tab in enumerate(TABS):
            label = f" {tab} "
            if i == self.tab_idx:
                safe_addstr(stdscr, 3, tab_x, label, curses.A_REVERSE | curses.A_BOLD)
            else:
                safe_addstr(stdscr, 3, tab_x, label, curses.A_DIM)
            tab_x += len(label) + 1

        # Separator
        safe_addstr(
            stdscr, 4, 1, "─" * (w - 2),
            curses.color_pair(SHELF_FRAME) | curses.A_DIM,
        )

        hints = "Enter: Open"
        if TABS[self.tab_idx] == "Stats":
            self._render_stats(stdscr)
        elif TABS[self.tab_idx] == "Quotes":
            self._render_quotes(stdscr)
            saved = self.selected_quote() in self.state["saved_quotes"]
            hints = "s: Remove Quote" if saved else "s: Save Quote"
        else:
            # Book list view
            self._render_book_list(stdscr)

        draw_status_bar(stdscr, f" Tab: Switch Section  ↑↓: Navigate  {hints}  Esc: Back")

    def _render_stats(self, stdscr) -> None:
        h, w = stdscr.getmaxyx()
        y = 6

        stats = [
            ("Books Explored", str(self.state["books_explored"])),
            ("Quotes Seen", str(self.state["quotes_seen"])),
            ("Favorites", str(len(self.state["favorites"]))),
            ("Books Read", str(len(self.state["read"]))),
            ("Want to Read", str(len(self.state["want_to_read"]))),
            ("Total in Library", str(len(self.all_books))),
        ]

        for label, value in stats:
            if y >= h - 2:
                break
            safe_addstr(
                stdscr, y, 4, f"{label}:", curses.color_pair(BODY_TEXT),
            )
            safe_addstr(
                stdscr, y, 25, value,
                curses.color_pair(TITLE_HIGHLIGHT) | curses.A_BOLD,
            )
            y += 2

    def _render_quotes(self, stdscr) -> None:
        h, w = stdscr.getmaxyx()
        quotes = self._quotes()
        list_start = 5
        preview_y = h - 8  # separator, five lines of quote, attribution, status bar
        visible_rows = preview_y - list_start

        if not quotes:
            empty_msg = "No quotes yet. Quotes shown by the ambient hook appear here."
            draw_centered(stdscr, list_start + 2, empty_msg, curses.A_DIM)
            return

        # The list shrinks when a saved quote is removed
        self.cursor = min(self.cursor, len(quotes) - 1)

        rows: list = []
        for idx, quote in enumerate(quotes):
            if idx == 0 and self.recent_quotes:
                rows.append("RECENT")
            if idx == len(self.recent_quotes):
                rows.append("SAVED")
            if idx == self.cursor:
                cursor_row = len(rows)
            rows.append(quote)

        # The first quote also brings its heading into view
        self.scroll_offset = min(self.scroll_offset, cursor_row if self.cursor else 0)
        self.scroll_offset = max(self.scroll_offset, cursor_row - visible_rows + 1)

        visible = rows[self.scroll_offset:self.scroll_offset + visible_rows]
        for i, row in enumerate(visible):
            row_y = list_start + i
            if isinstance(row, str):
                safe_addstr(
                    stdscr, row_y, 2, row, curses.color_pair(SHELF_FRAME) | curses.A_BOLD
                )
                continue
            star = "★" if row in self.state["saved_quotes"] else " "
            line = f"  {star} {truncate(row['text'], w - 7)}"
            if self.scroll_offset + i == cursor_row:
                safe_addstr(
                    stdscr, row_y, 0, line.ljust(w - 1), curses.A_REVERSE | curses.A_BOLD
                )
            else:
                safe_addstr(stdscr, row_y, 0, line, curses.color_pair(BODY_TEXT))

        quote = quotes[self.cursor]
        safe_addstr(
            stdscr, preview_y, 1, "─" * (w - 2),
            curses.color_pair(SHELF_FRAME) | curses.A_DIM,
        )
        lines = wrap_text(f'"{quote["text"]}"', min(w - 4, 76))[:5]
        for i, line in enumerate(lines, 1):
            safe_addstr(stdscr, preview_y + i, 2, line, curses.color_pair(QUOTE_TEXT))
        safe_addstr(
            stdscr, preview_y + len(lines) + 1, 4,
            f"— {quote['author']}, {quote['title']}", curses.A_DIM,
        )

    def _render_book_list(self, stdscr) -> None:
        h, w = stdscr.getmaxyx()
        books = self._current_list()

        list_start = 5
        visible_rows = h - list_start - 2

        if not books:
            empty_msg = "No books here yet. Browse the shelf and add some!"
            draw_centered(stdscr, list_start + 2, empty_msg, curses.A_DIM)
            return

        if visible_rows <= 0:
            return

        # The list shrinks when a book opened from here is unmarked
        self.cursor = min(self.cursor, len(books) - 1)

        # Adjust scroll
        if self.cursor < self.scroll_offset:
            self.scroll_offset = self.cursor
        elif self.cursor >= self.scroll_offset + visible_rows:
            self.scroll_offset = self.cursor - visible_rows + 1

        for i in range(visible_rows):
            book_idx = self.scroll_offset + i
            if book_idx >= len(books):
                break

            book = books[book_idx]
            row_y = list_start + i
            is_selected = book_idx == self.cursor

            genre_icon = GENRE_ICONS.get(book.genre, "●")
            title_part = truncate(book.title, 35)
            author_part = truncate(book.author, 25)

            fav = "♥" if book.title in self.state["favorites"] else " "
            line = f"  {fav} {genre_icon} {title_part:<36} {author_part}"

            if is_selected:
                safe_addstr(
                    stdscr, row_y, 0, line.ljust(w - 1),
                    curses.A_REVERSE | curses.A_BOLD,
                )
            else:
                safe_addstr(
                    stdscr, row_y, 2, fav,
                    curses.color_pair(FAVORITE_HEART) | curses.A_BOLD,
                )
                safe_addstr(
                    stdscr, row_y, 4, f" {genre_icon} ",
                    curses.color_pair(GENRE_COLORS.get(book.genre, BODY_TEXT)),
                )
                safe_addstr(
                    stdscr, row_y, 8, f"{title_part:<36} {author_part}",
                    curses.color_pair(BODY_TEXT),
                )
