"""Unified book catalog — imports from genre-specific modules."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace
from functools import cached_property

_ACCENTS = re.compile("[\u0300-\u036f]+")
_UNDECOMPOSED = str.maketrans({"ł": "l", "ø": "o"})


def fold(text: str) -> str:
    """Lowercase, strip accents and reduce *text* to words separated by one space."""
    text = text.casefold()
    if not text.isascii():
        text = _ACCENTS.sub("", unicodedata.normalize("NFKD", text)).translate(_UNDECOMPOSED)
    # Apostrophes and dots join: "don't" is "dont" and "J.R.R." is "jrr".
    return " ".join(re.sub(r"[^\w\s]|_", " ", re.sub(r"['’.]", "", text)).split())


@dataclass(frozen=True)
class Book:
    title: str
    author: str
    year: int
    genre: str
    mood: list[str]
    summary: str
    ol_key: str = ""
    genres: tuple[str, ...] = ()  # every genre that lists the book; `genre` is the first

    @cached_property
    def search_fields(self) -> tuple[str, str, str, str]:
        """Folded title, author, details and summary; a space precedes every word."""
        details = " ".join([*self.genres, *self.mood, str(self.year)])
        return tuple(
            " " + fold(text) for text in (self.title, self.author, details, self.summary)
        )

    @property
    def spine_label(self) -> str:
        """Short label for shelf spine display."""
        max_title = 20
        t = self.title if len(self.title) <= max_title else self.title[: max_title - 1] + "…"
        return t


def _dicts_to_books(dicts: list[dict]) -> list[Book]:
    """Convert raw dicts from genre modules into Book objects."""
    books = []
    for d in dicts:
        books.append(
            Book(
                title=d["title"],
                author=d["author"],
                year=d["year"],
                genre=d["genre"],
                mood=d.get("mood", []),
                summary=d.get("summary", ""),
                ol_key=d.get("ol_key", ""),
                genres=(d["genre"],),
            )
        )
    return books


def load_all_books() -> list[Book]:
    """Load and merge all books from genre catalogs."""
    from bookshelf.data.books_motivation import MOTIVATION_BOOKS
    from bookshelf.data.books_startup import STARTUP_BOOKS
    from bookshelf.data.books_romance import ROMANCE_BOOKS
    from bookshelf.data.books_fiction import FICTION_BOOKS
    from bookshelf.data.books_science import SCIENCE_BOOKS
    from bookshelf.data.books_philosophy import PHILOSOPHY_BOOKS
    from bookshelf.data.books_psychology import PSYCHOLOGY_BOOKS
    from bookshelf.data.books_history import HISTORY_BOOKS

    by_title: dict[str, Book] = {}

    for dicts in (
        MOTIVATION_BOOKS,
        STARTUP_BOOKS,
        ROMANCE_BOOKS,
        FICTION_BOOKS,
        SCIENCE_BOOKS,
        PHILOSOPHY_BOOKS,
        PSYCHOLOGY_BOOKS,
        HISTORY_BOOKS,
    ):
        for book in _dicts_to_books(dicts):
            first = by_title.setdefault(book.title, book)
            if book.genre not in first.genres:
                by_title[book.title] = replace(first, genres=(*first.genres, book.genre))

    return sorted(by_title.values(), key=lambda b: (b.genre, b.title.lower()))


def _word_rank(book: Book, word: str) -> int | None:
    """Rank where *word* matches best in *book*, 0 first; None when it does not."""
    title, author, details, summary = book.search_fields
    start = " " + word
    if title.startswith(start):
        return 0
    if start in title or start in author:
        return 1
    if word in title or word in author:
        return 2
    if start in details:
        return 3
    if start in summary:
        return 4
    return None


def search_books(books: list[Book], query: str) -> list[Book]:
    """Return the books that match every word of *query*, best match first."""
    folded = fold(query)
    words = folded.split()
    if not words:
        return list(books)
    phrase = " " + folded
    ranked = []
    for book in books:
        ranks = [_word_rank(book, word) for word in words]
        if None in ranks:
            continue
        title, _, _, summary = book.search_fields
        key = (
            title != phrase,
            not title.startswith(phrase + " "),
            not title.startswith(phrase),
            sum(ranks),
            -sum(summary.count(" " + word) for word, rank in zip(words, ranks) if rank == 4),
            len(title),
        )
        ranked.append((key, book))
    ranked.sort(key=lambda item: item[0])
    return [book for _, book in ranked]


def filter_books(
    books: list[Book], genre: str | None = None, query: str | None = None
) -> list[Book]:
    """Filter books by genre and/or search query."""
    result = books
    if genre and genre != "all":
        result = sorted(
            (b for b in result if genre in b.genres), key=lambda b: b.title.lower()
        )
    if query:
        result = search_books(result, query)
    return result
