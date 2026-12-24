import contextlib
import curses
import unittest
from unittest.mock import patch

from polyglot.data.content_loader import ALL_PAIRS, get_pair
from polyglot.screens import pair_detail, pair_list, recall
from polyglot.ui import widgets
from terminal_arcade.ui import display_width


class CellScreen:
    """Models terminal cells: later text covers earlier text, wide text takes two."""

    def __init__(self, height, width, keys=()):
        self.size = (height, width)
        self.keys = [ord(k) if isinstance(k, str) else k for k in keys]
        self.frames = []
        self.erase()

    def getmaxyx(self):
        return self.size

    def erase(self):
        self.cells = [[" "] * self.size[1] for _ in range(self.size[0])]

    def refresh(self):
        self.frames.append("\n".join(self.line(y) for y in range(self.size[0])))

    def keypad(self, flag):
        pass

    timeout = keypad

    def getch(self):
        return self.keys.pop(0)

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

    def test_a_card_shows_every_phrase_in_full_at_80_columns(self) -> None:
        def squash(text):
            return "".join(text.split())

        for pair in ALL_PAIRS:
            for entry in pair.phrases:
                screen = CellScreen(24, 80, "q")
                recall.open_card(screen, entry, False)
                drawn = squash(screen.frames[-1])
                for text in (entry.target, entry.source, entry.pronunciation, entry.note):
                    self.assertIn(squash(text), drawn, (pair.id, entry))

    def test_enter_opens_the_selected_row(self) -> None:
        pair = get_pair("en-es")
        with _plain_screen(), patch.object(pair_detail, "open_card") as open_card:
            pair_detail.open_detail(CellScreen(24, 80, [curses.KEY_DOWN, "\n", "q"]), pair)
        self.assertEqual(open_card.call_args.args[1], pair_detail._phrases_for_tab(pair, "script")[1])


@contextlib.contextmanager
def _plain_screen(config=None):
    """Run a screen without a terminal, colours or the real config."""
    with (
        patch("polyglot.screens.pair_list.prepare_screen"),
        patch("polyglot.screens.pair_detail.prepare_screen"),
        patch("polyglot.screens.pair_list.init_colors", return_value=False),
        patch("polyglot.screens.pair_detail.init_colors", return_value=False),
        patch("polyglot.screens.pair_list.load_config", return_value=config or {}),
        patch("polyglot.storage.load_config", return_value=config or {}),
    ):
        yield


class PairListTests(unittest.TestCase):
    def _open(self, keys, *, config=None, size=(24, 80), pair_id=None, query=""):
        screen = CellScreen(*size, keys)
        with _plain_screen(config):
            return pair_list.open_pair_list(screen, pair_id, query), screen

    def test_all_pairs_can_be_reached_and_read_at_80x24(self) -> None:
        _, screen = self._open([curses.KEY_DOWN] * 69 + ["q"])
        selected = [
            next(line for line in frame.splitlines() if "›" in line) for frame in screen.frames
        ]
        for pair, line in zip(ALL_PAIRS, selected):
            self.assertIn(f"› {pair.label} ", line)
        self.assertEqual(len(selected), 70)

    def test_active_then_recent_pairs_come_first(self) -> None:
        config = {"active_pair_id": "en-ja", "pair_history": ["en-ta", "gone", 3, "fr-en", "en-ja"]}
        _, screen = self._open("q", config=config)
        rows = screen.frames[0].splitlines()[pair_list.LIST_TOP :]
        for row, expected in zip(rows, ("en-ja", "fr-en", "en-ta", "en-es")):
            self.assertIn(expected, row)

    def test_filter_letters_do_not_trigger_hotkeys(self) -> None:
        result, _ = self._open([*"/qick", 27, "q"])
        self.assertEqual(result, ("quit", None, ""))
        for typed, expected in (("icelandic", "en-is"), ("EN-JA", "en-ja"), ("ja eng", "en-ja")):
            with self.subTest(typed=typed):
                result, _ = self._open([*"/", *typed, "\n"])
                self.assertEqual(result, ("open", expected, typed))

    def test_filter_by_code_is_not_swamped_by_letters_inside_names(self) -> None:
        # "English" contains "is" and "Spanish" contains "pa".
        for code in ("is", "pa", "ta", "ar"):
            with self.subTest(code=code):
                result, _ = self._open([*"/", *code, "\n"])
                self.assertEqual(result[:2], ("open", f"en-{code}"))

    def test_no_match_ignores_open_and_install(self) -> None:
        result, screen = self._open(["\n", "i", "q"], query="zzz")
        self.assertEqual(result[0], "quit")
        self.assertIn("No language name or code matches", screen.frames[0])

    def test_small_window_says_what_it_needs(self) -> None:
        result, screen = self._open("iq", size=(23, 80))
        self.assertEqual(result[0], "quit")
        self.assertIn("Polyglot needs 80x24", screen.frames[0])


class RecallTests(unittest.TestCase):
    def _recall(self, keys, cards):
        screen = CellScreen(24, 80, keys)
        with (
            patch.object(recall, "recall_cards", return_value=cards),
            patch.object(recall, "record_recall") as record,
        ):
            recall.open_recall(screen, get_pair("en-ja"), False)
        return screen, [call.args[1:] for call in record.call_args_list]

    def test_answer_is_hidden_until_space_and_grading_waits_for_it(self) -> None:
        cards = list(get_pair("en-ja").phrases[40:45])
        screen, recorded = self._recall("y yn n y y y", (cards, []))
        self.assertIn(cards[0].target, screen.frames[0])
        self.assertNotIn(cards[0].source, screen.frames[0])
        self.assertNotIn(cards[0].source, screen.frames[1])
        self.assertIn(cards[0].source, screen.frames[2])
        self.assertEqual(
            recorded, [(card.target, knew) for card, knew in zip(cards, (True, False, True, True, True))]
        )

    def test_too_few_shown_phrases_offers_unseen_ones_first(self) -> None:
        cards = get_pair("en-ja").phrases
        screen, recorded = self._recall("q", (list(cards[:2]), list(cards[2:5])))
        self.assertIn("seen 2 phrases", screen.frames[0])
        self.assertIn("Fill up with 3", screen.frames[0])
        self.assertEqual(recorded, [])


if __name__ == "__main__":
    unittest.main()
