"""Shared phrase selection for the Claude and Codex hooks and the recall screen.

A shown phrase comes due again after 5, then 20, then 60 displays. Due phrases
take at most one display in three; the others go to phrases not seen yet.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

PROJECT_ROOT = str(Path(__file__).resolve().parents[2])
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

INTERVALS = (5, 20, 60)
REPEAT_EVERY = 3
MISSED = 0
FINISHED = len(INTERVALS) + 1

# Progress for one pair: {"shown": displays so far, "last_repeat": display number,
# "phrases": {target: [step, due]}}. `step` is MISSED, or how many times the
# phrase has been shown, up to FINISHED. `due` is a display number.


def _is_count(value) -> bool:
    return type(value) is int and value >= 0


def pair_progress(state: dict, pair_id: str) -> dict:
    """Return the pair's progress inside *state*, repairing it where malformed."""
    pairs = state.get("pairs")
    if not isinstance(pairs, dict):
        pairs = state["pairs"] = {}
    progress = pairs.get(pair_id)
    if not isinstance(progress, dict):
        progress = pairs[pair_id] = {}
    for key in ("shown", "last_repeat"):
        if not _is_count(progress.get(key)):
            progress[key] = 0
    phrases = progress.get("phrases")
    progress["phrases"] = {
        target: entry
        for target, entry in (phrases.items() if isinstance(phrases, dict) else ())
        if isinstance(entry, list) and len(entry) == 2 and all(map(_is_count, entry))
    }
    return progress


def _migrate_index_history(state: dict) -> None:
    """Move the single history of older versions, keyed by index, to its pair."""
    from polyglot.data.pairs import load_pair

    counts = state.pop("shown_counts", None)
    shown = state.pop("total_phrases_shown", 0)
    pair_id = state.pop("active_pair_id", None)
    state.pop("recent_indices", None)
    state.pop("last_phrase_idx", None)
    pair = load_pair(pair_id) if isinstance(pair_id, str) else None
    if not pair or not isinstance(counts, dict):
        return
    progress = pair_progress(state, pair_id)
    progress["shown"] += shown if _is_count(shown) else 0
    for idx, phrase in enumerate(pair.phrases):
        count = counts.get(str(idx))
        if _is_count(count) and count:
            # The display it was last shown at is unknown; count from now.
            step = min(count, FINISHED)
            due = progress["shown"] + INTERVALS[min(step, len(INTERVALS)) - 1]
            progress["phrases"].setdefault(phrase.target, [step, due])


def _advance(progress: dict, target: str) -> None:
    """Schedule the next return of a phrase that was just seen."""
    step = progress["phrases"].get(target, [0, 0])[0]
    interval = INTERVALS[min(step, len(INTERVALS) - 1)]
    progress["phrases"][target] = [min(step + 1, FINISHED), progress["shown"] + interval]


def select_phrase(phrases, progress: dict):
    """Return (phrase, whether it is a scheduled return) for the next display."""
    if not phrases:
        raise ValueError("select_phrase requires a non-empty phrases list")
    seen = progress["phrases"]
    now = progress["shown"] + 1
    if now - progress["last_repeat"] >= REPEAT_EVERY:
        due = [p for p in phrases if p.target in seen
               and seen[p.target][0] < FINISHED and seen[p.target][1] <= now]
        if due:
            # More phrases come due than the limit lets through. Finishing the
            # started ones keeps their 5/20/60 spacing; oldest-first would stretch
            # every gap to 100 displays or more.
            return max(due, key=lambda p: (seen[p.target][0] == MISSED, *seen[p.target])), True
    unseen = [p for p in phrases if p.target not in seen]
    if unseen:
        return random.choice(unseen), False
    return min(phrases, key=lambda p: seen[p.target][1]), False


def format_phrase_message(phrase: dict, total_phrases: int, pair_label: str) -> str:
    pron = phrase.get("pronunciation", "")
    note = phrase.get("note", "")
    target = phrase.get("target", "")
    source = phrase.get("source", "")
    pron_part = f"  [{pron}]" if pron else ""
    note_part = f"\n   note: {note}" if note else ""
    stats = f"[{phrase['unique_shown']}/{total_phrases} unique phrases shown]"
    return (
        f"🌍 {target}{pron_part}\n"
        f'   — "{source}" ({pair_label})'
        f"{note_part}\n"
        f"   {stats}"
    )


def pick_phrase(pair_id: str | None = None) -> dict | None:
    """Pick a phrase from the active language pair and record that it was shown."""
    from polyglot.data.pairs import load_pair as get_pair
    from polyglot.skill.config import (
        get_active_pair_id,
        update_hook_state,
    )

    if pair_id is None:
        pair_id = get_active_pair_id()
    if not pair_id:
        return None

    pair = get_pair(pair_id)
    if not pair or not pair.phrases:
        return None

    def choose(state: dict) -> dict:
        _migrate_index_history(state)
        progress = pair_progress(state, pair_id)
        entry, is_repeat = select_phrase(pair.phrases, progress)
        progress["shown"] += 1
        if is_repeat:
            progress["last_repeat"] = progress["shown"]
        _advance(progress, entry.target)

        return {
            "source": entry.source,
            "target": entry.target,
            "pronunciation": entry.pronunciation,
            "category": entry.category,
            "subcategory": entry.subcategory,
            "note": entry.note,
            "pair_id": pair.id,
            "pair_label": f"{pair.source_lang} → {pair.target_lang}",
            "total_shown": progress["shown"],
            "unique_shown": sum(p.target in progress["phrases"] for p in pair.phrases),
        }

    return update_hook_state(choose)


def recall_cards(pair, count: int) -> tuple[list, list]:
    """Return up to *count* phrases already shown, soonest due first, and unseen ones to fill up."""
    from polyglot.skill.config import update_hook_state

    def read(state: dict) -> dict:
        _migrate_index_history(state)
        return pair_progress(state, pair.id)["phrases"]

    seen = update_hook_state(read)
    shown = sorted(
        (p for p in pair.phrases if p.target in seen),
        key=lambda p: (seen[p.target][0] != MISSED, seen[p.target][1]),
    )[:count]
    unseen = [p for p in pair.phrases if p.target not in seen]
    return shown, random.sample(unseen, min(count - len(shown), len(unseen)))


def record_recall(pair_id: str, target: str, knew: bool) -> None:
    """Schedule a recalled phrase: a miss is next in line, a hit waits its next interval."""
    from polyglot.skill.config import update_hook_state

    def record(state: dict) -> None:
        progress = pair_progress(state, pair_id)
        if knew:
            _advance(progress, target)
        else:
            progress["phrases"][target] = [MISSED, progress["shown"] + 1]

    update_hook_state(record)


def total_phrase_count(pair_id: str | None = None) -> int:
    from polyglot.data.pairs import load_pair as get_pair
    from polyglot.skill.config import get_active_pair_id

    if pair_id is None:
        pair_id = get_active_pair_id()
    if not pair_id:
        return 0
    pair = get_pair(pair_id)
    return len(pair.phrases) if pair else 0
