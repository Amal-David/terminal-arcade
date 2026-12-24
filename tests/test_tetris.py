from pathlib import Path
from tempfile import TemporaryDirectory
import curses
import random
import signal
from types import SimpleNamespace
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from tetris_game.game import (
    BOARD_H,
    BOARD_W,
    CONTROLS,
    LOCK_DELAY_FRAMES,
    MAX_LOCK_RESTARTS,
    MIN_HEIGHT,
    MIN_WIDTH,
    GameState,
    Piece,
    clear_lines,
    empty_board,
    fill_queue,
    gravity_for_level,
    handle_input,
    hard_drop,
    main,
    make_bag,
    next_kinds,
    render,
    persist_high_score,
    run,
    soft_drop,
    spawn_piece,
    start_game,
    try_move,
    try_rotate,
    update,
)
from tetris_game.storage import load_high_score, save_high_score


class TetrisLogicTests(unittest.TestCase):
    def test_make_bag_returns_all_seven_pieces(self) -> None:
        bag = make_bag(random.Random(1))
        self.assertEqual(sorted("IOTSZJL"), sorted(bag))
        self.assertEqual(7, len(set(bag)))

    def test_move_clamps_at_left_wall(self) -> None:
        state = GameState(board=empty_board(), current=Piece("J", x=0, y=0))
        self.assertFalse(try_move(state, -1, 0))
        self.assertEqual(0, state.current.x)

    def test_rotate_uses_wall_kick_near_left_edge(self) -> None:
        state = GameState(board=empty_board(), current=Piece("J", rotation=0, x=0, y=0))
        self.assertTrue(try_rotate(state, 1))
        self.assertEqual(1, state.current.rotation)
        self.assertGreaterEqual(state.current.x, 0)

    def test_clear_lines_shifts_rows_down_and_scores_tetris(self) -> None:
        state = GameState(board=empty_board(), level=1)
        state.board[BOARD_H - 1] = ["I"] * BOARD_W
        state.board[BOARD_H - 2] = ["I"] * BOARD_W
        state.board[BOARD_H - 3] = ["I"] * BOARD_W
        state.board[BOARD_H - 4] = ["I"] * BOARD_W
        state.board[BOARD_H - 5][0] = "T"

        cleared = clear_lines(state)

        self.assertEqual(4, cleared)
        self.assertEqual(4, state.lines)
        self.assertEqual(800, state.score)
        self.assertEqual("T", state.board[BOARD_H - 1][0])

    def test_level_increases_every_ten_lines(self) -> None:
        state = GameState(board=empty_board(), level=1, lines=9)
        state.board[BOARD_H - 1] = ["I"] * BOARD_W

        clear_lines(state)

        self.assertEqual(10, state.lines)
        self.assertEqual(2, state.level)
        self.assertGreater(gravity_for_level(2), gravity_for_level(1))

    def test_soft_drop_awards_points_per_row(self) -> None:
        state = GameState(board=empty_board(), current=Piece("I", rotation=1, x=3, y=0), next_kind="O")

        moved = soft_drop(state)

        self.assertTrue(moved)
        self.assertEqual(1, state.score)
        self.assertEqual(1, state.current.y)

    def test_hard_drop_awards_points_and_locks_piece(self) -> None:
        rng = random.Random(1)
        state = GameState(board=empty_board(), current=Piece("O", x=3, y=0), next_kind="I")
        fill_queue(state, rng)

        distance = hard_drop(state, rng)

        self.assertGreater(distance, 0)
        self.assertEqual(distance * 2, state.score)
        self.assertIsNotNone(state.current)
        self.assertTrue(any(cell is not None for row in state.board for cell in row))

    def test_spawn_piece_top_out_sets_failure(self) -> None:
        rng = random.Random(1)
        state = GameState(board=empty_board(), next_kind="O")
        for x in range(BOARD_W):
            state.board[0][x] = "T"
            state.board[1][x] = "T"

        self.assertFalse(spawn_piece(state, rng))

    def test_start_game_initializes_current_and_next_piece(self) -> None:
        rng = random.Random(1)
        state = GameState(high_score=120, board=empty_board())

        start_game(state, rng)

        self.assertTrue(state.started)
        self.assertIsNotNone(state.current)
        self.assertIn(state.current.kind, "IOTSZJL")
        self.assertIn(state.next_kind, "IOTSZJL")


def frame(state: GameState, *keys: int, rng=random.Random(1)) -> None:
    """Advance the game one frame with *keys* waiting in the input buffer."""
    stdscr = SimpleNamespace(getch=iter([*keys, -1]).__next__)
    handle_input(stdscr, state, rng)
    update(state, rng)


class TetrisPieceControlTests(unittest.TestCase):
    def state_with(self, piece: Piece, level: int = 1) -> GameState:
        state = GameState(board=empty_board(), level=level)
        start_game(state, random.Random(1))
        state.level = level
        state.current = piece
        return state

    def locked(self, state: GameState) -> int:
        return sum(cell is not None for row in state.board for cell in row)

    def test_grounded_piece_waits_for_the_lock_delay_at_high_level(self) -> None:
        state = self.state_with(Piece("O", x=3, y=BOARD_H - 2), level=10)
        for _ in range(LOCK_DELAY_FRAMES - 1):
            frame(state, curses.KEY_DOWN)
        self.assertEqual(0, self.locked(state))
        frame(state)
        self.assertEqual(4, self.locked(state))

    def test_moves_restart_the_lock_delay_a_limited_number_of_times(self) -> None:
        state = self.state_with(Piece("O", x=3, y=BOARD_H - 2), level=10)
        frame(state)
        for move in range(MAX_LOCK_RESTARTS):
            for _ in range(LOCK_DELAY_FRAMES - 2):
                frame(state)
            frame(state, curses.KEY_LEFT if move % 2 else curses.KEY_RIGHT)
        self.assertEqual(0, self.locked(state))
        for move in range(LOCK_DELAY_FRAMES - 1):
            frame(state, curses.KEY_LEFT if move % 2 else curses.KEY_RIGHT)
        self.assertEqual(4, self.locked(state))

    def test_spinning_with_floor_kicks_cannot_stall_forever(self) -> None:
        for kind in "IT":
            for keys in ((ord("x"),), (ord("x"), ord("z"))):
                with self.subTest(kind=kind, keys=keys):
                    state = self.state_with(Piece(kind, x=3, y=BOARD_H - 2))
                    frames = 0
                    while not self.locked(state) and frames < 1300:
                        frame(state, *keys)
                        frames += 1
                    self.assertLess(frames, 1300)

    def test_held_down_stops_at_the_next_piece_until_released(self) -> None:
        state = self.state_with(Piece("O", x=3, y=BOARD_H - 4))
        for tick in range(60):
            frame(state, *([curses.KEY_DOWN] if tick % 3 == 0 else []))
            if self.locked(state):
                break
        self.assertEqual(4, self.locked(state))
        spawned_score = state.score
        for tick in range(15):
            frame(state, *([curses.KEY_DOWN] if tick % 3 == 0 else []))
        self.assertEqual(spawned_score, state.score)

        for _ in range(7):
            frame(state)
        frame(state, curses.KEY_DOWN)
        self.assertEqual(spawned_score + 1, state.score)

    def test_down_first_pressed_just_before_a_lock_does_not_carry(self) -> None:
        state = self.state_with(Piece("O", x=3, y=BOARD_H - 2))
        for _ in range(LOCK_DELAY_FRAMES - 2):
            frame(state)
        frame(state, curses.KEY_DOWN)
        # The keyboard waits about 400 ms before the first repeat, then every 90 ms.
        for tick in range(1, 31):
            frame(state, *([curses.KEY_DOWN] if tick >= 12 and tick % 3 == 0 else []))
        self.assertEqual(4, self.locked(state))
        self.assertEqual(0, state.score)

    def test_hold_swaps_once_per_piece(self) -> None:
        state = self.state_with(Piece("T", x=6, y=5))
        upcoming = next_kinds(state)
        frame(state, ord("c"))
        self.assertEqual(("T", upcoming[0]), (state.held_kind, state.current.kind))
        frame(state, ord("c"))
        self.assertEqual(("T", upcoming[0]), (state.held_kind, state.current.kind))

        frame(state, ord(" "))
        frame(state, ord("C"))
        self.assertEqual((upcoming[1], "T"), (state.held_kind, state.current.kind))
        self.assertEqual((3, -1), (state.current.x, state.current.y))

        start_game(state, random.Random(1))
        self.assertEqual((None, False), (state.held_kind, state.hold_used))

    def test_next_three_match_the_pieces_that_arrive(self) -> None:
        rng = random.Random(1)
        state = GameState(board=empty_board())
        start_game(state, rng)
        for _ in range(10):
            shown = next_kinds(state)
            self.assertEqual(3, len(shown))
            arrived = []
            for _ in range(3):
                spawn_piece(state, rng)
                arrived.append(state.current.kind)
            self.assertEqual(shown, arrived)


class TetrisLayoutTests(unittest.TestCase):
    def draw(self, state: GameState, height: int, width: int) -> list[str]:
        """Render without colour, failing on clipped text or two draws in one cell."""
        cells = {}

        def record(_stdscr, y, x, text, _attr=0):
            for offset, ch in enumerate(text):
                self.assertTrue(0 <= y < height and 0 <= x + offset < width - 1, (y, x, text))
                if not state.is_paused and not state.is_dead:
                    self.assertNotIn((y, x + offset), cells, text)
                cells[y, x + offset] = ch

        stdscr = MagicMock()
        stdscr.getmaxyx.return_value = (height, width)
        with patch("tetris_game.game.safe_addstr", side_effect=record):
            render(stdscr, state, False)
        return ["".join(cells.get((y, x), " ") for x in range(width)) for y in range(height)]

    def full_state(self) -> GameState:
        state = GameState(board=empty_board())
        start_game(state, random.Random(1))
        state.current = Piece("T", x=3, y=-1)
        state.next_kind, state.bag = "O", ["S", "Z"]
        state.held_kind, state.hold_used = "I", True
        state.score = state.high_score = 1234567
        return state

    def test_everything_fits_without_overlap(self) -> None:
        for height, width in ((24, 80), (MIN_HEIGHT, MIN_WIDTH), (50, 200)):
            for status in ("playing", "paused", "dead"):
                with self.subTest(size=(width, height), status=status):
                    state = self.full_state()
                    state.is_paused = status == "paused"
                    state.is_dead = status == "dead"
                    screen = "\n".join(self.draw(state, height, width))
                    for text in ("Hold", "I-Bar", "Next", "Square", "Snake", "Zigzag", CONTROLS):
                        self.assertIn(text, screen)
                    self.assertEqual(2, screen.count("1234567"))
                    self.assertEqual(BOARD_H * 2, screen.count("║"))

    def test_ghost_marks_the_landing_cells_without_colour(self) -> None:
        state = self.full_state()
        state.board[BOARD_H - 1][4] = "O"
        rows = self.draw(state, 24, 80)
        self.assertEqual(8, "".join(rows).count("░"))
        left = rows[1].index("║") + 1
        self.assertEqual("░░" * 3, rows[BOARD_H - 1][left + 6 : left + 12])


class TetrisMainLoopTests(unittest.TestCase):
    def play(self, state, getch, size=(40, 100)):
        """Run the real loop on *state* and return the patched score writer."""
        stdscr = MagicMock()
        stdscr.getmaxyx.side_effect = lambda: size() if callable(size) else size
        with (
            patch("tetris_game.game.prepare_screen"),
            patch("tetris_game.game.init_colors", return_value=False),
            patch("tetris_game.game.load_high_score", return_value=0),
            patch("tetris_game.game.GameState", return_value=state),
            patch("tetris_game.game.curses.napms"),
            patch("tetris_game.game.save_high_score") as save,
        ):
            stdscr.getch.side_effect = lambda: getch(save)
            try:
                main(stdscr)
            except KeyboardInterrupt:
                pass
        return save

    def started_state(self) -> GameState:
        state = GameState(board=empty_board())
        start_game(state, random.Random(1))
        return state

    def test_ctrl_c_mid_run_saves_the_new_best(self) -> None:
        state = self.started_state()
        state.high_score, state.high_score_dirty = 50, True

        def ctrl_c(_save):
            raise KeyboardInterrupt

        self.play(state, ctrl_c).assert_called_once_with(50)

    def test_new_best_is_on_disk_while_game_over_shows(self) -> None:
        state = self.started_state()
        state.board = [["I"] * (BOARD_W - 1) + [None] for _ in range(BOARD_H)]
        state.high_score, state.high_score_dirty = 50, True
        saves_seen = []

        def wait_for_top_out(save):
            if state.is_dead:
                saves_seen.append(save.call_count)
                raise KeyboardInterrupt
            return -1

        save = self.play(state, wait_for_top_out)
        self.assertEqual(1, saves_seen[0])
        save.assert_called_once_with(50)

    def test_small_window_pauses_until_the_player_resumes(self) -> None:
        state = self.started_state()
        start = state.current
        frames = 0
        seen = {}

        def getch(_save):
            nonlocal frames
            frames += 1
            seen[frames] = (state.is_paused, state.current)
            return ord("q") if frames == 80 else -1

        self.play(state, getch, size=lambda: (20, 60) if frames < 40 else (40, 100))
        self.assertEqual((True, start), seen[39])
        self.assertEqual((True, start), seen[80])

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

        with patch("tetris_game.game.curses.wrapper", side_effect=play_until_closed):
            with self.assertRaises(SystemExit):
                run()
        self.assertEqual([True], saved)


class TetrisStorageTests(unittest.TestCase):
    def test_high_score_round_trip(self) -> None:
        with TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir)
            self.assertEqual(0, load_high_score(base_dir))
            save_high_score(9000, base_dir)
            self.assertEqual(9000, load_high_score(base_dir))


class HighScoreRetryTests(unittest.TestCase):
    def test_score_is_saved_later_when_the_first_write_fails(self) -> None:
        state = SimpleNamespace(high_score=42, high_score_dirty=True)
        with patch("tetris_game.game.save_high_score", side_effect=[OSError, None]) as save:
            persist_high_score(state)
            persist_high_score(state)
            persist_high_score(state)
        self.assertEqual(save.call_count, 2)
        self.assertFalse(state.high_score_dirty)


if __name__ == "__main__":
    unittest.main()
