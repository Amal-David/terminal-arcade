import curses
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import chess_game.game as chess
from chess_game.storage import normalize_stats
import dino_game.art
import dino_game.game as dino
import kombat_game.game as kombat
import snake_game.game as snake
import star_blast.art
import star_blast.game as star
import tetris_game.game as tetris
from terminal_arcade import pixels


class PixelModeTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.settings = Path(temp.name) / "settings.json"
        for target, name, value in (
            (pixels, "_settings_path", lambda: self.settings),
            (pixels, "_ready", False),
            (pixels, "_classic", False),
            (curses, "COLORS", 256),
            (curses, "COLOR_PAIRS", 32767),
        ):
            patcher = patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_terminals_without_256_colours_keep_the_classic_look(self) -> None:
        pixels.start(False)
        self.assertFalse(pixels.active())
        with patch.object(curses, "COLORS", 8):
            pixels.start(True)
            self.assertFalse(pixels.active())
            pixels.toggle()
            self.assertFalse(pixels.active())
        self.assertFalse(self.settings.exists())

    def test_the_chosen_look_is_remembered(self) -> None:
        pixels.start(True)
        self.assertTrue(pixels.active())
        pixels.toggle()
        pixels.start(True)
        self.assertFalse(pixels.active())
        pixels.toggle()
        pixels.start(True)
        self.assertTrue(pixels.active())

    def test_a_damaged_settings_file_does_not_stop_a_game(self) -> None:
        for text in ("{bad json", "[]", "null", '{"graphics": 7}'):
            self.settings.write_text(text, encoding="utf-8")
            pixels.start(True)
            self.assertTrue(pixels.active(), text)

    def test_a_frame_never_uses_more_pairs_than_curses_can_address(self) -> None:
        frame = pixels.Frame(80, 24)
        rng = random.Random(1)
        frame.rows = [[rng.randrange(16, 256) for _ in range(80)] for _ in range(48)]
        pixels.start(True)
        with (
            patch.object(curses, "init_pair") as init_pair,
            patch.object(curses, "color_pair", lambda number: number << 8),
            patch.object(pixels, "_send"),
        ):
            frame.show(MagicMock())
        numbers = [call.args[0] for call in init_pair.call_args_list]
        self.assertEqual(len(numbers), len(set(numbers)))
        # The first pairs belong to the classic look; 255 is the last a cell can hold.
        self.assertGreaterEqual(min(numbers), 16)
        self.assertLessEqual(max(numbers), 255)

    def test_a_new_scene_does_not_renumber_colours_still_on_screen(self) -> None:
        pixels.start(True)
        with patch.object(curses, "init_pair"):
            pixels._allocate([(16, high) for high in range(17, 250)])
            kept = pixels._pairs[16, 20]
            pixels._allocate([(16, 20)] + [(30, high) for high in range(31, 200)])
        self.assertEqual(pixels._pairs[16, 20], kept)
        self.assertIn((30, 199), pixels._pairs)
        self.assertEqual(len(set(pixels._pairs.values())), len(pixels._pairs))

    def test_text_keeps_its_colours_when_a_picture_needs_too_many_pairs(self) -> None:
        frame = pixels.Frame(80, 24)
        rng = random.Random(1)
        frame.rows = [[rng.randrange(16, 256) for _ in range(80)] for _ in range(48)]
        frame.text(0, 0, "PAUSED", pixels.WHITE, pixels.INK)
        pixels.start(True)
        with patch.object(curses, "init_pair"), patch.object(curses, "color_pair", lambda number: number << 8), patch.object(pixels, "_send"):
            frame.show(MagicMock())
        self.assertIn(tuple(sorted((pixels.xterm(pixels.WHITE), pixels.xterm(pixels.INK)))), pixels._pairs)


class ArtCoverageTests(unittest.TestCase):
    def test_every_dinosaur_and_hazard_has_its_own_art(self) -> None:
        def look(sprite: pixels.Sprite) -> str:
            return repr(sprite.runs)

        heroes = {look(dino_game.art.dinosaur(key, "run")) for key in dino.DINOSAUR_ORDER}
        self.assertEqual(len(heroes), len(dino.DINOSAUR_ORDER))
        hazards = {look(dino_game.art.hazard(name)) for name in dino.HAZARD_SPECS}
        self.assertEqual(len(hazards), len(dino.HAZARD_SPECS))

    def test_every_enemy_covers_the_area_that_can_be_hit(self) -> None:
        for kind, spec in star.ENEMY_SPECS.items():
            sprite = star_blast.art.enemy(kind, 0)
            self.assertGreaterEqual(sprite.width, spec.width, kind)
            self.assertGreaterEqual(sprite.height, spec.height * 2, kind)


class EveryStateDrawsTests(unittest.TestCase):
    """Pixel graphics are the default, so a state without art would crash a game mid-play."""

    def test_kombat_draws_every_action_and_phase(self) -> None:
        actions = [*kombat.ATTACKS, "idle", "walk", "crouch", "jump", "block", "hit", "ko", "victory"]
        for index in range(len(kombat.build_roster())):
            state = kombat.new_match(index)
            for action in actions:
                state.player.action = state.enemy.action = action
                for timer in (0, 1, 4):
                    state.player.action_timer = state.enemy.action_timer = state.player.walk_timer = timer
                    kombat._game_frame(kombat.MIN_WIDTH, kombat.MIN_HEIGHT, state)
            for phase in ("paused", "round_over", "match_over"):
                for winner in ("player", "enemy", None):
                    state.phase, state.last_winner = phase, winner
                    state.enemy.health = 0 if winner == "player" else 50
                    kombat._game_frame(kombat.MIN_WIDTH, kombat.MIN_HEIGHT, state)

    def test_star_blast_draws_every_ending(self) -> None:
        for screen in ("gameover", "cleared"):
            state = star.GameState()
            star.start_game(state, 80)
            star.finish_session(state, screen, "The end")
            frame = star._game_frame(state, star.MIN_WIDTH, star.MIN_HEIGHT)
            self.assertIn(state.result_hint, [label[2] for label in frame.labels])
        for kind in ("spark", "enemy", "player", "boss"):
            for stage in range(6):
                star_blast.art.blast(kind, stage)

    def test_dino_draws_every_pose(self) -> None:
        audio = SimpleNamespace(notice=None)
        for key in dino.DINOSAUR_ORDER:
            for change in ("is_paused", "is_jumping", "is_ducking", "is_dead", "roar_timer"):
                state = dino.GameState(selected_dino=key, started=True)
                setattr(state, change, 5 if change == "roar_timer" else True)
                dino._game_frame(state, audio, dino.MIN_WIDTH, dino.MIN_HEIGHT)


class SmallestWindowTests(unittest.TestCase):
    """Every screen must draw, with its text on screen, at the smallest size a game accepts."""

    def check(self, frame: pixels.Frame, *needles: str) -> None:
        text = " ".join(label[2] for label in frame.labels)
        for needle in needles:
            self.assertIn(needle, text)
        for row in frame.rows:
            self.assertEqual(len(row), frame.width)

    def test_dino(self) -> None:
        audio = SimpleNamespace(notice="Audio unavailable")
        state = dino.GameState()
        self.check(dino._title_frame(state, audio, 70, 20), dino.TITLE_CONTROLS, "Audio unavailable")
        state.started = state.is_dead = True
        self.check(dino._game_frame(state, audio, 70, 20), "retry")

    def test_snake(self) -> None:
        state = snake.GameState(frame_count=10)
        self.check(snake._title_frame(state, snake.MIN_WIDTH, snake.MIN_HEIGHT), "Press SPACE", snake.TITLE_CONTROLS)
        state = snake.new_game(0, 22, 12)
        state.started = state.is_dead = True
        self.check(snake._game_frame(state, snake.MIN_WIDTH, snake.MIN_HEIGHT), "retry")

    def test_snake_keeps_its_whole_board_visible_after_a_resize(self) -> None:
        state = snake.new_game(0, 60, 40)
        frame = snake._game_frame(state, 126, 45)
        border = pixels.xterm(pixels.rgb("5f3a00"))
        self.assertIn(border, frame.rows[-1] + frame.rows[-2] + frame.rows[-3] + frame.rows[-4])

    def test_tetris(self) -> None:
        state = tetris.GameState(board=tetris.empty_board())
        self.check(tetris._title_frame(state, tetris.MIN_WIDTH, tetris.MIN_HEIGHT), "Tab graphics", "Press SPACE")
        tetris.start_game(state, random.Random(1))
        state.is_dead = True
        self.check(tetris._game_frame(state, tetris.MIN_WIDTH, tetris.MIN_HEIGHT), "HOLD", "NEXT", "SCORE", "LEVEL", "retry")

    def test_chess(self) -> None:
        state = chess.GameState(stats=normalize_stats({}))
        self.check(chess._title_frame(state, chess.MIN_WIDTH, chess.MIN_HEIGHT), "Tab graphics")
        chess.start_new_game(state)
        self.check(chess._board_frame(state, chess.MIN_WIDTH, chess.MIN_HEIGHT), "K", "Q", "Turn White", "Move log")

    def test_star_blast(self) -> None:
        state = star.GameState()
        self.check(star._title_frame(state, star.MIN_WIDTH, star.MIN_HEIGHT), "Tab graphics")
        star.start_game(state, 80)
        state.paused = True
        self.check(star._game_frame(state, star.MIN_WIDTH, star.MIN_HEIGHT), "SCORE 0", "resume")

    def test_kombat(self) -> None:
        self.check(kombat._title_frame(kombat.MIN_WIDTH, kombat.MIN_HEIGHT, 0, kombat.build_roster()), "Tab")
        self.check(kombat._game_frame(kombat.MIN_WIDTH, kombat.MIN_HEIGHT, kombat.new_match(0)), "VOLT", "NYX")


if __name__ == "__main__":
    unittest.main()
