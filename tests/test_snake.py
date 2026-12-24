"""Tests for the snake game."""

import curses
import signal
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from snake_game.game import (
    DOWN,
    LEFT,
    OPPOSITES,
    RIGHT,
    UP,
    GameState,
    handle_input,
    main,
    move_snake,
    new_game,
    persist_high_score,
    run,
    spawn_food,
    update,
)

# Tests use a fixed 30x20 grid (the default)
GW, GH = 30, 20


class TestSnakeMovement(unittest.TestCase):
    def test_move_right(self):
        state = new_game(0, GW, GH)
        state.direction = RIGHT
        head_before = state.snake[0]
        move_snake(state)
        hx, hy = state.snake[0]
        self.assertEqual(hx, head_before[0] + 1)
        self.assertEqual(hy, head_before[1])
        self.assertFalse(state.is_dead)

    def test_move_all_directions(self):
        setups = {
            UP: [(10, 10), (10, 11), (10, 12)],
            DOWN: [(10, 10), (10, 9), (10, 8)],
            LEFT: [(10, 10), (11, 10), (12, 10)],
            RIGHT: [(10, 10), (9, 10), (8, 10)],
        }
        for direction, snake in setups.items():
            state = new_game(0, GW, GH)
            state.snake = list(snake)
            state.direction = direction
            move_snake(state)
            hx, hy = state.snake[0]
            dx, dy = direction
            self.assertEqual(hx, 10 + dx)
            self.assertEqual(hy, 10 + dy)
            self.assertFalse(state.is_dead, f"Died moving {direction}")

    def test_hits_right_wall(self):
        state = new_game(0, GW, GH)
        state.snake = [(GW - 1, 10), (GW - 2, 10), (GW - 3, 10)]
        state.direction = RIGHT
        move_snake(state)
        self.assertTrue(state.is_dead)

    def test_hits_left_wall(self):
        state = new_game(0, GW, GH)
        state.snake = [(0, 10), (1, 10), (2, 10)]
        state.direction = LEFT
        move_snake(state)
        self.assertTrue(state.is_dead)

    def test_hits_top_wall(self):
        state = new_game(0, GW, GH)
        state.snake = [(10, 0), (10, 1), (10, 2)]
        state.direction = UP
        move_snake(state)
        self.assertTrue(state.is_dead)

    def test_hits_bottom_wall(self):
        state = new_game(0, GW, GH)
        state.snake = [(10, GH - 1), (10, GH - 2), (10, GH - 3)]
        state.direction = DOWN
        move_snake(state)
        self.assertTrue(state.is_dead)


class TestCollision(unittest.TestCase):
    def test_self_collision(self):
        state = new_game(0, GW, GH)
        state.snake = [(5, 5), (6, 5), (6, 6), (5, 6), (4, 6), (4, 5)]
        state.direction = DOWN
        move_snake(state)
        self.assertTrue(state.is_dead)

    def test_no_collision_normal(self):
        state = new_game(0, GW, GH)
        state.snake = [(10, 10), (9, 10), (8, 10)]
        state.direction = RIGHT
        move_snake(state)
        self.assertFalse(state.is_dead)


class TestFood(unittest.TestCase):
    def test_spawn_not_on_snake(self):
        state = new_game(0, GW, GH)
        for _ in range(100):
            food = spawn_food(state)
            self.assertNotIn(food, state.snake)
            self.assertTrue(0 <= food[0] < GW)
            self.assertTrue(0 <= food[1] < GH)

    def test_eating_food_grows_snake(self):
        state = new_game(0, GW, GH)
        state.snake = [(10, 10), (9, 10), (8, 10)]
        state.food = (11, 10)
        state.direction = RIGHT
        old_len = len(state.snake)
        move_snake(state)
        self.assertEqual(len(state.snake), old_len + 1)
        self.assertEqual(state.food_eaten, 1)
        self.assertEqual(state.score, 10)

    def test_eating_food_spawns_new(self):
        state = new_game(0, GW, GH)
        state.snake = [(10, 10), (9, 10), (8, 10)]
        old_food = (11, 10)
        state.food = old_food
        state.direction = RIGHT
        move_snake(state)
        self.assertNotEqual(state.food, old_food)


class TestDirectionChange(unittest.TestCase):
    def test_opposites_defined(self):
        self.assertEqual(OPPOSITES[UP], DOWN)
        self.assertEqual(OPPOSITES[DOWN], UP)
        self.assertEqual(OPPOSITES[LEFT], RIGHT)
        self.assertEqual(OPPOSITES[RIGHT], LEFT)

    def press(self, state, *keys):
        """Deliver each key in its own frame, all before the snake next moves."""
        for key in keys:
            handle_input(MagicMock(getch=MagicMock(side_effect=[key, -1])), state)

    def test_fast_u_turn_keeps_both_turns(self):
        state = new_game(0, GW, GH)
        state.started = True
        x, y = state.snake[0]
        self.press(state, curses.KEY_UP, curses.KEY_UP, curses.KEY_LEFT)
        move_snake(state)
        self.assertEqual((x, y - 1), state.snake[0])
        move_snake(state)
        self.assertEqual((x - 1, y - 1), state.snake[0])

    def test_reversal_is_ignored(self):
        for keys, expected in (
            ([curses.KEY_LEFT], RIGHT),
            ([curses.KEY_UP, curses.KEY_DOWN], UP),
        ):
            state = new_game(0, GW, GH)
            state.started = True
            self.press(state, *keys)
            for _ in range(3):
                move_snake(state)
            self.assertEqual(expected, state.direction)
            self.assertFalse(state.is_dead)


class TestSpeedProgression(unittest.TestCase):
    def test_speed_increases_every_5_food(self):
        state = new_game(0, GW, GH)
        initial_speed = state.speed
        for i in range(5):
            state.snake = [(10, 10), (9, 10), (8, 10)]
            state.food = (11, 10)
            state.direction = RIGHT
            move_snake(state)
            state.food = spawn_food(state)
        self.assertGreater(state.speed, initial_speed)


class TestHighScore(unittest.TestCase):
    def test_new_high_score_tracked(self):
        state = new_game(0, GW, GH)
        state.snake = [(10, 10), (9, 10), (8, 10)]
        state.food = (11, 10)
        state.direction = RIGHT
        move_snake(state)
        self.assertTrue(state.new_high_score)
        self.assertEqual(state.high_score, 10)

    def test_no_new_high_score_when_below(self):
        state = new_game(1000, GW, GH)
        state.snake = [(10, 10), (9, 10), (8, 10)]
        state.food = (11, 10)
        state.direction = RIGHT
        move_snake(state)
        self.assertFalse(state.new_high_score)


class TestMainLoop(unittest.TestCase):
    def play(self, state, getch, size=(30, 100)):
        """Run the real loop on *state* and return the patched score writer."""
        stdscr = MagicMock()
        stdscr.getmaxyx.side_effect = lambda: size() if callable(size) else size
        with (
            patch("snake_game.game.prepare_screen"),
            patch("snake_game.game.init_colors", return_value=False),
            patch("snake_game.game.load_high_score", return_value=0),
            patch("snake_game.game.new_game", return_value=state),
            patch("snake_game.game.curses.napms"),
            patch("snake_game.game.save_high_score") as save,
        ):
            stdscr.getch.side_effect = lambda: getch(save)
            try:
                main(stdscr)
            except KeyboardInterrupt:
                pass
        return save

    def test_ctrl_c_mid_run_saves_the_new_best(self):
        state = new_game(0, GW, GH)
        state.started = True
        state.high_score, state.high_score_dirty = 50, True

        def ctrl_c(_save):
            raise KeyboardInterrupt

        self.play(state, ctrl_c).assert_called_once_with(50)

    def test_new_best_is_on_disk_while_game_over_shows(self):
        state = new_game(0, GW, GH)
        state.started = True
        state.high_score, state.high_score_dirty = 50, True
        saves_seen = []

        def wait_for_death(save):
            if state.is_dead:
                saves_seen.append(save.call_count)
                raise KeyboardInterrupt
            return -1

        save = self.play(state, wait_for_death)
        self.assertEqual(1, saves_seen[0])
        save.assert_called_once_with(50)

    def test_small_window_pauses_until_the_player_resumes(self):
        state = new_game(0, GW, GH)
        state.started = True
        start = state.snake[0]
        frames = 0
        paused = {}

        def getch(_save):
            nonlocal frames
            frames += 1
            paused[frames] = (state.is_paused, state.snake[0])
            return ord("q") if frames == 80 else -1

        self.play(state, getch, size=lambda: (10, 40) if frames < 40 else (30, 100))
        self.assertEqual((True, start), paused[39])
        self.assertEqual((True, start), paused[80])

    def test_closing_the_window_unwinds_so_scores_are_saved(self):
        previous = signal.getsignal(signal.SIGHUP)
        self.addCleanup(signal.signal, signal.SIGHUP, previous)
        saved = []

        def play_until_closed(_main):
            try:
                signal.raise_signal(signal.SIGHUP)
            finally:
                signal.raise_signal(signal.SIGHUP)
                saved.append(True)

        with patch("snake_game.game.curses.wrapper", side_effect=play_until_closed):
            with self.assertRaises(SystemExit):
                run()
        self.assertEqual([True], saved)


class TestGridSizing(unittest.TestCase):
    def test_compute_grid_size_fills_terminal(self):
        from snake_game.game import compute_grid_size
        gw, gh = compute_grid_size(50, 200)
        # Should fill roughly 80% of available space
        self.assertGreater(gw, 50)
        self.assertGreater(gh, 25)

    def test_compute_grid_size_minimum(self):
        from snake_game.game import compute_grid_size
        gw, gh = compute_grid_size(20, 50)
        self.assertGreaterEqual(gw, 15)
        self.assertGreaterEqual(gh, 10)

    def test_new_game_uses_grid_size(self):
        state = new_game(0, 40, 30)
        self.assertEqual(state.grid_w, 40)
        self.assertEqual(state.grid_h, 30)
        # Snake should be centered
        hx, hy = state.snake[0]
        self.assertEqual(hx, 20)
        self.assertEqual(hy, 15)


class HighScoreRetryTests(unittest.TestCase):
    def test_score_is_saved_later_when_the_first_write_fails(self) -> None:
        state = SimpleNamespace(high_score=42, high_score_dirty=True)
        with patch("snake_game.game.save_high_score", side_effect=[OSError, None]) as save:
            persist_high_score(state)
            persist_high_score(state)
            persist_high_score(state)
        self.assertEqual(save.call_count, 2)
        self.assertFalse(state.high_score_dirty)


if __name__ == "__main__":
    unittest.main()
