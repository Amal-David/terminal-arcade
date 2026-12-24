"""Polyglot installer tests — active-pair switching. The hook entries are covered by test_hook_installer."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import polyglot.storage as polyglot_storage
from polyglot.data.content_loader import get_pair
from polyglot.screens.installer_screen import run_install_flow
from polyglot.skill import installer


class ActivePairPersistenceTests(unittest.TestCase):
    def test_set_active_pair_round_trips(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(polyglot_storage, "data_dir", return_value=Path(tmp)):
                polyglot_storage.set_active_pair_id("en-fr")
                self.assertEqual(polyglot_storage.get_active_pair_id(), "en-fr")

    def test_print_only_does_not_change_active_pair(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(polyglot_storage, "data_dir", return_value=Path(tmp)):
                polyglot_storage.set_active_pair_id("en-de")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(installer.main(["install", "--print", "--pair", "en-es"]), 0)
                self.assertEqual(polyglot_storage.get_active_pair_id(), "en-de")

    def test_print_screen_keeps_active_pair_and_waits_for_enter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(polyglot_storage, "data_dir", return_value=Path(tmp)):
                polyglot_storage.set_active_pair_id("en-de")
                out = io.StringIO()
                with contextlib.redirect_stdout(out), patch("builtins.input", return_value="") as wait:
                    run_install_flow(get_pair("en-es"), print_only=True)
                self.assertEqual(polyglot_storage.get_active_pair_id(), "en-de")
                self.assertIn("polyglot/skill/hook.py", out.getvalue())
                wait.assert_called_once()

    def test_unknown_pair_is_rejected_before_anything_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(polyglot_storage, "data_dir", return_value=Path(tmp)):
                with patch("terminal_arcade.hook_installer.run") as run:
                    for argv in (["install", "--yes", "--pair", "xx-yy"], ["set-pair", "xx-yy"]):
                        with contextlib.redirect_stdout(io.StringIO()):
                            self.assertEqual(installer.main(argv), 2)
                run.assert_not_called()
                self.assertIsNone(polyglot_storage.get_active_pair_id())

    def test_history_tracks_pair_picks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(polyglot_storage, "data_dir", return_value=Path(tmp)):
                polyglot_storage.set_active_pair_id("en-fr")
                polyglot_storage.set_active_pair_id("en-ja")
                polyglot_storage.set_active_pair_id("en-fr")
                cfg = polyglot_storage.load_config()
                self.assertEqual(cfg["pair_history"][-1], "en-fr")
                self.assertIn("en-ja", cfg["pair_history"])


if __name__ == "__main__":
    unittest.main()
