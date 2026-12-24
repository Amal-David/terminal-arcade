"""Bookshelf browse screen — the main view."""

from __future__ import annotations

import curses
import random

from bookshelf.data.books import Book, filter_books
from bookshelf.data.categories import GENRE_ORDER
from bookshelf.screens.book_detail import book_heading, quote_rows
from bookshelf.ui.ascii_art import GENRE_ICONS, TITLE_ART, truncate, wrap_text
from bookshelf.ui.colors import (
    BODY_TEXT,
    FAVORITE_HEART,
    GENRE_COLORS,
    SHELF_FRAME,
    TITLE_HIGHLIGHT,
)
from bookshelf.ui.widgets import (
    draw_centered,
    draw_status_bar,
    safe_addstr,
)


WIDE_WIDTH = 120
PREVIEW_MAX_WIDTH = 76


class ShelfScreen:
    """Main bookshelf browsing screen."""

    def __init__(self, books: list[Book], state: dict, quotes: dict[str, list]):
        self.all_books = books
        self.state = state
        self.quotes = quotes
        self.genre_idx = 0  # index into GENRE_ORDER
        self.cursor = 0
        self.scroll_offset = 0
        self.filtered: list[Book] = []
        self._apply_filter()

    @property
    def current_genre(self) -> str:
        return GENRE_ORDER[self.genre_idx]

    def _apply_filter(self) -> None:
        genre = self.current_genre
        self.filtered = filter_books(self.all_books, genre=genre)
        self.cursor = min(self.cursor, max(0, len(self.filtered) - 1))
        self.scroll_offset = 0

    def selected_book(self) -> Book | None:
        if 0 <= self.cursor < len(self.filtered):
            return self.filtered[self.cursor]
        return None

    def random_book(self) -> Book | None:
        if self.filtered:
            idx = random.randint(0, len(self.filtered) - 1)
            self.cursor = idx
            return self.filtered[idx]
        return None

    def handle_input(self, key: int) -> str | None:
        """Handle input. Returns action string or None.

        Actions: 'open', 'search', 'collection', 'random', 'toggle_fav', 'help', 'quit'
        """
        if key in (ord("q"), ord("Q"), 27):
            return "quit"
        elif key in (curses.KEY_UP, ord("k"), ord("K")):
            self.cursor = max(0, self.cursor - 1)
        elif key in (curses.KEY_DOWN, ord("j"), ord("J")):
            self.cursor = min(len(self.filtered) - 1, self.cursor + 1)
        elif key in (curses.KEY_PPAGE,):
            self.cursor = max(0, self.cursor - 10)
        elif key in (curses.KEY_NPAGE,):
            self.cursor = min(len(self.filtered) - 1, self.cursor + 10)
        elif key in (curses.KEY_HOME,):
            self.cursor = 0
        elif key in (curses.KEY_END,):
            self.cursor = max(0, len(self.filtered) - 1)
        elif key == 9:  # Tab
            self.genre_idx = (self.genre_idx + 1) % len(GENRE_ORDER)
            self._apply_filter()
        elif key in (curses.KEY_BTAB,):  # Shift+Tab
            self.genre_idx = (self.genre_idx - 1) % len(GENRE_ORDER)
            self._apply_filter()
        elif key in (10, 13, curses.KEY_ENTER, curses.KEY_RIGHT):
            if self.filtered:
                return "open"
        elif key == ord("/"):
            return "search"
        elif key in (ord("c"), ord("C")):
            return "collection"
        elif key in (ord("r"), ord("R")):
            return "random"
        elif key in (ord("f"), ord("F")):
            if self.filtered:
                return "toggle_fav"
        elif key == ord("?"):
            return "help"

        return None

    def render(self, stdscr) -> None:
        h, w = stdscr.getmaxyx()
        stdscr.erase()
        if w >= WIDE_WIDTH:
            self._render_wide(stdscr, h, w)
            return

        # Title art
        start_y = 0
        for i, line in enumerate(TITLE_ART):
            if i >= h - 3:
                break
            draw_centered(
                stdscr, start_y + i, line,
                curses.color_pair(TITLE_HIGHLIGHT) | curses.A_BOLD,
            )

        # Genre tabs
        tab_y = start_y + len(TITLE_ART) + 1
        if tab_y < h - 2:
            count_text = f"({len(self.filtered)} books)"
            count_x = w - len(count_text) - 2
            safe_addstr(stdscr, tab_y, count_x, count_text, curses.A_DIM)

            # Drop leading tabs until the active one fits left of the count
            labels = [f" {GENRE_ICONS.get(g, '●')} {g.title()} " for g in GENRE_ORDER]
            tab_end = count_x - 2
            first = 0
            while 2 + sum(len(s) + 1 for s in labels[first:self.genre_idx + 1]) > tab_end:
                first += 1
            if first:
                safe_addstr(stdscr, tab_y, 0, "‹", curses.A_DIM)

            tab_x = 2
            for i, genre in enumerate(GENRE_ORDER[first:], first):
                label = labels[i]
                if tab_x + len(label) > tab_end:
                    safe_addstr(stdscr, tab_y, tab_end, "›", curses.A_DIM)
                    break
                if i == self.genre_idx:
                    attr = curses.A_REVERSE | curses.A_BOLD
                    if genre in GENRE_COLORS:
                        attr |= curses.color_pair(GENRE_COLORS[genre])
                    else:
                        attr |= curses.color_pair(TITLE_HIGHLIGHT)
                else:
                    attr = curses.A_DIM
                    if genre in GENRE_COLORS:
                        attr |= curses.color_pair(GENRE_COLORS[genre])
                safe_addstr(stdscr, tab_y, tab_x, label, attr)
                tab_x += len(label) + 1

        # Separator
        sep_y = tab_y + 1
        if sep_y < h - 2:
            safe_addstr(
                stdscr, sep_y, 1, "─" * (w - 2),
                curses.color_pair(SHELF_FRAME) | curses.A_DIM,
            )

        # Book list
        list_start = sep_y + 1
        visible_rows = h - list_start - 2  # leave room for status bar

        if visible_rows <= 0:
            draw_status_bar(stdscr, "Terminal too small")
            return

        self._keep_cursor_visible(visible_rows)
        for i in range(visible_rows):
            book_idx = self.scroll_offset + i
            if book_idx >= len(self.filtered):
                break

            book = self.filtered[book_idx]
            row_y = list_start + i
            is_selected = book_idx == self.cursor

            # Build the line
            genre = book.genre if self.current_genre == "all" else self.current_genre
            genre_icon = GENRE_ICONS.get(genre, "●")
            fav = "♥" if book.title in self.state["favorites"] else " "
            title_part = truncate(book.title, 35)
            author_part = truncate(book.author, 25)
            year_part = str(book.year)
            if book.title in self.state["read"]:
                year_part = f"{year_part:<5}Read"
            elif book.title in self.state["want_to_read"]:
                year_part = f"{year_part:<5}Want"

            # Compose line parts
            prefix = f"  {fav} {genre_icon} "
            line = f"{title_part:<36} {author_part:<26} {year_part}"

            if is_selected:
                # Highlight entire row
                full_line = (prefix + line).ljust(w - 1)
                safe_addstr(
                    stdscr, row_y, 0, full_line,
                    curses.A_REVERSE | curses.A_BOLD,
                )
            else:
                # Fav heart
                if fav == "♥":
                    safe_addstr(
                        stdscr, row_y, 2, "♥",
                        curses.color_pair(FAVORITE_HEART) | curses.A_BOLD,
                    )
                    safe_addstr(stdscr, row_y, 4, f"{genre_icon} ", curses.color_pair(
                        GENRE_COLORS.get(genre, BODY_TEXT)
                    ))
                else:
                    safe_addstr(stdscr, row_y, 2, f"  {genre_icon} ", curses.color_pair(
                        GENRE_COLORS.get(genre, BODY_TEXT)
                    ))

                safe_addstr(stdscr, row_y, 6, f"{title_part:<36}", curses.color_pair(BODY_TEXT))
                safe_addstr(
                    stdscr, row_y, 43, f"{author_part:<26}",
                    curses.color_pair(BODY_TEXT) | curses.A_DIM,
                )
                safe_addstr(stdscr, row_y, 70, year_part, curses.A_DIM)

        # Scroll indicator
        if len(self.filtered) > visible_rows:
            pos = f"[{self.cursor + 1}/{len(self.filtered)}]"
            safe_addstr(stdscr, list_start - 1, w - len(pos) - 2, pos, curses.A_DIM)

        self._draw_status(stdscr)

    def _keep_cursor_visible(self, visible_rows: int) -> None:
        if self.cursor < self.scroll_offset:
            self.scroll_offset = self.cursor
        elif self.cursor >= self.scroll_offset + visible_rows:
            self.scroll_offset = self.cursor - visible_rows + 1

    def _draw_status(self, stdscr) -> None:
        genre_name = self.current_genre.title()
        status = f" ↑↓ Navigate  Enter: Open  Tab: Genre ({genre_name})  /: Search  f: Fav  c: Collection  r: Random  ?: Help  q: Quit"
        draw_status_bar(stdscr, status)

    def _render_wide(self, stdscr, h: int, w: int) -> None:
        """Draw the list on the left and the selected book on the right."""
        top = 3
        visible_rows = h - top - 1
        split = w * 45 // 100
        frame = curses.color_pair(SHELF_FRAME) | curses.A_DIM

        safe_addstr(
            stdscr, 0, 2, "The Bookshelf",
            curses.color_pair(TITLE_HIGHLIGHT) | curses.A_BOLD,
        )
        genre = self.current_genre
        safe_addstr(
            stdscr, 1, 2, f"{GENRE_ICONS[genre]} {genre.title()}",
            curses.color_pair(GENRE_COLORS.get(genre, BODY_TEXT)) | curses.A_BOLD,
        )
        position = f"{self.cursor + 1} of {len(self.filtered)}"
        safe_addstr(stdscr, 1, split - len(position) - 2, position, curses.A_DIM)
        safe_addstr(stdscr, 2, 0, "─" * split + "┬" + "─" * (w - split - 2), frame)

        self._keep_cursor_visible(visible_rows)
        author_w = 18 if split < 70 else 28
        title_w = split - author_w - 14
        shown = self.filtered[self.scroll_offset:self.scroll_offset + visible_rows]
        for y, book in enumerate(shown, top):
            selected = y - top + self.scroll_offset == self.cursor
            fav = "♥" if book.title in self.state["favorites"] else " "
            mark = " "
            if book.title in self.state["read"]:
                mark = "✓"
            elif book.title in self.state["want_to_read"]:
                mark = "+"
            line = (
                f"{'▸' if selected else ' '}{fav}{mark} "
                f"{truncate(book.title, title_w):<{title_w}}  "
                f"{truncate(book.author, author_w):<{author_w}}  {book.year:>5}"
            )
            safe_addstr(
                stdscr, y, 0, line.ljust(split - 1),
                curses.A_REVERSE | curses.A_BOLD if selected else curses.color_pair(BODY_TEXT),
            )
            if fav == "♥" and not selected:
                safe_addstr(
                    stdscr, y, 1, fav, curses.color_pair(FAVORITE_HEART) | curses.A_BOLD
                )
        for y in range(top, h - 1):
            safe_addstr(stdscr, y, split, "│", frame)

        book = self.selected_book()
        if book:
            pane_x = split + 3
            rows = self._preview(book, min(PREVIEW_MAX_WIDTH, w - pane_x - 2))
            if len(rows) > visible_rows:
                more = [(0, "… Enter opens the full page", curses.A_DIM)]
                rows = [*rows[:visible_rows - 1], more]
            for y, row in enumerate(rows, top):
                for col, text, attr in row:
                    safe_addstr(stdscr, y, pane_x + col, text, attr)
        self._draw_status(stdscr)

    def _preview(self, book: Book, width: int) -> list[list[tuple[int, str, int]]]:
        """Lay out *book* as rows of (column, text, attribute) parts."""
        rows = [*book_heading(book, self.state, width), []]
        quotes = self.quotes.get(book.title)
        if quotes:
            rows += quote_rows(quotes[0].text, width)
            rows.append([(2, f"Quote 1 of {len(quotes)}", curses.A_DIM)])
        else:
            rows.append([(2, "No quotes for this book.", curses.A_DIM)])
        rows += [[], [(0, "─" * width, curses.color_pair(SHELF_FRAME) | curses.A_DIM)], []]
        rows += [
            [(0, line, curses.color_pair(BODY_TEXT))] for line in wrap_text(book.summary, width)
        ]
        return rows
