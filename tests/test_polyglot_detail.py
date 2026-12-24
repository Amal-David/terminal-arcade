import curses
import unittest
from unittest.mock import patch

from polyglot.data.content_loader import ALL_PAIRS
from polyglot.screens import pair_detail
from polyglot.ui import widgets
from terminal_arcade.ui import display_width


class CellScreen:
    """Models terminal cells: later text covers earlier text, wide text takes two."""

    def __init__(self, height, width):
        self.size = (height, width)
        self.erase()

    def getmaxyx(self):
        return self.size

    def erase(self):
        self.cells = [[" "] * self.size[1] for _ in range(self.size[0])]

    def refresh(self):
        pass

    def addstr(self, y, x, text, attr=0):
        row = self.cells[y]
        for ch in text:
            width = display_width(ch)
            if width == 0:
                row[x - 1 if row[x - 1] else x - 2] += ch
                continue
            if row[x] == "":
                row[x - 1] = " "
            row[x] = ch
            if width == 2:
                row[x + 1] = ""
            x += width

    def line(self, y):
        return "".join(self.cells[y])


class PairDetailTests(unittest.TestCase):
    def test_no_target_or_border_is_covered_in_any_phrase(self) -> None:
        top = 9
        shown = 0
        for width in (80, 96):
            for pair in ALL_PAIRS:
                for tab_idx, tab in enumerate(pair_detail.CATEGORY_TABS):
                    phrases = [p for p in pair.phrases if p.category == tab]
                    screen = CellScreen(len(phrases) + 20, width)
                    pair_detail._render(screen, pair, tab_idx, 0, False, False)
                    for offset, entry in enumerate(phrases):
                        line = screen.line(top + offset)
                        shown += 1
                        self.assertTrue(
                            line.startswith(f"  ║ {entry.target} "), (width, pair.id, line)
                        )
                        self.assertTrue(line.endswith(" ║  "), (width, pair.id, line))
                        self.assertIn(f"— {entry.source}", line)
        self.assertEqual(shown, 2 * sum(len(pair.phrases) for pair in ALL_PAIRS))

    def test_body_text_keeps_the_terminal_foreground(self) -> None:
        with (
            patch.object(curses, "has_colors", return_value=True),
            patch.object(curses, "start_color"),
            patch.object(curses, "use_default_colors"),
            patch.object(curses, "init_pair") as init_pair,
        ):
            widgets.init_colors()
        init_pair.assert_any_call(4, -1, -1)


if __name__ == "__main__":
    unittest.main()
