#!/usr/bin/env python3
"""Ambient hook — shows a language phrase every Nth Claude tool call or Codex turn.

Runs as a PostToolUse hook in Claude Code and a Stop hook in Codex. Reads the
active language pair from polyglot's config and picks a phrase from that pair's
content (alphabet, vocab, sentences). When the active pair changes, the picker
history resets so variety starts fresh for the new language.

Install via polyglot's TUI, or with:

    python3 -m polyglot.skill.installer install --pair en-es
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


def phrase_message(host: str, payload: dict) -> str | None:
    from polyglot.skill.config import (
        get_active_pair_id,
        get_cadence,
        get_codex_cadence,
        update_hook_state,
    )
    from polyglot.skill.phrase_picker import (
        format_phrase_message,
        pick_phrase,
        total_phrase_count,
    )

    # Opt-in deterministic picks for scripted demo recordings.
    seed = os.environ.get("POLYGLOT_HOOK_SEED")
    if seed:
        random.seed(seed)

    codex = host == "codex"
    count = update_hook_state(lambda state: count_event(state, host))

    pair_id = get_active_pair_id()
    if not pair_id:
        return None

    cadence = get_codex_cadence() if codex else get_cadence()
    if cadence <= 0 or count % cadence != 0:
        return None

    phrase = pick_phrase(pair_id)
    if not phrase:
        return None
    return format_phrase_message(phrase, total_phrase_count(pair_id), phrase["pair_label"])


def main() -> None:
    run_hook(phrase_message)


if __name__ == "__main__":
    main()
