#!/usr/bin/env python3
"""Ambient hook — surfaces today's Wonder in Claude Code and Codex.

Runs as a PostToolUse hook in Claude Code and a Stop hook in Codex. Default
cadence is "daily" — at most one Wonder per host per local calendar day, shown
the first time the hook fires. Switch to every Nth tool call or turn by running
`python3 -m wonder.skill.cadence 5` (matches the bookshelf cadence model). Turn
it off entirely with `python3 -m wonder.skill.cadence off`.

The hook never touches the network. It reads today's pick from the on-disk
cache written by the Wonder app; if no cache exists yet, it surfaces a
deterministic offline pick from the bundled fallback set. This keeps the
host's pipeline fast.

Install with:

    python3 -m wonder.skill.installer install
"""

from __future__ import annotations

import datetime as _dt
import sys
from pathlib import Path

PROJECT_ROOT = str(Path(__file__).resolve().parents[2])
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from terminal_arcade.ambient import count_event, run_hook  # noqa: E402


def _should_fire(cadence, state: dict, host: str) -> bool:
    """Decide whether to surface a Wonder on this event.

    Mutates `state` with the host's updated event counter / last-shown date.
    """
    date_key = "codex_last_shown_date" if host == "codex" else "last_shown_date"
    today = _dt.date.today().isoformat()
    if cadence == "off":
        return False
    if cadence == "daily":
        if state.get(date_key) == today:
            return False
        state[date_key] = today
        return True
    if isinstance(cadence, int) and cadence >= 1:
        return count_event(state, host) % cadence == 0
    return False


def wonder_message(host: str, payload: dict) -> str | None:
    from wonder.skill.config import get_cadence, get_codex_cadence, update_hook_state

    cadence = get_codex_cadence() if host == "codex" else get_cadence()
    if not update_hook_state(lambda state: _should_fire(cadence, state, host)):
        return None

    from wonder.skill.wonder_picker import format_system_message, pick_wonder

    story = pick_wonder()
    if not story or not story.get("body"):
        return None
    update_hook_state(lambda state: state.update(last_story=story))
    return format_system_message(story)


def main() -> None:
    run_hook(wonder_message)


if __name__ == "__main__":
    main()
