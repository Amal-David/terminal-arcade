import contextlib
import curses
import io
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import dino_game.game as dino_game
import terminal_arcade.launcher as launcher
from terminal_arcade.launcher import (
    MIN_HEIGHT,
    MIN_WIDTH,
    build_entries,
    compute_layout,
    interpret_key,
    move_selection,
    open_launcher,
    visible_window,
)


class ArcadeLauncherTests(unittest.TestCase):
    def test_build_entries_has_expected_order_and_metadata(self) -> None:
        entries = build_entries()

        self.assertEqual(["dino", "snake", "tetris", "chess", "star_blast", "terminal_kombat", "bookshelf", "wonder", "polyglot"], [entry.id for entry in entries])
        self.assertEqual(["Dino Run", "Snake", "Tetris", "Chess", "Star Blast", "Terminal Kombat", "Bookshelf", "Wonder", "Polyglot"], [entry.title for entry in entries])
        self.assertEqual([(70, 20), (50, 20), (72, 26), (108, 48), (96, 34), (118, 38), (80, 24), (80, 24), (80, 24)], [entry.min_size for entry in entries])
        self.assertTrue(all(callable(entry.launch) for entry in entries))

    def test_move_selection_wraps_in_both_directions(self) -> None:
        self.assertEqual(2, move_selection(0, -1, 3))
        self.assertEqual(0, move_selection(2, 1, 3))

    def test_interpret_key_maps_navigation_launch_and_quit(self) -> None:
        self.assertEqual(("move", -1), interpret_key(curses.KEY_UP, 9))
        self.assertEqual(("move", 1), interpret_key(ord("j"), 9))
        self.assertEqual(("launch", None), interpret_key(10, 9))
        self.assertEqual(("launch_index", 2), interpret_key(ord("3"), 9))
        self.assertEqual(("launch_index", 5), interpret_key(ord("6"), 9))
        self.assertEqual(("launch_index", 7), interpret_key(ord("8"), 9))
        self.assertEqual(("launch_index", 8), interpret_key(ord("9"), 9))
        self.assertEqual(("quit", None), interpret_key(ord("q"), 5))

    def test_interpret_key_ignores_out_of_range_quick_launch(self) -> None:
        self.assertEqual(("noop", None), interpret_key(ord("7"), 6))
        self.assertEqual(("noop", None), interpret_key(ord("4"), 2))

    def test_open_launcher_returns_none_on_keyboard_interrupt(self) -> None:
        with patch("terminal_arcade.launcher.curses.wrapper", side_effect=KeyboardInterrupt):
            self.assertIsNone(open_launcher(build_entries()))

    def test_supported_minimum_keeps_panels_above_footer(self) -> None:
        layout = compute_layout(MIN_HEIGHT, MIN_WIDTH, len(build_entries()))

        self.assertLess(layout.list_bottom, layout.footer_y)
        self.assertLess(layout.detail_bottom, layout.footer_y)
        self.assertGreaterEqual(layout.list_capacity, 1)

    def test_visible_window_keeps_tenth_entry_in_a_bounded_viewport(self) -> None:
        entries = build_entries()
        entries.append(replace(entries[-1], id="extra", title="Extra Cabinet"))
        layout = compute_layout(MIN_HEIGHT, MIN_WIDTH, len(entries))

        start, end = visible_window(9, len(entries), layout.list_capacity)

        self.assertLessEqual(start, 9)
        self.assertGreater(end, 9)
        self.assertLessEqual(end - start, layout.list_capacity)

    def test_render_scrolls_to_the_last_entry(self) -> None:
        class MinimalScreen:
            def erase(self) -> None:
                pass

            def getmaxyx(self) -> tuple[int, int]:
                return MIN_HEIGHT, MIN_WIDTH

            def refresh(self) -> None:
                pass

        entries = build_entries()
        entries += [replace(entries[-1], id="extra", title=f"Extra Cabinet {n}") for n in range(6)]
        drawn: list[str] = []

        with patch("terminal_arcade.launcher.curses.color_pair", return_value=0), patch(
            "terminal_arcade.launcher.safe_addstr",
            side_effect=lambda _screen, _y, _x, text, _attr=0: drawn.append(text),
        ):
            launcher.render(MinimalScreen(), entries, selected=14, has_color=False)

        self.assertTrue(any("Extra Cabinet 5" in text for text in drawn))
        self.assertTrue(any("↑ more" in text for text in drawn))

    def test_entries_expose_games_and_ambient_information_architecture(self) -> None:
        entries = build_entries()

        self.assertEqual(["game"] * 6 + ["ambient"] * 3, [entry.category for entry in entries])
        self.assertIn("983", entries[6].blurb)
        self.assertIn("70", entries[8].blurb)

    def test_render_stays_in_bounds_and_preserves_panel_bottoms(self) -> None:
        class RecordingScreen:
            def __init__(self) -> None:
                self.calls: list[tuple[int, int, str]] = []

            def erase(self) -> None:
                pass

            def getmaxyx(self) -> tuple[int, int]:
                return MIN_HEIGHT, MIN_WIDTH

            def addstr(self, y: int, x: int, text: str, _attr: int = 0) -> None:
                if not (0 <= y < MIN_HEIGHT and 0 <= x < MIN_WIDTH):
                    raise AssertionError(f"out-of-bounds draw at {x},{y}")
                self.calls.append((y, x, text))

            def refresh(self) -> None:
                pass

        screen = RecordingScreen()
        entries = build_entries()
        layout = compute_layout(MIN_HEIGHT, MIN_WIDTH, len(entries))

        with patch("terminal_arcade.launcher.curses.color_pair", return_value=0):
            launcher.render(screen, entries, selected=8, has_color=False)

        polyglot_rows = [
            y
            for y, x, text in screen.calls
            if "Polyglot" in text and x < layout.detail_x
        ]
        self.assertEqual(1, len(polyglot_rows))
        self.assertLess(polyglot_rows[0], layout.list_bottom)
        self.assertEqual(1, sum(y == layout.footer_y for y, _x, _text in screen.calls))
        self.assertEqual(2, sum(y == layout.list_bottom for y, _x, _text in screen.calls))
        self.assertEqual(2, sum(y == layout.detail_bottom for y, _x, _text in screen.calls))


    def render_cells(self, selected: int, width: int = 80, height: int = 24):
        """Render one frame and return its rows, the attribute of each row and any overlaps."""
        cells: dict[tuple[int, int], str] = {}
        attrs: dict[int, list[tuple[str, int]]] = {}
        overlaps: list[str] = []

        class Screen:
            def erase(self) -> None:
                pass

            def refresh(self) -> None:
                pass

            def getmaxyx(self) -> tuple[int, int]:
                return height, width

            def addstr(self, y: int, x: int, text: str, attr: int = 0) -> None:
                # Panel titles sit on the border on purpose.
                on_border = text in (" Cabinets ", " Cabinet Card ")
                for offset, ch in enumerate(text):
                    if (y, x + offset) in cells and not on_border:
                        overlaps.append(text)
                    cells[y, x + offset] = ch
                attrs.setdefault(y, []).append((text, attr))

        launcher.render(Screen(), build_entries(), selected=selected, has_color=False)
        rows = ["".join(cells.get((y, x), " ") for x in range(width)) for y in range(height)]
        return rows, attrs, overlaps

    def test_every_cabinet_is_reachable_at_80x24_without_overlap(self) -> None:
        for index, entry in enumerate(build_entries()):
            with self.subTest(entry=entry.id):
                rows, _attrs, overlaps = self.render_cells(index)
                self.assertEqual([], overlaps)
                self.assertTrue(any(f"▶ [{index + 1}] {entry.title}" in row for row in rows))
                self.assertTrue(any("Needs terminal:" in row for row in rows))

    def test_size_line_is_highlighted_only_when_the_cabinet_does_not_fit(self) -> None:
        kombat = [entry.id for entry in build_entries()].index("terminal_kombat")

        def size_line(width: int, height: int) -> tuple[str, int]:
            _rows, attrs, _overlaps = self.render_cells(kombat, width, height)
            return next(call for calls in attrs.values() for call in calls if "Needs terminal" in call[0])

        text, attr = size_line(80, 24)
        self.assertIn("118x38", text)
        self.assertIn("80x24", text)
        self.assertTrue(attr & curses.A_REVERSE)
        text, attr = size_line(200, 50)
        self.assertNotIn("200x50", text)
        self.assertFalse(attr & curses.A_REVERSE)


class ArcadeCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.launched: list[str] = []
        entries = [
            replace(entry, launch=lambda entry_id=entry.id: self.launched.append(entry_id))
            for entry in build_entries()
        ]
        for name, value in (("build_entries", lambda: entries), ("app_data_dir", lambda _name: self.data)):
            patcher = patch.object(launcher, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_arcade(self, *args: str, choices: tuple = (None,)) -> list[int]:
        """Run the command and return the row preselected each time the launcher opened."""
        with patch("sys.argv", ["arcade", *args]), patch.object(
            launcher, "open_launcher", side_effect=choices
        ) as opened:
            launcher.run()
        return [call.args[1] for call in opened.call_args_list]

    def test_a_named_cabinet_starts_without_the_launcher(self) -> None:
        names = {
            "snake": "snake",
            "snake-game": "snake",
            "Star-Blast": "star_blast",
            "star_blast": "star_blast",
            "kombat": "terminal_kombat",
            "dino": "dino",
        }
        for name, entry_id in names.items():
            with self.subTest(name=name):
                self.launched.clear()
                self.assertEqual([], self.run_arcade(name))
                self.assertEqual([entry_id], self.launched)

    def test_help_and_unknown_names_list_the_cabinets(self) -> None:
        for args, code in ((["--help"], 0), (["pong"], 2)):
            with self.subTest(args=args):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    with self.assertRaises(SystemExit) as exited:
                        self.run_arcade(*args)
                self.assertEqual(code, exited.exception.code)
                for name in ("snake", "star-blast", "terminal-kombat", "polyglot"):
                    self.assertIn(f"\n  {name} ", out.getvalue())
        self.assertEqual([], self.launched)

    def test_the_last_cabinet_played_is_preselected_next_time(self) -> None:
        self.assertEqual([0, 3], self.run_arcade(choices=(3, None)))
        self.assertEqual([3], self.run_arcade())
        self.run_arcade("wonder")
        self.assertEqual([7], self.run_arcade())

    def test_unusable_state_opens_on_the_first_cabinet_and_is_replaced(self) -> None:
        for content in ("{broken", "[]", "{}", json.dumps({"last_played": "removed"}), json.dumps({"last_played": [1]})):
            with self.subTest(content=content):
                (self.data / "state.json").write_text(content)
                self.assertEqual([0], self.run_arcade())
                self.run_arcade("snake")
                self.assertEqual([1], self.run_arcade())


class DinoRunTests(unittest.TestCase):
    def test_run_prints_exit_message_by_default(self) -> None:
        with patch("dino_game.game.curses.wrapper") as wrapper, patch("builtins.print") as print_mock:
            dino_game.run()

        wrapper.assert_called_once_with(dino_game.main)
        print_mock.assert_called_once_with("Thanks for playing Dino Run!")

    def test_run_can_suppress_exit_message(self) -> None:
        with patch("dino_game.game.curses.wrapper") as wrapper, patch("builtins.print") as print_mock:
            dino_game.run(show_exit_message=False)

        wrapper.assert_called_once_with(dino_game.main)
        print_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
