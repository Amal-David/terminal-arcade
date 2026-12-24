"""Book detail screen — shows summary, quotes, and metadata."""

from __future__ import annotations

import curses
import random
import time

from bookshelf.data.books import Book
from bookshelf.ui.ascii_art import GENRE_ICONS, truncate, wrap_text
from bookshelf.ui.colors import (
    BODY_TEXT,
    FAVORITE_HEART,
    GENRE_COLORS,
    MOOD_TAG,
    QUOTE_TEXT,
    SHELF_FRAME,
    TITLE_HIGHLIGHT,
)
from bookshelf.ui.widgets import draw_status_bar, safe_addstr


def book_heading(book: Book, state: dict, width: int) -> list[list[tuple[int, str, int]]]:
    """Return title, author, and genre and mark rows as (column, text, attribute) parts."""
    labels = [
        (f"{GENRE_ICONS.get(genre, '●')} {genre.title()}", GENRE_COLORS.get(genre, BODY_TEXT))
        for genre in book.genres
    ]
    labels += [
        (label, color)
        for mark, label, color in (
            ("favorites", "♥ Favorite", FAVORITE_HEART),
            ("read", "✓ Read", TITLE_HIGHLIGHT),
            ("want_to_read", "+ Want to read", TITLE_HIGHLIGHT),
        )
        if book.title in state[mark]
    ]
    marks: list[list[tuple[int, str, int]]] = [[]]
    col = 0
    for label, color in labels:
        if col and col + len(label) > width:
            marks.append([])
            col = 0
        marks[-1].append((col, label, curses.color_pair(color) | curses.A_BOLD))
        col += len(label) + 3
    return [
        [(0, truncate(book.title, width), curses.color_pair(TITLE_HIGHLIGHT) | curses.A_BOLD)],
        [(0, truncate(f"by {book.author} ({book.year})", width), curses.color_pair(BODY_TEXT))],
        *marks,
    ]


def quote_rows(text: str, width: int) -> list[list[tuple[int, str, int]]]:
    attr = curses.color_pair(QUOTE_TEXT) | getattr(curses, "A_ITALIC", 0)
    return [[(2, line, attr)] for line in wrap_text(f'"{text}"', width - 4)]


class BookDetailScreen:
    """Detailed view of a single book."""

    def __init__(self, book: Book, quotes: list, state: dict):
        self.book = book
        self.quotes = quotes
        self.state = state
        self.quote_idx = random.randint(0, max(0, len(quotes) - 1)) if quotes else 0
        self.scroll_offset = 0
        self.notice = ""
        self.notice_until = 0.0

    def selected_book(self) -> Book:
        return self.book

    def selected_quote(self):
        return self.quotes[self.quote_idx]

    def show_notice(self, text: str) -> None:
        """Show *text* in the status bar for two seconds."""
        self.notice = text
        self.notice_until = time.monotonic() + 2

    def _marked(self, mark: str) -> bool:
        return self.book.title in self.state[mark]

    def _browse_quotes(self, step: int) -> None:
        if self.quotes:
            self.quote_idx = (self.quote_idx + step) % len(self.quotes)
            self.scroll_offset = 0

    def handle_input(self, key: int) -> str | None:
        """Handle input. Returns action string or None.

        Actions: 'back', 'toggle_fav', 'toggle_read', 'toggle_want', 'copy'
        """
        if key in (27, ord("q"), ord("Q"), curses.KEY_BACKSPACE, 127):
            return "back"
        elif key in (ord("f"), ord("F")):
            return "toggle_fav"
        elif key in (curses.KEY_RIGHT, ord("n"), ord("N")):
            self._browse_quotes(1)
        elif key in (curses.KEY_LEFT, ord("p"), ord("P")):
            self._browse_quotes(-1)
        elif key in (curses.KEY_DOWN, ord("j")):
            self.scroll_offset += 1
        elif key in (curses.KEY_UP, ord("k")):
            self.scroll_offset = max(0, self.scroll_offset - 1)
        elif key in (curses.KEY_NPAGE,):
            self.scroll_offset += 10
        elif key in (curses.KEY_PPAGE,):
            self.scroll_offset = max(0, self.scroll_offset - 10)
        elif key in (ord("m"), ord("M")):
            return "toggle_read"
        elif key in (ord("w"), ord("W")):
            return "toggle_want"
        elif key in (ord("y"), ord("Y")) and self.quotes:
            return "copy"

        return None

    def _content(self, width: int) -> list[list[tuple[int, str, int]]]:
        """Lay out the page as rows of (column, text, attribute) parts."""
        book = self.book
        heading = curses.color_pair(SHELF_FRAME) | curses.A_BOLD
        body = curses.color_pair(BODY_TEXT)
        separator = [(0, "─" * width, curses.color_pair(SHELF_FRAME) | curses.A_DIM)]

        moods = []
        col = 0
        for mood in book.mood:
            tag = f" {mood} "
            if col + len(tag) + 1 > width:
                break
            moods.append((col, tag, curses.color_pair(MOOD_TAG) | curses.A_DIM))
            col += len(tag) + 1

        rows = [
            *book_heading(book, self.state, width),
            moods,
            [],
            separator,
        ]

        if self.quotes:
            quote = self.quotes[self.quote_idx]
            nav_hint = "← → browse  y copy"
            rows.append([
                (0, f"QUOTES  [{self.quote_idx + 1}/{len(self.quotes)}]", heading),
                (width - len(nav_hint), nav_hint, curses.A_DIM),
            ])
            rows.append([])
            rows += quote_rows(quote.text, width)
            if quote.chapter:
                rows.append([(4, f"— {quote.chapter}", curses.A_DIM)])
            if quote.tags:
                tags = "  ".join(f"#{t}" for t in quote.tags[:5])
                rows += [[], [(2, tags, curses.color_pair(MOOD_TAG) | curses.A_DIM)]]
        else:
            rows.append([(0, "No quotes available for this book.", curses.A_DIM)])

        rows += [[], separator, [(0, "SUMMARY", heading)]]
        rows += [[(0, line, body)] for line in wrap_text(book.summary, width)]
        return rows

    def render(self, stdscr) -> None:
        h, w = stdscr.getmaxyx()
        stdscr.erase()

        content_w = min(w - 4, 76)
        margin = max(1, (w - content_w) // 2)
        rows = self._content(content_w)
        visible_rows = h - 2  # blank top row and status bar

        self.scroll_offset = min(self.scroll_offset, max(0, len(rows) - visible_rows))
        visible = rows[self.scroll_offset:self.scroll_offset + visible_rows]
        for y, row in enumerate(visible, 1):
            for col, text, attr in row:
                safe_addstr(stdscr, y, margin + col, text, attr)

        # Status bar
        fav_hint = "f: Unfav" if self._marked("favorites") else "f: Fav"
        read_hint = "m: Unmark Read" if self._marked("read") else "m: Mark Read"
        want_hint = "w: Unmark Want" if self._marked("want_to_read") else "w: Want to Read"
        status = f" Esc: Back  ←→: Quotes  ↑↓: Scroll  {fav_hint}  {read_hint}  {want_hint}"
        if time.monotonic() < self.notice_until:
            status = f" {self.notice}"
        draw_status_bar(stdscr, status)
