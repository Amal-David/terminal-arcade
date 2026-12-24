"""Local persistence for polyglot config and the active language pair.

Ambient-hook progress state (shown counts, cadence counters) lives in
polyglot.skill.config's hook_state.json, not here.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from terminal_arcade.platform import app_data_dir, atomic_write_json

APP_DIR_NAME = "polyglot"
CONFIG_FILE = "config.json"

DEFAULT_CONFIG = {
    "active_pair_id": None,
    "phrase_cadence": 5,
    "codex_phrase_cadence": 5,
    "last_browsed_pair_id": None,
}


def data_dir(base_dir: Path | None = None) -> Path:
    return app_data_dir(APP_DIR_NAME, base_dir)


def _load_json(filename: str, defaults, base_dir: Path | None = None):
    path = data_dir(base_dir) / filename
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError, TypeError, ValueError):
        return copy.deepcopy(defaults)
    if isinstance(defaults, dict):
        if not isinstance(payload, dict):
            return copy.deepcopy(defaults)
        merged = copy.deepcopy(defaults)
        merged.update(payload)
        return merged
    return payload


def _save_json(filename: str, payload, base_dir: Path | None = None) -> None:
    path = data_dir(base_dir) / filename
    atomic_write_json(path, payload)


def load_config(base_dir: Path | None = None) -> dict:
    return _load_json(CONFIG_FILE, DEFAULT_CONFIG, base_dir)


def save_config(config: dict, base_dir: Path | None = None) -> None:
    _save_json(CONFIG_FILE, config, base_dir)


def get_active_pair_id(base_dir: Path | None = None) -> str | None:
    config = load_config(base_dir)
    pair_id = config.get("active_pair_id")
    return pair_id if pair_id else None


def set_active_pair_id(pair_id: str | None, base_dir: Path | None = None) -> None:
    config = load_config(base_dir)
    config["active_pair_id"] = pair_id
    if pair_id:
        history = list(config.get("pair_history", []) if isinstance(config.get("pair_history"), list) else [])
        if pair_id in history:
            history.remove(pair_id)
        history.append(pair_id)
        config["pair_history"] = history[-20:]
        config["last_browsed_pair_id"] = pair_id
    save_config(config, base_dir)
