"""Bookshelf catalog integrity — sizes, genres, and dedup visibility."""

from __future__ import annotations

import unittest

from bookshelf.data.books import filter_books, load_all_books, search_books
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

    def test_a_book_authored_in_two_genres_is_listed_in_both(self) -> None:
        books = load_all_books()
        for genre in ("romance", "fiction"):
            titles = [b.title for b in filter_books(books, genre=genre)]
            self.assertEqual(titles.count("Jane Eyre"), 1)
            self.assertEqual(titles, sorted(titles, key=str.lower))


class BookSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.books = load_all_books()

    def search(self, query: str) -> list:
        return search_books(self.books, query)

    def test_first_result_is_the_book_the_query_names(self) -> None:
        for query, title in (
            ("orwell 1984", "1984"),
            ("dune herbert", "Dune"),
            ("range", "Range"),
            ("flow", "Flow: The Psychology of Optimal Experience"),
            ("godel", "Gödel, Escher, Bach"),
            ("mans search meaning", "Man's Search for Meaning"),
            ("1949", "1984"),
        ):
            self.assertEqual(self.search(query)[0].title, title, query)

    def test_accents_are_optional_in_the_query(self) -> None:
        plain = self.search("marquez")
        self.assertEqual({b.author for b in plain[:2]}, {"Gabriel García Márquez"})
        self.assertEqual(plain, self.search("MÁRQUEZ"))

    def test_mood_and_summary_words_find_books(self) -> None:
        self.assertIn("rainy afternoon", self.search("rainy")[0].mood)
        self.assertIn("philosophy", self.search("stoicism")[0].genres)

    def test_every_word_must_match(self) -> None:
        self.assertEqual(self.search("orwell zzz"), [])


if __name__ == "__main__":
    unittest.main()
