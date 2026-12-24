from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import snake_game.storage
import tetris_game.storage
from dino_game.storage import load_high_score, save_high_score, score_file_path


class StorageTests(unittest.TestCase):
    def test_high_score_round_trip(self) -> None:
        with TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir)
            self.assertEqual(load_high_score(base_dir), 0)
            save_high_score(245, base_dir)
            self.assertEqual(load_high_score(base_dir), 245)
            self.assertTrue(score_file_path(base_dir).exists())

    def test_invalid_score_file_falls_back_to_zero(self) -> None:
        with TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir)
            target = score_file_path(base_dir)
            target.parent.mkdir(parents=True, exist_ok=True)
            for text in ("{bad json", "[]", "null", "7", '"x"'):
                target.write_text(text, encoding="utf-8")
                self.assertEqual(load_high_score(base_dir), 0, text)

    def test_snake_and_tetris_start_with_a_damaged_score_file(self) -> None:
        for storage in (snake_game.storage, tetris_game.storage):
            with TemporaryDirectory() as temp_dir:
                target = Path(temp_dir) / "high_score.json"
                with patch.object(storage, "data_dir", lambda *_: Path(temp_dir)):
                    for text in ("{bad json", "[]", "null", '{"high_score": Infinity}'):
                        target.write_text(text, encoding="utf-8")
                        self.assertEqual(storage.load_high_score(), 0, (storage.__name__, text))
