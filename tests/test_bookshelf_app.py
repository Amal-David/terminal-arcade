"""Bookshelf behaviour, driven through the real app loop on a recorded screen."""

import curses
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bookshelf import app
from bookshelf.data.books import load_all_books
from bookshelf.data.categories import GENRE_ORDER
from bookshelf.data.quotes import QUOTES
from bookshelf.screens.book_detail import BookDetailScreen
from bookshelf.ui import colors

ESC = 27
STATUS_ROW = 23


class ScriptedScreen:
    """An 80x24 terminal that types *keys* and keeps the frame shown before each one.

    A callable in *keys* runs between two key presses, as another window would.
    """

    def __init__(self, keys=()):
        self.keys = list(keys)
        self.frames = []
        self.erase()

    def getmaxyx(self):
        return 24, 80

    def erase(self):
        self.rows = [[" "] * 80 for _ in range(24)]

    def addstr(self, y, x, text, attr=0):
        self.rows[y][x : x + len(text)] = text

    def getch(self):
        while callable(self.keys[0]):
            self.keys.pop(0)()
        self.frames.append(self.text())
        return self.keys.pop(0)

    def text(self):
        return ["".join(row) for row in self.rows]

    def nodelay(self, flag):
        pass

    timeout = nodelay

    def refresh(self):
        pass


class BookshelfAppTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data_dir = Path(tmp.name)
        for target in (
            patch("bookshelf.storage.data_dir", lambda base_dir=None: self.data_dir),
            patch("bookshelf.app.prepare_screen"),
            patch("bookshelf.app.init_colors"),
            patch("curses.color_pair", return_value=0),
        ):
            target.start()
            self.addCleanup(target.stop)

    def play(self, *keys) -> list:
        """Run the app on *keys*, then quit from the shelf; return every frame."""
        screen = ScriptedScreen([*keys, ord("q")])
        app.main(screen)
        self.assertEqual(screen.keys, [], "the app quit before the script ended")
        return screen.frames

    def saved(self) -> dict:
        return json.loads((self.data_dir / "state.json").read_text(encoding="utf-8"))

    def write_state(self, **state) -> None:
        (self.data_dir / "state.json").write_text(json.dumps(state), encoding="utf-8")

    def test_down_with_no_search_results_keeps_search_usable(self) -> None:
        frames = self.play(ord("/"), *map(ord, "zzz"), curses.KEY_DOWN, 127, 127, 127, ESC)
        self.assertIn("0 results", frames[5][3])
        self.assertIn(f"{len(load_all_books())} results", frames[-2][3])

    def test_a_new_query_selects_the_first_result(self) -> None:
        opened = self.play(ord("/"), *[curses.KEY_DOWN] * 5, ord("a"), 10, ESC, ESC)[-3]
        first = next(b for b in load_all_books() if "a" in (b.title + b.author).lower())
        self.assertIn(first.title, opened[1])

    def test_left_and_right_browse_quotes_and_esc_leaves(self) -> None:
        books = load_all_books()
        titles = [q.book_title for q in QUOTES]
        steps = next(i for i, b in enumerate(books) if titles.count(b.title) >= 3)
        with patch("random.randint", return_value=1):
            frames = self.play(
                *[curses.KEY_DOWN] * steps, 10, curses.KEY_LEFT, curses.KEY_RIGHT, ESC
            )
        header = [next(r for r in f if "QUOTES" in r) for f in frames[-4:-1]]
        for row, number in zip(header, (2, 1, 2)):
            self.assertIn(f"[{number}/", row)

    def test_paging_stops_at_the_end_of_the_book(self) -> None:
        frames = self.play(10, *[curses.KEY_NPAGE] * 9, curses.KEY_PPAGE, ESC)
        ending = load_all_books()[0].summary.split()[-1]
        bottom, paged_up = frames[-3], frames[-2]
        self.assertIn(ending, bottom[STATUS_ROW - 1])
        self.assertNotEqual(paged_up[1:STATUS_ROW], bottom[1:STATUS_ROW])

    def test_every_quote_is_fully_visible_when_its_book_opens(self) -> None:
        by_title: dict = {}
        for quote in QUOTES:
            by_title.setdefault(quote.book_title, []).append(quote)
        marks = {"favorites": [], "read": [], "want_to_read": []}
        for book in load_all_books():
            quotes = by_title.get(book.title, [])
            for index, quote in enumerate(quotes):
                screen = ScriptedScreen()
                detail = BookDetailScreen(book, quotes, marks)
                detail.quote_idx = index
                detail.render(screen)
                shown = " ".join(" ".join(screen.text()[:STATUS_ROW]).split())
                self.assertIn(" ".join(quote.text.split()), shown, book.title)

    def test_read_and_want_toggle_and_exclude_each_other(self) -> None:
        title = load_all_books()[0].title
        frames = self.play(10, ord("m"), ord("w"), ESC, 10, ord("w"), ESC)
        _, plain, read, want, shelf, _, cleared, _ = frames
        self.assertNotIn("✓ Read", plain[3])
        self.assertIn("✓ Read", read[3])
        self.assertIn("+ Want to read", want[3])
        self.assertNotIn("✓ Read", want[3])
        self.assertIn("Want", next(r for r in shelf if title in r))
        self.assertNotIn("Want", cleared[3])
        self.assertEqual((self.saved()["read"], self.saved()["want_to_read"]), ([], []))

    def test_read_tab_shows_a_heart_only_on_favorites(self) -> None:
        plain, loved = (b.title for b in load_all_books()[:2])
        self.write_state(favorites=[loved], read=[plain, loved])
        read_tab = self.play(ord("c"), 9, ESC)[2]
        self.assertNotIn("♥", next(r for r in read_tab if plain in r))
        self.assertIn("♥", next(r for r in read_tab if loved in r))

    def test_unmarking_the_last_listed_book_moves_the_selection_up(self) -> None:
        first, last = (b.title for b in load_all_books()[:2])
        self.write_state(read=[first, last])
        frames = self.play(ord("c"), 9, curses.KEY_DOWN, 10, ord("m"), ESC, 10, ESC, ESC)
        self.assertIn(first, frames[-3][1])

    def test_active_genre_and_count_are_visible_for_every_genre(self) -> None:
        books = load_all_books()
        frames = self.play(*[9] * (len(GENRE_ORDER) - 1))
        for genre, frame in zip(GENRE_ORDER, frames):
            count = sum(genre in ("all", b.genre) for b in books)
            self.assertIn(f" {genre.title()} ", frame[5])
            self.assertIn(f"({count} books)", frame[5])

    def test_changes_from_another_window_survive(self) -> None:
        mine = load_all_books()[0].title

        def other_window() -> None:
            self.write_state(favorites=["Theirs"], read=["Theirs"])

        self.play(other_window)
        self.assertEqual(self.saved()["favorites"], ["Theirs"], "lost on exit")
        self.write_state()
        self.play(other_window, ord("f"))
        self.assertEqual(self.saved()["favorites"], ["Theirs", mine])
        self.assertEqual(self.saved()["read"], ["Theirs"])


class BookshelfColorTests(unittest.TestCase):
    def test_reading_text_uses_the_terminal_foreground(self) -> None:
        with (
            patch("curses.start_color"),
            patch("curses.use_default_colors"),
            patch("curses.init_pair") as init_pair,
            patch("curses.COLORS", 256, create=True),
        ):
            colors.init_colors()
        for pair in (colors.BODY_TEXT, colors.QUOTE_TEXT):
            init_pair.assert_any_call(pair, -1, -1)


if __name__ == "__main__":
    unittest.main()
