"""Polyglot ambient hook tests — picker variety + cadence gating."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import polyglot.skill.config as polyglot_config
import polyglot.storage as polyglot_storage
from polyglot.data.pairs import load_pair
from polyglot.skill.phrase_picker import (
    pick_phrase,
    recall_cards,
    record_recall,
    total_phrase_count,
)


def _with_isolated_state(test_method):
    """Decorator: route hook state + polyglot config to a tempdir."""

    def wrapper(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            state_file = tmp_path / "hook_state.json"

            real_load_config = polyglot_storage.load_config
            real_save_config = polyglot_storage.save_config

            def fake_load_config(base_dir=None):
                return real_load_config(tmp_path)

            def fake_save_config(cfg, base_dir=None):
                real_save_config(cfg, tmp_path)

            with patch.object(polyglot_config, "HOOK_STATE_FILE", state_file), \
                 patch.object(polyglot_storage, "load_config", fake_load_config), \
                 patch.object(polyglot_storage, "save_config", fake_save_config):
                test_method(self)

    return wrapper


class PhraseReturnTests(unittest.TestCase):
    @_with_isolated_state
    def test_phrases_return_after_growing_gaps_in_at_most_one_display_in_three(self) -> None:
        shown_at: dict[str, list[int]] = {}
        repeats = []
        for now in range(1, 151):
            times = shown_at.setdefault(pick_phrase("en-es")["target"], [])
            if times:
                repeats.append(now)
            times.append(now)

        self.assertGreater(len(repeats), 40)
        self.assertTrue(all(b - a >= 3 for a, b in zip(repeats, repeats[1:])))
        full = [t for t in shown_at.values() if len(t) == 4]
        self.assertGreater(len(full), 10)
        for times in full:
            for gap, interval in zip((b - a for a, b in zip(times, times[1:])), (5, 20, 60)):
                self.assertGreaterEqual(gap, interval)
                self.assertLessEqual(gap, interval * 2)

    @_with_isolated_state
    def test_every_phrase_is_seen_then_the_longest_waiting_comes_back(self) -> None:
        total = total_phrase_count("en-es")
        order = [pick_phrase("en-es")["target"] for _ in range(total * 3)]
        self.assertEqual(len(set(order[: total * 2])), total)
        # With nothing new left, no phrase is stuck behind the ones in rotation.
        self.assertGreater(len(set(order[total * 2 :])), total // 2)

    @_with_isolated_state
    def test_missed_phrase_comes_back_before_other_due_phrases(self) -> None:
        for _ in range(60):
            pick_phrase("en-es")
        missed = recall_cards(load_pair("en-es"), 5)[0][-1].target
        record_recall("en-es", missed, knew=False)
        self.assertIn(missed, [pick_phrase("en-es")["target"] for _ in range(3)])

    @_with_isolated_state
    def test_known_phrase_is_not_shown_again_at_once(self) -> None:
        for _ in range(12):
            pick_phrase("en-es")
        known = recall_cards(load_pair("en-es"), 5)[0][0].target
        record_recall("en-es", known, knew=True)
        self.assertNotIn(known, [pick_phrase("en-es")["target"] for _ in range(4)])


class HookEndToEndTests(unittest.TestCase):
    @_with_isolated_state
    def test_pick_phrase_returns_none_without_active_pair(self) -> None:
        polyglot_storage.set_active_pair_id(None)
        self.assertIsNone(pick_phrase())

    @_with_isolated_state
    def test_pick_phrase_picks_from_active_pair(self) -> None:
        polyglot_storage.set_active_pair_id("en-es")
        result = pick_phrase()
        self.assertIsNotNone(result)
        self.assertEqual(result["pair_id"], "en-es")
        self.assertEqual(result["pair_label"], "English → Spanish")
        self.assertTrue(result["target"])
        self.assertEqual(result["unique_shown"], 1)

    @_with_isolated_state
    def test_switching_pair_and_back_keeps_progress(self) -> None:
        for _ in range(4):
            pick_phrase("en-es")
        before = polyglot_config.load_hook_state()["pairs"]["en-es"]
        self.assertEqual(before["shown"], 4)
        self.assertEqual(pick_phrase("en-ja")["unique_shown"], 1)
        self.assertEqual(polyglot_config.load_hook_state()["pairs"]["en-es"], before)
        self.assertEqual(pick_phrase("en-es")["unique_shown"], 5)

    @_with_isolated_state
    def test_history_from_older_versions_moves_to_its_own_pair(self) -> None:
        phrases = load_pair("en-es").phrases
        polyglot_config.HOOK_STATE_FILE.write_text(json.dumps({
            "call_count": 40, "codex_turn_count": 2, "last_phrase_idx": 3,
            "shown_counts": {"0": 2, "3": 1, "9999": 1, "x": 1}, "recent_indices": [0, 0, 3],
            "active_pair_id": "en-es", "total_phrases_shown": 3,
        }))
        pick_phrase("en-ja")
        state = polyglot_config.load_hook_state()
        self.assertEqual(state["call_count"], 40)
        self.assertEqual(set(state), {"call_count", "codex_turn_count", "pairs"})
        self.assertEqual(
            set(state["pairs"]["en-es"]["phrases"]), {phrases[0].target, phrases[3].target}
        )
        self.assertEqual(pick_phrase("en-es")["unique_shown"], 3)

    @_with_isolated_state
    def test_malformed_progress_does_not_silence_the_hook(self) -> None:
        good = load_pair("en-es").phrases[0].target
        for pairs in (
            7,
            {"en-es": []},
            {"en-es": {"shown": "x", "last_repeat": None, "phrases": [1]}},
            {"en-es": {"shown": 9, "phrases": {good: [1, 5], "a": 3, "b": [None, 1], "c": [1]}}},
        ):
            with self.subTest(pairs=pairs):
                polyglot_config.HOOK_STATE_FILE.write_text(json.dumps({"pairs": pairs}))
                self.assertIsNotNone(pick_phrase("en-es"))
        self.assertIn(good, polyglot_config.load_hook_state()["pairs"]["en-es"]["phrases"])

    @_with_isolated_state
    def test_total_phrase_count_matches_pair_data(self) -> None:
        polyglot_storage.set_active_pair_id("en-es")
        from polyglot.data.content_loader import get_pair
        self.assertEqual(total_phrase_count(), len(get_pair("en-es").phrases))


class HookScriptTests(unittest.TestCase):
    """Smoke-test the actual hook.py entry point against an isolated state."""

    @_with_isolated_state
    def test_hook_returns_empty_when_no_active_pair(self) -> None:
        polyglot_storage.set_active_pair_id(None)
        import polyglot.skill.hook as hook
        with patch.object(sys, "stdin", _StubStdin('{"tool_name":"Bash"}')):
            with patch("builtins.print") as mock_print:
                hook.main()
        printed = mock_print.call_args[0][0]
        self.assertEqual(json.loads(printed), {})

    @_with_isolated_state
    def test_hook_returns_empty_off_cadence(self) -> None:
        polyglot_storage.set_active_pair_id("en-es")
        cfg = polyglot_storage.load_config()
        cfg["phrase_cadence"] = 5
        polyglot_storage.save_config(cfg)
        # First call: call_count=1, not divisible by 5 → empty.
        import polyglot.skill.hook as hook
        with patch.object(sys, "stdin", _StubStdin('{"tool_name":"Bash"}')):
            with patch("builtins.print") as mock_print:
                hook.main()
        printed = mock_print.call_args[0][0]
        self.assertEqual(json.loads(printed), {})

    @_with_isolated_state
    def test_hook_emits_system_message_on_cadence(self) -> None:
        polyglot_storage.set_active_pair_id("en-es")
        cfg = polyglot_storage.load_config()
        cfg["phrase_cadence"] = 1
        polyglot_storage.save_config(cfg)
        import polyglot.skill.hook as hook
        with patch.object(sys, "stdin", _StubStdin('{"tool_name":"Bash"}')):
            with patch("builtins.print") as mock_print:
                hook.main()
        printed = mock_print.call_args[0][0]
        payload = json.loads(printed)
        self.assertIn("systemMessage", payload)
        self.assertIn("English → Spanish", payload["systemMessage"])


class _StubStdin:
    """Minimal stand-in for sys.stdin so json.load can run on a fake stream."""

    def __init__(self, text: str) -> None:
        self._text = text

    def read(self) -> str:
        return self._text


if __name__ == "__main__":
    unittest.main()
