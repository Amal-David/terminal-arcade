import curses
import unittest
from unittest.mock import patch

from terminal_arcade import ui


class RecordingScreen:
    """Rejects addnstr, whose limit is in bytes on some Python builds."""

    def __init__(self, height=24, width=20):
        self.size = (height, width)
        self.drawn = []

    def getmaxyx(self):
        return self.size

    def addstr(self, y, x, text, attr=0):
        self.drawn.append((y, x, text))


class DisplayWidthTest(unittest.TestCase):
    def test_counts_terminal_cells_per_script(self):
        self.assertEqual(ui.display_width("hola"), 4)
        self.assertEqual(ui.display_width("これは"), 6)
        self.assertEqual(ui.display_width("한국"), 4)
        self.assertEqual(ui.display_width("═" * 30), 30)
        self.assertEqual(ui.display_width("e\u0301"), 1)
        self.assertEqual(ui.display_width("\u0e01\u0e34"), 1)


class SafeAddstrTest(unittest.TestCase):
    def test_draws_multibyte_rule_in_full(self):
        screen = RecordingScreen(width=80)
        ui.safe_addstr(screen, 0, 0, "═" * 30)
        self.assertEqual(screen.drawn, [(0, 0, "═" * 30)])

    def test_wide_text_is_clipped_by_cells_so_it_cannot_wrap(self):
        screen = RecordingScreen(width=10)
        ui.safe_addstr(screen, 0, 2, "これは何ですか")
        self.assertEqual(screen.drawn, [(0, 2, "これは")])


class PrepareScreenTest(unittest.TestCase):
    def test_shortens_escape_delay_even_when_cursor_cannot_be_hidden(self):
        with patch("curses.set_escdelay") as escdelay, patch(
            "curses.curs_set", side_effect=curses.error
        ):
            ui.prepare_screen()
        escdelay.assert_called_once_with(25)


if __name__ == "__main__":
    unittest.main()
