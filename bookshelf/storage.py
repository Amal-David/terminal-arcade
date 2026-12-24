"""Local persistence for bookshelf state and config."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Callable

from terminal_arcade.platform import app_data_dir, atomic_write_json, locked_json_update

APP_DIR_NAME = "bookshelf"
STATE_FILE = "state.json"
CONFIG_FILE = "config.json"

DEFAULT_CONFIG = {
    "quote_cadence": 5,
    "context_matching": True,
}

DEFAULT_STATE = {
    "favorites": [],
    "read": [],
    "want_to_read": [],
    "last_viewed_book": None,
    "quotes_seen": 0,
    "books_explored": 0,
    "saved_quotes": [],
}

QUOTE_FIELDS = ("text", "title", "author")


def data_dir(base_dir: Path | None = None) -> Path:
    return app_data_dir(APP_DIR_NAME, base_dir)


def _load_json(filename: str, defaults: dict, base_dir: Path | None = None) -> dict:
    path = data_dir(base_dir) / filename
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return copy.deepcopy(defaults)
        merged = copy.deepcopy(defaults)
        merged.update(payload)
        return merged
    except (FileNotFoundError, OSError, json.JSONDecodeError, TypeError, ValueError):
        return copy.deepcopy(defaults)


def _save_json(filename: str, payload: dict, base_dir: Path | None = None) -> None:
    path = data_dir(base_dir) / filename
    atomic_write_json(path, payload)


def valid_quotes(value) -> list[dict]:
    """Return the usable quotes in a stored list, dropping anything malformed."""
    if not isinstance(value, list):
        return []
    return [
        {field: quote[field] for field in QUOTE_FIELDS}
        for quote in value
        if isinstance(quote, dict)
        and all(isinstance(quote.get(field), str) for field in QUOTE_FIELDS)
    ]


def format_quote(text: str, title: str, author: str) -> str:
    """Format a quote as plain text for the clipboard and the command line."""
    return f'"{text}"\n— {author}, {title}'


def load_state(base_dir: Path | None = None) -> dict:
    state = _load_json(STATE_FILE, DEFAULT_STATE, base_dir)
    state["saved_quotes"] = valid_quotes(state["saved_quotes"])
    return state


def load_config(base_dir: Path | None = None) -> dict:
    return _load_json(CONFIG_FILE, DEFAULT_CONFIG, base_dir)


def save_config(config: dict, base_dir: Path | None = None) -> None:
    _save_json(CONFIG_FILE, config, base_dir)


def _update_state(update: Callable[[dict], None], base_dir: Path | None = None) -> dict:
    """Apply one change to the saved state, keeping other windows' changes."""

    def apply(state: dict) -> dict:
        for key, value in copy.deepcopy(DEFAULT_STATE).items():
            state.setdefault(key, value)
        state["saved_quotes"] = valid_quotes(state["saved_quotes"])
        update(state)
        return state

    return locked_json_update(
        data_dir(base_dir) / STATE_FILE, DEFAULT_STATE, apply, indent=2
    )


def set_mark(mark: str, title: str, on: bool, base_dir: Path | None = None) -> dict:
    """Add or remove a title in "favorites", "read" or "want_to_read".

    Read and want-to-read exclude each other. Returns the saved state.
    """
    opposite = {"read": "want_to_read", "want_to_read": "read"}.get(mark)

    def update(state: dict) -> None:
        if not on:
            state[mark] = [t for t in state[mark] if t != title]
            return
        if title not in state[mark]:
            state[mark].append(title)
        if opposite:
            state[opposite] = [t for t in state[opposite] if t != title]

    return _update_state(update, base_dir)


def set_quote_saved(quote: dict, on: bool, base_dir: Path | None = None) -> dict:
    """Save or remove a {text, title, author} quote. Returns the saved state."""

    def update(state: dict) -> None:
        if not on:
            state["saved_quotes"] = [q for q in state["saved_quotes"] if q != quote]
        elif quote not in state["saved_quotes"]:
            state["saved_quotes"].append(quote)

    return _update_state(update, base_dir)


def increment_stats(
    books_explored: int = 0, quotes_seen: int = 0, base_dir: Path | None = None
) -> dict:
    """Add to the reading counters. Returns the saved state."""

    def update(state: dict) -> None:
        state["books_explored"] += books_explored
        state["quotes_seen"] += quotes_seen

    return _update_state(update, base_dir)
