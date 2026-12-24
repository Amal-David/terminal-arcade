"""Dataclasses for language pairs and phrase entries."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from importlib import import_module


# Categories used across all language pair modules. The TUI and tests rely on
# these exact strings.
CATEGORIES = ("script", "vocab", "phrase", "sentence")

SUBCATEGORIES = (
    # script
    "alphabet",
    "syllabary",
    "tones",
    # numbers + time
    "numbers",
    "days",
    "months",
    "time",
    # vocab buckets
    "colors",
    "family",
    "food",
    "drink",
    "body",
    "weather",
    "animals",
    "house",
    "work",
    "verbs",
    "adjectives",
    "directions",
    "money",
    # phrase buckets
    "greeting",
    "courtesy",
    "introduction",
    "shopping",
    "restaurant",
    "transit",
    "emergency",
    # sentence buckets
    "question",
    "need",
    "opinion",
    "small_talk",
)


@dataclass(frozen=True)
class PhraseEntry:
    source: str
    target: str
    pronunciation: str = ""
    category: str = "vocab"
    subcategory: str = "verbs"
    note: str = ""


@dataclass(frozen=True)
class LanguagePair:
    id: str
    source_lang: str
    target_lang: str
    source_code: str
    target_code: str
    target_native: str
    script: str
    flag: str
    blurb: str
    phrases: tuple[PhraseEntry, ...] = field(default_factory=tuple)

    @property
    def label(self) -> str:
        return f"{self.source_lang} → {self.target_lang}"

    @property
    def display_native(self) -> str:
        return self.target_native or self.target_lang


_PAIR_ID_PATTERN = re.compile(r"[a-z]{2,3}-[a-z]{2,3}")


def load_pair(pair_id: str) -> LanguagePair | None:
    """Import a single pair module by id without loading the full registry.

    The ambient hook runs on every tool call; importing all 70 pair modules
    via content_loader costs ~120ms per invocation, so the hook path loads
    only the active pair's module.
    """
    if not pair_id or not _PAIR_ID_PATTERN.fullmatch(pair_id):
        return None
    try:
        module = import_module(f"polyglot.data.pair_{pair_id.replace('-', '_')}")
    except ImportError:
        return None
    pair = getattr(module, "PAIR", None)
    return pair if isinstance(pair, LanguagePair) else None
