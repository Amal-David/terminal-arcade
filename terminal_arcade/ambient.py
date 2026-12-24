"""Shared entry point for the ambient hooks in Claude Code and Codex."""

from __future__ import annotations

import json
import sys
from typing import Callable


def count_event(state: dict, host: str) -> int:
    """Advance and return the host's own event counter."""
    counter = "codex_turn_count" if host == "codex" else "call_count"
    state[counter] = state.get(counter, 0) + 1
    return state[counter]


def run_hook(message_for: Callable[[str, dict], "str | None"]) -> None:
    """Print one hook result for `message_for(host, payload)`.

    Always returns normally with only JSON on stdout: both hosts pass stderr to
    the model when a hook exits 2, and Codex starts another turn with it.
    """
    try:
        # Entries written before the host argument existed are Claude's.
        host = "codex" if sys.argv[1:] == ["--host", "codex"] else "claude"
        try:
            payload = json.load(sys.stdin)
        except ValueError:
            payload = {}
        message = message_for(host, payload if isinstance(payload, dict) else {})
    except Exception:
        message = None
    print(json.dumps({"systemMessage": message} if message else {}))
