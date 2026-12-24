#!/usr/bin/env python3
"""Ambient hook — shows a book quote every Nth Claude tool call or Codex turn.

Runs as a PostToolUse hook in Claude Code and a Stop hook in Codex. Tracks
which quotes have been shown and how many times, so you get variety across
your session. Quotes are deprioritized after being shown and only repeat once
the full pool is exhausted.

Install with:

    python3 -m bookshelf.skill.installer install
"""

from __future__ import annotations

import os
import random
import sys
from pathlib import Path

PROJECT_ROOT = str(Path(__file__).resolve().parents[2])
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from terminal_arcade.ambient import count_event, run_hook  # noqa: E402


def quote_message(host: str, payload: dict) -> str | None:
    from bookshelf.skill.config import (
        get_cadence,
        get_codex_cadence,
        is_context_matching_enabled,
        update_hook_state,
    )
    from bookshelf.skill.quote_picker import (
        format_quote_message,
        get_context_tags,
        pick_quote,
        total_quote_count,
    )

    # Opt-in deterministic picks for scripted demo recordings.
    seed = os.environ.get("BOOKSHELF_HOOK_SEED")
    if seed:
        random.seed(seed)

    codex = host == "codex"
    count = update_hook_state(lambda state: count_event(state, host))
    if count % (get_codex_cadence() if codex else get_cadence()) != 0:
        return None

    # A Codex turn carries only its closing prose, which matches unrelated keywords.
    context_tags = None
    if not codex and is_context_matching_enabled():
        context_tags = get_context_tags(payload)

    quote = pick_quote(context_tags)
    return format_quote_message(quote, total_quote_count()) if quote else None


def main() -> None:
    run_hook(quote_message)


if __name__ == "__main__":
    main()
