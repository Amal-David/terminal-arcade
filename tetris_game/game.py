"""Classic single-player Tetris for the terminal arcade."""

from __future__ import annotations

import curses
import random
import signal
import sys
import time
from dataclasses import dataclass, field
from functools import lru_cache

from terminal_arcade import pixels
from terminal_arcade.pixels import rgb
from terminal_arcade.ui import prepare_screen, safe_addstr

from .storage import load_high_score, save_high_score


FPS = 30
FRAME_TIME = 1.0 / FPS
MIN_WIDTH = 72
MIN_HEIGHT = 24

BOARD_W = 10
BOARD_H = 20
PREVIEW_COUNT = 3
PREVIEW_STRIDE = 4

LOCK_DELAY_FRAMES = FPS // 2
MAX_LOCK_RESTARTS = 15

# Terminals report no key release, so a hold is a run of Down presses with short gaps.
# The gap after the first press is the keyboard's longer delay before repeating.
FIRST_REPEAT_FRAMES = 20
REPEAT_FRAMES = 6

MOVE_LEFT_KEYS = {curses.KEY_LEFT, ord("a"), ord("A")}
MOVE_RIGHT_KEYS = {curses.KEY_RIGHT, ord("d"), ord("D")}
SOFT_DROP_KEYS = {curses.KEY_DOWN, ord("s"), ord("S")}
HARD_DROP_KEYS = {ord(" ")}
ROTATE_CW_KEYS = {curses.KEY_UP, ord("x"), ord("X")}
ROTATE_CCW_KEYS = {ord("z"), ord("Z")}
HOLD_KEYS = {ord("c"), ord("C")}
PAUSE_KEYS = {ord("p"), ord("P")}
QUIT_KEYS = {ord("q"), ord("Q"), 27}
START_KEYS = {ord(" "), curses.KEY_ENTER, 10, 13}

PIECE_COLORS = {
    "I": 1,
    "O": 2,
    "T": 3,
    "S": 4,
    "Z": 5,
    "J": 6,
    "L": 7,
}

PIXEL_COLORS = {
    "I": "00d7ff",
    "O": "ffd700",
    "T": "af5fff",
    "S": "5fd700",
    "Z": "ff5f5f",
    "J": "5f87ff",
    "L": "ff8700",
}

PIECE_NAMES = {
    "I": "I-Bar",
    "O": "Square",
    "T": "Tee",
    "S": "Snake",
    "Z": "Zigzag",
    "J": "J-Hook",
    "L": "L-Hook",
}

PIECE_ORDER = ("I", "O", "T", "S", "Z", "J", "L")

TETROMINOES = {
    "I": (
        ((0, 1), (1, 1), (2, 1), (3, 1)),
        ((2, 0), (2, 1), (2, 2), (2, 3)),
        ((0, 2), (1, 2), (2, 2), (3, 2)),
        ((1, 0), (1, 1), (1, 2), (1, 3)),
    ),
    "O": (
        ((1, 0), (2, 0), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (2, 1)),
    ),
    "T": (
        ((1, 0), (0, 1), (1, 1), (2, 1)),
        ((1, 0), (1, 1), (2, 1), (1, 2)),
        ((0, 1), (1, 1), (2, 1), (1, 2)),
        ((1, 0), (0, 1), (1, 1), (1, 2)),
    ),
    "S": (
        ((1, 0), (2, 0), (0, 1), (1, 1)),
        ((1, 0), (1, 1), (2, 1), (2, 2)),
        ((1, 1), (2, 1), (0, 2), (1, 2)),
        ((0, 0), (0, 1), (1, 1), (1, 2)),
    ),
    "Z": (
        ((0, 0), (1, 0), (1, 1), (2, 1)),
        ((2, 0), (1, 1), (2, 1), (1, 2)),
        ((0, 1), (1, 1), (1, 2), (2, 2)),
        ((1, 0), (0, 1), (1, 1), (0, 2)),
    ),
    "J": (
        ((0, 0), (0, 1), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (1, 2)),
        ((0, 1), (1, 1), (2, 1), (2, 2)),
        ((1, 0), (1, 1), (0, 2), (1, 2)),
    ),
    "L": (
        ((2, 0), (0, 1), (1, 1), (2, 1)),
        ((1, 0), (1, 1), (1, 2), (2, 2)),
        ((0, 1), (1, 1), (2, 1), (0, 2)),
        ((0, 0), (1, 0), (1, 1), (1, 2)),
    ),
}

JLSTZ_KICKS = {
    (0, 1): ((0, 0), (-1, 0), (-1, -1), (0, 2), (-1, 2)),
    (1, 0): ((0, 0), (1, 0), (1, 1), (0, -2), (1, -2)),
    (1, 2): ((0, 0), (1, 0), (1, 1), (0, -2), (1, -2)),
    (2, 1): ((0, 0), (-1, 0), (-1, -1), (0, 2), (-1, 2)),
    (2, 3): ((0, 0), (1, 0), (1, -1), (0, 2), (1, 2)),
    (3, 2): ((0, 0), (-1, 0), (-1, 1), (0, -2), (-1, -2)),
    (3, 0): ((0, 0), (-1, 0), (-1, 1), (0, -2), (-1, -2)),
    (0, 3): ((0, 0), (1, 0), (1, -1), (0, 2), (1, 2)),
}

I_KICKS = {
    (0, 1): ((0, 0), (-2, 0), (1, 0), (-2, 1), (1, -2)),
    (1, 0): ((0, 0), (2, 0), (-1, 0), (2, -1), (-1, 2)),
    (1, 2): ((0, 0), (-1, 0), (2, 0), (-1, -2), (2, 1)),
    (2, 1): ((0, 0), (1, 0), (-2, 0), (1, 2), (-2, -1)),
    (2, 3): ((0, 0), (2, 0), (-1, 0), (2, -1), (-1, 2)),
    (3, 2): ((0, 0), (-2, 0), (1, 0), (-2, 1), (1, -2)),
    (3, 0): ((0, 0), (1, 0), (-2, 0), (1, 2), (-2, -1)),
    (0, 3): ((0, 0), (-1, 0), (2, 0), (-1, -2), (2, 1)),
}

LINE_SCORES = {
    1: 100,
    2: 300,
    3: 500,
    4: 800,
}

TITLE_ART = [
    " ████████╗███████╗████████╗██████╗ ██╗███████╗",
    " ╚══██╔══╝██╔════╝╚══██╔══╝██╔══██╗██║██╔════╝",
    "    ██║   █████╗     ██║   ██████╔╝██║███████╗",
    "    ██║   ██╔══╝     ██║   ██╔══██╗██║╚════██║",
    "    ██║   ███████╗   ██║   ██║  ██║██║███████║",
    "    ╚═╝   ╚══════╝   ╚═╝   ╚═╝  ╚═╝╚═╝╚══════╝",
]

GRAPHICS_HINT = "Tab graphics"
CONTROLS = "←→ move  ↓ drop  SPACE hard drop  ↑/Z rotate  C hold  P pause  Q quit"


@dataclass
class Piece:
    kind: str
    rotation: int = 0
    x: int = 3
    y: int = 0


@dataclass
class GameState:
    board: list[list[str | None]] = field(default_factory=list)
    current: Piece | None = None
    next_kind: str = "I"
    bag: list[str] = field(default_factory=list)
    held_kind: str | None = None
    hold_used: bool = False
    score: int = 0
    lines: int = 0
    level: int = 1
    high_score: int = 0
    started: bool = False
    is_dead: bool = False
    is_paused: bool = False
    running: bool = True
    drop_progress: float = 0.0
    lock_frames: int = 0
    lock_restarts: int = 0
    down_held: bool = False
    down_blocked: bool = False
    down_idle_frames: int = 0
    down_gap_limit: int = FIRST_REPEAT_FRAMES
    frame_count: int = 0
    game_over_timer: int = 0
    high_score_dirty: bool = False
    new_high_score: bool = False


def empty_board() -> list[list[str | None]]:
    return [[None for _ in range(BOARD_W)] for _ in range(BOARD_H)]


def gravity_for_level(level: int) -> float:
    return min(2.6, 0.04 + (level - 1) * 0.03)


def make_bag(rng: random.Random) -> list[str]:
    bag = list(PIECE_ORDER)
    rng.shuffle(bag)
    return bag


def cells_for(piece: Piece) -> tuple[tuple[int, int], ...]:
    return tuple((piece.x + dx, piece.y + dy) for dx, dy in TETROMINOES[piece.kind][piece.rotation])


def can_place(board: list[list[str | None]], piece: Piece) -> bool:
    for x, y in cells_for(piece):
        if x < 0 or x >= BOARD_W or y >= BOARD_H:
            return False
        if y >= 0 and board[y][x] is not None:
            return False
    return True


def fill_queue(state: GameState, rng: random.Random) -> None:
    while len(state.bag) < PREVIEW_COUNT - 1:
        state.bag += make_bag(rng)


def pop_next_kind(state: GameState, rng: random.Random) -> str:
    fill_queue(state, rng)
    kind = state.bag.pop(0)
    fill_queue(state, rng)
    return kind


def next_kinds(state: GameState) -> list[str]:
    return [state.next_kind] + state.bag[: PREVIEW_COUNT - 1]


def enter_piece(state: GameState, kind: str) -> bool:
    state.current = Piece(kind=kind, rotation=0, x=3, y=-1)
    state.drop_progress = 0.0
    state.lock_frames = 0
    state.lock_restarts = 0
    state.down_blocked = state.down_held
    state.is_dead = not can_place(state.board, state.current)
    return not state.is_dead


def spawn_piece(state: GameState, rng: random.Random) -> bool:
    kind = state.next_kind
    state.next_kind = pop_next_kind(state, rng)
    return enter_piece(state, kind)


def hold_piece(state: GameState, rng: random.Random) -> None:
    if state.current is None or state.hold_used:
        return
    swapped_in = state.held_kind
    state.held_kind = state.current.kind
    state.hold_used = True
    if swapped_in is None:
        spawn_piece(state, rng)
    else:
        enter_piece(state, swapped_in)


def start_game(state: GameState, rng: random.Random) -> None:
    state.board = empty_board()
    state.bag = []
    state.held_kind = None
    state.hold_used = False
    state.score = 0
    state.lines = 0
    state.level = 1
    state.started = True
    state.is_paused = False
    state.frame_count = 0
    state.game_over_timer = 0
    state.new_high_score = False
    state.next_kind = pop_next_kind(state, rng)
    spawn_piece(state, rng)


def try_move(state: GameState, dx: int, dy: int) -> bool:
    if state.current is None:
        return False
    moved = Piece(state.current.kind, state.current.rotation, state.current.x + dx, state.current.y + dy)
    if can_place(state.board, moved):
        state.current = moved
        return True
    return False


def kick_tests(kind: str, from_rotation: int, to_rotation: int) -> tuple[tuple[int, int], ...]:
    if kind == "O":
        return ((0, 0),)
    if kind == "I":
        return I_KICKS[(from_rotation, to_rotation)]
    return JLSTZ_KICKS[(from_rotation, to_rotation)]


def try_rotate(state: GameState, direction: int) -> bool:
    if state.current is None:
        return False
    old = state.current
    new_rotation = (old.rotation + direction) % 4
    for dx, dy in kick_tests(old.kind, old.rotation, new_rotation):
        # Kicks that lift the piece spend restarts too, or rotating could keep it airborne forever.
        if dy < 0 and state.lock_restarts >= MAX_LOCK_RESTARTS:
            continue
        rotated = Piece(old.kind, new_rotation, old.x + dx, old.y + dy)
        if can_place(state.board, rotated):
            state.current = rotated
            if dy < 0:
                state.lock_frames = 0
                state.lock_restarts += 1
            return True
    return False


def lock_piece(state: GameState) -> int:
    if state.current is None:
        return 0
    for x, y in cells_for(state.current):
        if 0 <= y < BOARD_H:
            state.board[y][x] = state.current.kind
    cleared = clear_lines(state)
    state.current = None
    return cleared


def clear_lines(state: GameState) -> int:
    kept = [row for row in state.board if any(cell is None for cell in row)]
    cleared = BOARD_H - len(kept)
    if cleared:
        state.board = [[None for _ in range(BOARD_W)] for _ in range(cleared)] + kept
        state.lines += cleared
        state.level = state.lines // 10 + 1
        state.score += LINE_SCORES[cleared] * state.level
        update_high_score(state)
    return cleared


def update_high_score(state: GameState) -> None:
    if state.score > state.high_score:
        state.high_score = state.score
        state.high_score_dirty = True
        state.new_high_score = True


def settle_current_piece(state: GameState, rng: random.Random) -> None:
    lock_piece(state)
    state.hold_used = False
    spawn_piece(state, rng)


def soft_drop(state: GameState) -> bool:
    if try_move(state, 0, 1):
        state.score += 1
        update_high_score(state)
        return True
    return False


def hard_drop_distance(state: GameState) -> int:
    if state.current is None:
        return 0
    distance = 0
    probe = Piece(state.current.kind, state.current.rotation, state.current.x, state.current.y)
    while can_place(state.board, Piece(probe.kind, probe.rotation, probe.x, probe.y + 1)):
        probe.y += 1
        distance += 1
    return distance


def hard_drop(state: GameState, rng: random.Random) -> int:
    if state.current is None:
        return 0
    distance = hard_drop_distance(state)
    state.current = Piece(state.current.kind, state.current.rotation, state.current.x, state.current.y + distance)
    state.score += distance * 2
    update_high_score(state)
    settle_current_piece(state, rng)
    return distance


def board_with_current(state: GameState) -> list[list[str | None]]:
    board = [row[:] for row in state.board]
    if state.current is not None:
        for x, y in cells_for(state.current):
            if 0 <= y < BOARD_H:
                board[y][x] = state.current.kind
    return board


def handle_input(stdscr, state: GameState, rng: random.Random) -> str | None:
    keys: list[int] = []
    while True:
        key = stdscr.getch()
        if key == -1:
            break
        keys.append(key)

    if any(key in QUIT_KEYS for key in keys):
        return "quit"
    if pixels.TOGGLE_KEY in keys:
        pixels.toggle()

    if not state.started:
        if any(key in START_KEYS for key in keys):
            start_game(state, rng)
        return None

    if state.is_dead:
        state.game_over_timer += 1
        if state.game_over_timer > 8 and any(key in START_KEYS for key in keys):
            start_game(state, rng)
        return None

    if any(key in PAUSE_KEYS for key in keys):
        state.is_paused = not state.is_paused
        return None

    if state.is_paused:
        return None

    down_pressed = any(key in SOFT_DROP_KEYS for key in keys)
    track_down_key(state, down_pressed)

    if any(key in HOLD_KEYS for key in keys):
        hold_piece(state, rng)
        if state.is_dead:
            return None
    shifted = False
    if any(key in MOVE_LEFT_KEYS for key in keys):
        shifted |= try_move(state, -1, 0)
    if any(key in MOVE_RIGHT_KEYS for key in keys):
        shifted |= try_move(state, 1, 0)
    if any(key in ROTATE_CW_KEYS for key in keys):
        shifted |= try_rotate(state, 1)
    if any(key in ROTATE_CCW_KEYS for key in keys):
        shifted |= try_rotate(state, -1)
    if shifted and state.lock_frames and state.lock_restarts < MAX_LOCK_RESTARTS:
        state.lock_frames = 0
        state.lock_restarts += 1
    if down_pressed and not state.down_blocked:
        soft_drop(state)
        state.drop_progress = 0.0
    if any(key in HARD_DROP_KEYS for key in keys):
        hard_drop(state, rng)
    return None


def track_down_key(state: GameState, pressed: bool) -> None:
    state.down_idle_frames += 1
    if state.down_idle_frames > state.down_gap_limit:
        state.down_held = False
        state.down_blocked = False
    if pressed:
        state.down_gap_limit = REPEAT_FRAMES if state.down_held else FIRST_REPEAT_FRAMES
        state.down_held = True
        state.down_idle_frames = 0


def update(state: GameState, rng: random.Random) -> None:
    if not state.started or state.is_dead or state.is_paused:
        return

    state.frame_count += 1
    state.drop_progress += gravity_for_level(state.level)
    while state.drop_progress >= 1.0:
        state.drop_progress -= 1.0
        if not try_move(state, 0, 1):
            state.drop_progress = 0.0

    if hard_drop_distance(state) == 0:
        state.lock_frames += 1
        if state.lock_frames >= LOCK_DELAY_FRAMES:
            settle_current_piece(state, rng)


def init_colors() -> bool:
    if not curses.has_colors():
        return False
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)
    curses.init_pair(2, curses.COLOR_YELLOW, -1)
    curses.init_pair(3, curses.COLOR_MAGENTA, -1)
    curses.init_pair(4, curses.COLOR_GREEN, -1)
    curses.init_pair(5, curses.COLOR_RED, -1)
    curses.init_pair(6, curses.COLOR_BLUE, -1)
    curses.init_pair(7, curses.COLOR_WHITE, -1)
    curses.init_pair(8, curses.COLOR_WHITE, -1)
    return True


def board_origin(height: int, width: int) -> tuple[int, int]:
    board_pixel_w = BOARD_W * 2 + 2
    board_pixel_h = BOARD_H + 2
    ox = (width - board_pixel_w) // 2
    oy = (height - board_pixel_h - 1) // 2
    return ox, oy


def render_title(stdscr, state: GameState, height: int, width: int, has_color: bool) -> None:
    title_attr = curses.color_pair(2) | curses.A_BOLD if has_color else curses.A_BOLD
    accent_attr = curses.color_pair(1) | curses.A_BOLD if has_color else curses.A_BOLD
    y = max(1, (height - 18) // 2)
    for line in TITLE_ART:
        safe_addstr(stdscr, y, max(0, (width - len(line)) // 2), line, title_attr)
        y += 1
    subtitle = "classic endless block stacking"
    safe_addstr(stdscr, y + 1, max(0, (width - len(subtitle)) // 2), subtitle, curses.A_DIM)
    hi = f"High Score: {state.high_score}"
    safe_addstr(stdscr, y + 3, max(0, (width - len(hi)) // 2), hi, accent_attr)
    hint = "Hold, ghost, three next pieces, standard wall kicks"
    safe_addstr(stdscr, y + 5, max(0, (width - len(hint)) // 2), hint, curses.A_DIM)
    start = "Press SPACE or ENTER to play"
    if (state.frame_count // 10) % 2 == 0:
        safe_addstr(stdscr, y + 8, max(0, (width - len(start)) // 2), start, curses.A_BOLD)
    safe_addstr(stdscr, height - 3, (width - len(GRAPHICS_HINT)) // 2, GRAPHICS_HINT, curses.A_DIM)
    safe_addstr(stdscr, height - 2, (width - len(CONTROLS)) // 2, CONTROLS, curses.A_DIM)


def render_board(stdscr, state: GameState, height: int, width: int, has_color: bool) -> None:
    ox, oy = board_origin(height, width)
    border_attr = curses.color_pair(8) if has_color else curses.A_DIM
    board = board_with_current(state)

    safe_addstr(stdscr, oy, ox, "╔" + "═" * (BOARD_W * 2) + "╗", border_attr)
    for row in range(BOARD_H):
        safe_addstr(stdscr, oy + 1 + row, ox, "║", border_attr)
        safe_addstr(stdscr, oy + 1 + row, ox + BOARD_W * 2 + 1, "║", border_attr)
    safe_addstr(stdscr, oy + BOARD_H + 1, ox, "╚" + "═" * (BOARD_W * 2) + "╝", border_attr)

    if state.current is not None and not state.is_dead:
        distance = hard_drop_distance(state)
        ghost_attr = curses.color_pair(PIECE_COLORS[state.current.kind]) if has_color else 0
        for x, y in cells_for(state.current):
            if y + distance >= 0 and board[y + distance][x] is None:
                safe_addstr(stdscr, oy + 1 + y + distance, ox + 1 + x * 2, "░░", ghost_attr)

    for row, line in enumerate(board):
        for col, cell in enumerate(line):
            if cell is None:
                continue
            attr = curses.color_pair(PIECE_COLORS[cell]) | curses.A_BOLD if has_color else curses.A_BOLD
            safe_addstr(stdscr, oy + 1 + row, ox + 1 + col * 2, "██", attr)

    stats_x = ox - 18
    next_x = ox + BOARD_W * 2 + 5
    header_attr = curses.color_pair(1) | curses.A_BOLD if has_color else curses.A_BOLD
    value_attr = curses.color_pair(4) | curses.A_BOLD if has_color else curses.A_BOLD
    safe_addstr(stdscr, oy + 1, stats_x, "Hold (used)" if state.hold_used else "Hold", value_attr)
    if state.held_kind is not None:
        render_preview(stdscr, state.held_kind, oy + 3, stats_x, has_color)
    safe_addstr(stdscr, oy + 8, stats_x, f"Score  {state.score}", header_attr)
    safe_addstr(stdscr, oy + 10, stats_x, f"Lines  {state.lines}", header_attr)
    safe_addstr(stdscr, oy + 12, stats_x, f"Level  {state.level}", header_attr)
    safe_addstr(stdscr, oy + 14, stats_x, f"HI     {state.high_score}", header_attr)
    safe_addstr(stdscr, oy + 1, next_x, "Next", value_attr)
    for index, kind in enumerate(next_kinds(state)):
        render_preview(stdscr, kind, oy + 3 + index * PREVIEW_STRIDE, next_x, has_color)
    safe_addstr(stdscr, oy + BOARD_H + 3, (width - len(CONTROLS)) // 2, CONTROLS, curses.A_DIM)


def render_preview(stdscr, kind: str, y: int, x: int, has_color: bool) -> None:
    cells = TETROMINOES[kind][0]
    min_x = min(cell_x for cell_x, _ in cells)
    min_y = min(cell_y for _, cell_y in cells)
    attr = curses.color_pair(PIECE_COLORS[kind]) | curses.A_BOLD if has_color else curses.A_BOLD
    for cell_x, cell_y in cells:
        draw_x = x + (cell_x - min_x) * 2
        draw_y = y + (cell_y - min_y)
        safe_addstr(stdscr, draw_y, draw_x, "██", attr)
    safe_addstr(stdscr, y + 2, x, PIECE_NAMES[kind], curses.A_DIM)


def render_overlay(stdscr, title: str, hint: str, has_color: bool) -> None:
    height, width = stdscr.getmaxyx()
    ox, oy = board_origin(height, width)
    attr = curses.color_pair(2) | curses.A_BOLD if has_color else curses.A_BOLD
    for offset, text, text_attr in ((0, title, attr), (1, "", 0), (2, hint, curses.A_DIM)):
        safe_addstr(stdscr, oy + BOARD_H // 2 + offset, ox + 1, text.center(BOARD_W * 2), text_attr)


@lru_cache(maxsize=64)
def _block(kind: str, cell: int, ghost: bool = False) -> pixels.Sprite:
    """Draw one bevelled square, or the outline that marks where it will land."""
    color = rgb(PIXEL_COLORS[kind])
    light, dark = pixels.mix(color, pixels.WHITE, 0.55), pixels.mix(color, pixels.BLACK, 0.4)
    block = pixels.Art(cell, cell)
    if ghost:
        block.rect(0, 0, cell, cell, dark)
        block.rect(1, 1, cell - 2, cell - 2, rgb("080808"))
        return block.bake()
    block.rect(0, 0, cell, cell, dark)
    block.rect(0, 0, cell - 1, cell - 1, color)
    block.rect(0, 0, cell if cell > 2 else 1, 1, light)
    if cell > 3:
        block.rect(0, 1, 1, cell - 2, pixels.mix(color, pixels.WHITE, 0.3))
    return block.bake()


def _backdrop(width: int, height: int) -> pixels.Frame:
    frame = pixels.Frame(width, height, rgb("121212"))
    for y in range(0, frame.height, 6):
        for x in range(y // 6 % 2 * 6, width, 12):
            frame.rect(x, y, 6, 6, pixels.INK)
    return frame


def _title_frame(state: GameState, width: int, height: int) -> pixels.Frame:
    frame = _backdrop(width, height)
    cell = 4
    for index in range(width // 9):
        kind = "IOTSZJL"[index * 5 % 7]
        fall = (state.frame_count // (1 + index % 3) + index * 23) % (frame.height + 24) - 16
        for x, y in TETROMINOES[kind][index % 4]:
            frame.stamp(_block(kind, cell), index * 9 + x * cell, fall + y * cell)
    colors = [rgb(PIXEL_COLORS[kind]) for kind in "ZLOSIT"]
    lines = [(line, colors[index % 6]) for index, line in enumerate(TITLE_ART)]
    lines += [("", pixels.WHITE), (f"High score {state.high_score}", rgb("ffd700"))]
    lines += [("Press SPACE or ENTER to play" if state.frame_count // 10 % 2 == 0 else "", pixels.WHITE)]
    frame.panel(lines, rgb("8787af"))
    frame.center(height - 2, GRAPHICS_HINT, rgb("a8a8a8"), rgb("121212"))
    frame.center(height - 1, CONTROLS, rgb("a8a8a8"), rgb("121212"))
    return frame


def _draw_piece(frame: pixels.Frame, kind: str, x: int, y: int, cell: int) -> None:
    cells = TETROMINOES[kind][0]
    left, top = min(cx for cx, _ in cells), min(cy for _, cy in cells)
    for cx, cy in cells:
        frame.stamp(_block(kind, cell), x + (cx - left) * cell, y + (cy - top) * cell)


def _game_frame(state: GameState, width: int, height: int) -> pixels.Frame:
    frame = _backdrop(width, height)
    cell = max(2, min(5, (frame.height - 6) // BOARD_H, (width - 44) // BOARD_W))
    left = (width - BOARD_W * cell) // 2
    top = max(1, (frame.height - 2 - BOARD_H * cell) // 2)
    top += 1 - top % 2
    well = rgb("080808")
    frame.rect(left - 2, top - 1, BOARD_W * cell + 4, BOARD_H * cell + 2, rgb("8787af"))
    for row in range(BOARD_H):
        for column in range(BOARD_W):
            frame.rect(left + column * cell, top + row * cell, cell, cell, well if (row + column) % 2 else rgb("121212"))

    board = board_with_current(state)
    if state.current is not None and not state.is_dead:
        distance = hard_drop_distance(state)
        for x, y in cells_for(state.current):
            if y + distance >= 0 and board[y + distance][x] is None:
                frame.stamp(_block(state.current.kind, cell, ghost=True), left + x * cell, top + (y + distance) * cell)
    for row, line in enumerate(board):
        for column, kind in enumerate(line):
            if kind is not None:
                frame.stamp(_block(kind, cell), left + column * cell, top + row * cell)

    panel = max(12, 4 * cell + 4)
    line = (top + 1) // 2
    hold_x, next_x = left - panel - 5, left + BOARD_W * cell + 5
    slot = 2 * cell + 2 + (2 * cell) % 2
    for x, label, kinds in (
        (hold_x, "HOLD (used)" if state.hold_used else "HOLD", [state.held_kind]),
        (next_x, "NEXT", next_kinds(state)),
    ):
        frame.text(x, line, label, pixels.WHITE)
        box_y, box_h = line * 2 + 2, slot * len(kinds) + 2
        frame.rect(x, box_y, panel, box_h, rgb("5f5f87"))
        frame.rect(x + 1, box_y + 1, panel - 2, box_h - 2, well)
        for index, kind in enumerate(kinds):
            if kind is not None:
                _draw_piece(frame, kind, x + 2, box_y + 2 + index * slot, cell)
    stats = line + slot // 2 + 4
    gap = 3 if height >= 34 else 2
    for index, (label, value) in enumerate((("SCORE", state.score), ("LINES", state.lines), ("LEVEL", state.level), ("BEST", state.high_score))):
        frame.text(hold_x, stats + index * gap, label, rgb("8787af"))
        if gap == 3:
            frame.text(hold_x, stats + 1 + index * gap, str(value), rgb("ffd75f"))
        else:
            frame.text(hold_x + 6, stats + index * gap, str(value), rgb("ffd75f"))
    frame.center(height - 1, CONTROLS, rgb("8a8a8a"), rgb("121212"))
    if state.is_paused:
        frame.panel([("P A U S E D", rgb("ffd700")), ("Press P to resume", rgb("bcbcbc"))])
    elif state.is_dead:
        frame.panel([("G A M E   O V E R", rgb("ff5f5f")), (f"Score {state.score}", pixels.WHITE), ("Press SPACE to retry", rgb("bcbcbc"))])
    return frame


def render(stdscr, state: GameState, has_color: bool) -> None:
    stdscr.erase()
    height, width = stdscr.getmaxyx()
    if height < MIN_HEIGHT or width < MIN_WIDTH:
        msg = f"Terminal too small ({width}x{height}). Need {MIN_WIDTH}x{MIN_HEIGHT}."
        safe_addstr(stdscr, height // 2, max(0, (width - len(msg)) // 2), msg, curses.A_BOLD)
        stdscr.refresh()
        return
    if pixels.active():
        draw = _game_frame if state.started else _title_frame
        draw(state, width, height).show(stdscr)
        return

    if not state.started:
        render_title(stdscr, state, height, width, has_color)
    else:
        render_board(stdscr, state, height, width, has_color)
        if state.is_paused:
            render_overlay(stdscr, "P A U S E D", "Press P to resume", has_color)
        elif state.is_dead:
            render_overlay(stdscr, "G A M E   O V E R", "Press SPACE to retry", has_color)

    stdscr.refresh()


def persist_high_score(state: GameState) -> None:
    if not state.high_score_dirty:
        return
    try:
        save_high_score(state.high_score)
    except OSError:
        return
    state.high_score_dirty = False


def main(stdscr) -> None:
    prepare_screen()
    stdscr.keypad(True)
    stdscr.nodelay(True)
    stdscr.timeout(0)
    has_color = init_colors()
    pixels.start(has_color)

    state = GameState(high_score=load_high_score(), board=empty_board())
    rng = random.Random()
    fill_queue(state, rng)
    state.next_kind = pop_next_kind(state, rng)

    try:
        while state.running:
            frame_start = time.monotonic()
            if not state.started:
                state.frame_count += 1
            action = handle_input(stdscr, state, rng)
            if action == "quit":
                break
            height, width = stdscr.getmaxyx()
            if (height < MIN_HEIGHT or width < MIN_WIDTH) and state.started and not state.is_dead:
                state.is_paused = True
            update(state, rng)
            if state.is_dead:
                persist_high_score(state)
            render(stdscr, state, has_color)
            elapsed = time.monotonic() - frame_start
            sleep_ms = max(1, int((FRAME_TIME - elapsed) * 1000))
            curses.napms(sleep_ms)
    finally:
        persist_high_score(state)


def exit_on_hangup(*_) -> None:
    # The kernel and the shell each send one; a second must not cut off the save.
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    sys.exit(129)


def run() -> None:
    # A closed window sends SIGHUP, whose default action skips main's finally.
    signal.signal(signal.SIGHUP, exit_on_hangup)
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
