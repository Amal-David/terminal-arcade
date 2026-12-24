"""Pixel graphics for curses: two coloured pixels in every terminal cell.

``Art`` draws shapes in RGB and bakes them into a ``Sprite``. ``Frame`` is one
screen of xterm-256 colour numbers that sprites are stamped on before ``show``.
"""

from __future__ import annotations

import curses
import json
import math
import os
from collections import Counter
from functools import lru_cache
from pathlib import Path

from .platform import app_data_dir, atomic_write_json
from .ui import display_width

RGB = tuple[int, int, int]

WHITE: RGB = (255, 255, 255)
BLACK: RGB = (0, 0, 0)
INK: RGB = (28, 28, 28)

_CUBE = (0, 95, 135, 175, 215, 255)

# Curses packs the pair number into 8 bits of the text attribute. The games'
# classic look owns the first few pairs.
_FIRST_PAIR = 16
_LAST_PAIR = 255
_pairs: dict[tuple[int, int], int] = {}

TOGGLE_KEY = ord("\t")
_ready = False
_classic = False


def _settings_path() -> Path:
    return app_data_dir("terminal-arcade") / "settings.json"


def start(has_color: bool) -> None:
    """Prepare pixel graphics. Call once per curses session, after ``start_color``."""
    global _ready, _classic
    _pairs.clear()
    _ready = has_color and curses.COLORS >= 256 and curses.COLOR_PAIRS > _LAST_PAIR
    try:
        _classic = json.loads(_settings_path().read_text(encoding="utf-8"))["graphics"] == "classic"
    except (OSError, ValueError, KeyError, TypeError):
        _classic = False


def active() -> bool:
    return _ready and not _classic


def toggle() -> None:
    """Switch between pixel and classic graphics, and remember the choice."""
    global _classic
    if not _ready:
        return
    _classic = not _classic
    try:
        atomic_write_json(_settings_path(), {"graphics": "classic" if _classic else "pixels"})
    except OSError:
        pass


def rgb(value: str) -> RGB:
    return int(value[:2], 16), int(value[2:4], 16), int(value[4:], 16)


def mix(a: RGB, b: RGB, amount: float) -> RGB:
    return tuple(round(x + (y - x) * amount) for x, y in zip(a, b))  # type: ignore[return-value]


def _palette() -> list[RGB]:
    cube = [(r, g, b) for r in _CUBE for g in _CUBE for b in _CUBE]
    return cube + [(8 + 10 * step,) * 3 for step in range(24)]  # type: ignore[misc]


_PALETTE = _palette()


@lru_cache(maxsize=None)
def xterm(color: RGB) -> int:
    """Return the closest colour in the fixed part of the xterm 256 palette."""
    red, green, blue = color

    def distance(index: int) -> int:
        r, g, b = _PALETTE[index]
        light = 2 * (r - red) ** 2 + 4 * (g - green) ** 2 + 3 * (b - blue) ** 2
        # Weigh hue as well, or dark blues and purples turn grey.
        hue = ((r - g) - (red - green)) ** 2 + ((g - b) - (green - blue)) ** 2
        return light + 3 * hue

    return 16 + min(range(len(_PALETTE)), key=distance)


class Sprite:
    """Finished art, stored as horizontal runs so stamping it is a slice copy."""

    def __init__(self, rows: list[list[int | None]]) -> None:
        self.height = len(rows)
        self.width = len(rows[0]) if rows else 0
        self.runs: list[tuple[int, int, list[int]]] = []
        for y, row in enumerate(rows):
            x = 0
            while x < len(row):
                if row[x] is None:
                    x += 1
                    continue
                start = x
                while x < len(row) and row[x] is not None:
                    x += 1
                self.runs.append((y, start, row[start:x]))  # type: ignore[arg-type]


class Art:
    """A transparent RGB drawing surface."""

    def __init__(self, width: int, height: int, fill: RGB | None = None) -> None:
        self.width = width
        self.height = height
        self.rows: list[list[RGB | None]] = [[fill] * width for _ in range(height)]

    def dot(self, x: float, y: float, color: RGB) -> None:
        x, y = math.floor(x), math.floor(y)
        if 0 <= x < self.width and 0 <= y < self.height:
            self.rows[y][x] = color

    def rect(self, x: float, y: float, width: int, height: int, color: RGB) -> None:
        for row in range(height):
            for column in range(width):
                self.dot(x + column, y + row, color)

    def polygon(self, points: list[tuple[float, float]], color: RGB) -> None:
        ys = [y for _, y in points]
        for y in range(math.floor(min(ys)), math.ceil(max(ys)) + 1):
            middle = y + 0.5
            crossings = sorted(
                x1 + (middle - y1) * (x2 - x1) / (y2 - y1)
                for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1])
                if (y1 <= middle) != (y2 <= middle)
            )
            for left, right in zip(crossings[::2], crossings[1::2]):
                for x in range(math.ceil(left - 0.5), math.floor(right - 0.5) + 1):
                    self.dot(x, y, color)

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, color: RGB) -> None:
        for y in range(math.floor(cy - ry), math.ceil(cy + ry) + 1):
            for x in range(math.floor(cx - rx), math.ceil(cx + rx) + 1):
                if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1:
                    self.dot(x, y, color)

    def limb(
        self,
        start: tuple[float, float],
        end: tuple[float, float],
        radius: float,
        color: RGB,
        end_radius: float | None = None,
    ) -> None:
        """Draw a round-ended stroke that can taper from *radius* to *end_radius*."""
        tip = radius if end_radius is None else end_radius
        (x1, y1), (x2, y2) = start, end
        dx, dy = x2 - x1, y2 - y1
        length = dx * dx + dy * dy or 1e-9
        reach = max(radius, tip)
        for y in range(math.floor(min(y1, y2) - reach), math.ceil(max(y1, y2) + reach) + 1):
            for x in range(math.floor(min(x1, x2) - reach), math.ceil(max(x1, x2) + reach) + 1):
                px, py = x + 0.5 - x1, y + 0.5 - y1
                along = max(0.0, min(1.0, (px * dx + py * dy) / length))
                if math.hypot(px - along * dx, py - along * dy) <= radius + (tip - radius) * along:
                    self.dot(x, y, color)

    def pattern(self, x: int, y: int, rows: tuple[str, ...], colors: dict[str, RGB]) -> None:
        for dy, row in enumerate(rows):
            for dx, key in enumerate(row):
                if key in colors:
                    self.dot(x + dx, y + dy, colors[key])

    def _filled(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height and self.rows[y][x] is not None

    def shade(self, amount: float = 0.25) -> Art:
        """Light the top edges and darken the bottom edges."""
        lit = [row[:] for row in self.rows]
        for y, row in enumerate(self.rows):
            for x, color in enumerate(row):
                if color is None:
                    continue
                if not self._filled(x, y - 1):
                    lit[y][x] = mix(color, WHITE, amount)
                elif not self._filled(x, y + 1):
                    lit[y][x] = mix(color, BLACK, amount)
        self.rows = lit
        return self

    def outline(self, color: RGB = INK) -> Art:
        edge = [
            (x, y)
            for y, row in enumerate(self.rows)
            for x, existing in enumerate(row)
            if existing is None
            and any(self._filled(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        ]
        for x, y in edge:
            self.rows[y][x] = color
        return self

    def tint(self, color: RGB, amount: float) -> Art:
        self.rows = [[c and mix(c, color, amount) for c in row] for row in self.rows]
        return self

    def bake(self, flip: bool = False) -> Sprite:
        rows = [[None if c is None else xterm(c) for c in row] for row in self.rows]
        return Sprite([row[::-1] for row in rows] if flip else rows)


class Frame:
    """One screen of pixels: as wide as the terminal and twice as tall."""

    def __init__(self, columns: int, lines: int, fill: RGB = BLACK) -> None:
        self.width = columns
        self.height = lines * 2
        self.rows = [[xterm(fill)] * columns for _ in range(self.height)]
        self.labels: list[tuple[int, int, str, int, int | None]] = []

    def copy(self) -> Frame:
        twin = Frame.__new__(Frame)
        twin.width, twin.height = self.width, self.height
        twin.rows = [row[:] for row in self.rows]
        twin.labels = self.labels[:]
        return twin

    def rect(self, x: int, y: int, width: int, height: int, color: RGB) -> None:
        left, right = max(0, x), min(self.width, x + width)
        if right > left:
            paint = [xterm(color)] * (right - left)
            for row in self.rows[max(0, y) : max(0, y + height)]:
                row[left:right] = paint

    def stamp(self, sprite: Sprite, x: float, y: float) -> None:
        # round() sends halves to the even side, which makes slow movement stutter.
        left, top = math.floor(x + 0.5), math.floor(y + 0.5)
        for dy, dx, colors in sprite.runs:
            row, start = top + dy, left + dx
            if not 0 <= row < self.height or start >= self.width:
                continue
            if start < 0:
                colors, start = colors[-start:], 0
            colors = colors[: self.width - start]
            self.rows[row][start : start + len(colors)] = colors

    def text(self, column: int, line: int, text: str, color: RGB = WHITE, back: RGB | None = None) -> None:
        """Write text on a terminal cell. Without *back* it sits on the picture."""
        if 0 <= line < self.height // 2 and column < self.width:
            if column < 0:
                text, column = text[-column:], 0
            text = text[: self.width - column]
            self.labels.append((line, column, text, xterm(color), None if back is None else xterm(back)))

    def center(self, line: int, text: str, color: RGB = WHITE, back: RGB | None = None) -> None:
        self.text((self.width - display_width(text)) // 2, line, text, color, back)

    def panel(self, lines: list[tuple[str, RGB]], accent: RGB = (255, 215, 0), top: int | None = None) -> None:
        """Show a framed message, one row per line, centred unless *top* names its first row."""
        width = max(display_width(text) for text, _ in lines) + 6
        if top is None:
            top = (self.height // 2 - len(lines)) // 2
        left = (self.width - width) // 2
        self.labels = [
            (line, column, text, color, back)
            for line, column, text, color, back in self.labels
            if not (top - 1 <= line <= top + len(lines) and column <= left + width and column + display_width(text) >= left)
        ]
        self.rect(left - 1, top * 2 - 2, width + 2, len(lines) * 2 + 4, accent)
        self.rect(left, top * 2 - 1, width, len(lines) * 2 + 2, INK)
        for index, (text, color) in enumerate(lines):
            self.center(top + index, text, color)

    def _spans(self):
        """Yield (line, column, text, foreground, background, bold) runs."""
        for line in range(self.height // 2):
            top, bottom = self.rows[line * 2], self.rows[line * 2 + 1]
            x = 0
            while x < self.width:
                high, low, start = top[x], bottom[x], x
                x += 1
                while x < self.width and top[x] == high and bottom[x] == low:
                    x += 1
                yield line, start, x - start, high, low

    def show(self, stdscr) -> None:
        spans = list(self._spans())
        labels = []
        for line, column, text, color, back in self.labels:
            if back is not None:
                labels.append((line, column, text, color, back))
                continue
            under = self.rows[line * 2 + 1]
            start = 0
            for i in range(1, len(text) + 1):
                if i == len(text) or under[column + i] != under[column + start]:
                    labels.append((line, column + start, text[start:i], color, under[column + start]))
                    start = i

        # (a, b) and (b, a) share a pair: the second is drawn with the lower half block.
        # Text comes first, then the largest areas, in case the pairs run out.
        needed: Counter[tuple[int, int]] = Counter()
        for *_, a, b in labels:
            needed[min(a, b), max(a, b)] = self.width * self.height
        for _, _, count, a, b in spans:
            if a != b:
                needed[min(a, b), max(a, b)] += count
        solid = {color for pair in needed for color in pair}
        for _, _, count, a, b in spans:
            if a == b and a not in solid:
                needed[a, a] += count
        _allocate([pair for pair, _ in needed.most_common()])
        self._draw(stdscr, spans, labels)
        # Synchronized output: the terminal holds the picture until the frame is
        # complete. Terminals that do not know this mode ignore it.
        _send("\x1b[?2026h")
        try:
            stdscr.refresh()
        finally:
            _send("\x1b[?2026l")

    @staticmethod
    def _draw(stdscr, spans, labels) -> None:
        holder: dict[int, tuple[int, bool]] = {}
        for (low, high), number in _pairs.items():
            holder[low] = (number, True)
            holder.setdefault(high, (number, False))

        def put(line: int, column: int, text: str, attr: int) -> None:
            try:
                stdscr.addstr(line, column, text, attr)
            except curses.error:
                # Curses reports an error after it fills the bottom-right cell.
                pass

        for line, column, count, top, bottom in spans:
            number = _pairs.get((min(top, bottom), max(top, bottom))) if top != bottom else None
            if number is not None:
                put(line, column, ("▀" if top < bottom else "▄") * count, curses.color_pair(number))
            else:
                number, is_foreground = holder.get(top, (0, False))
                put(line, column, ("█" if is_foreground else " ") * count, curses.color_pair(number))
        for line, column, text, color, back in labels:
            number = _pairs.get((min(color, back), max(color, back)), 0)
            attr = curses.color_pair(number) | curses.A_BOLD
            put(line, column, text, attr if color <= back else attr | curses.A_REVERSE)


def _send(sequence: str) -> None:
    # Curses flushes at every refresh, so writing around one keeps the order.
    try:
        os.write(1, sequence.encode())
    except OSError:
        pass


def _allocate(needed: list[tuple[int, int]]) -> None:
    """Give each pair a number, the most important first.

    Pairs already in use keep their number, since curses repaints every cell
    whose pair changes. Only pairs this frame does not need are replaced.
    """
    wanted = needed[: _LAST_PAIR - _FIRST_PAIR + 1]
    stale = _pairs.keys() - set(wanted)
    for pair in wanted:
        if pair in _pairs:
            continue
        number = _FIRST_PAIR + len(_pairs)
        if number > _LAST_PAIR:
            number = _pairs.pop(stale.pop())
        curses.init_pair(number, *pair)
        _pairs[pair] = number
