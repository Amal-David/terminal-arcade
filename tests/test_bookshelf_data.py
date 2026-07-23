"""Bookshelf catalog integrity — sizes, genres, and dedup visibility."""

from __future__ import annotations

import unittest

from bookshelf.data.books import load_all_books
from bookshelf.data.categories import GENRES
from bookshelf.ui.colors import GENRE_COLORS
from terminal_arcade.catalog import BOOK_COUNT


class BookCatalogIntegrity(unittest.TestCase):
    def test_catalog_matches_advertised_count(self) -> None:
        self.assertEqual(len(load_all_books()), BOOK_COUNT)

    def test_every_genre_is_registered_and_colored(self) -> None:
        genres_in_catalog = {b.genre for b in load_all_books()}
        self.assertEqual(genres_in_catalog, set(GENRES))
        self.assertEqual(set(GENRE_COLORS), set(GENRES))

    def test_title_dedup_does_not_grow_silently(self) -> None:
        """load_all_books drops repeated titles (first genre wins).

        The dropped set is currently 124 authored entries across 115 titles.
        If this number changes, a catalog edit added or resolved a collision —
        review it deliberately instead of letting entries vanish unnoticed.
        """
        from bookshelf.data.books_fiction import FICTION_BOOKS
        from bookshelf.data.books_history import HISTORY_BOOKS
        from bookshelf.data.books_motivation import MOTIVATION_BOOKS
        from bookshelf.data.books_philosophy import PHILOSOPHY_BOOKS
        from bookshelf.data.books_psychology import PSYCHOLOGY_BOOKS
        from bookshelf.data.books_romance import ROMANCE_BOOKS
        from bookshelf.data.books_science import SCIENCE_BOOKS
        from bookshelf.data.books_startup import STARTUP_BOOKS

        raw = (
            MOTIVATION_BOOKS
            + STARTUP_BOOKS
            + ROMANCE_BOOKS
            + FICTION_BOOKS
            + SCIENCE_BOOKS
            + PHILOSOPHY_BOOKS
            + PSYCHOLOGY_BOOKS
            + HISTORY_BOOKS
        )
        dropped = len(raw) - len(load_all_books())
        self.assertEqual(dropped, 124, f"title-collision drop count changed: {dropped}")


if __name__ == "__main__":
    unittest.main()
