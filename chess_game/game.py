"""Terminal chess cabinet with a built-in rule-based engine."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
import curses
from dataclasses import dataclass, field
import random
import time

from terminal_arcade import pixels
from terminal_arcade.pixels import rgb
from terminal_arcade.ui import prepare_screen, safe_addstr

from . import art
from .core import (
    DIFFICULTIES,
    Position,
    SearchContext,
    apply_move,
    game_outcome,
    generate_legal_moves,
    legal_move_from_text,
    search_best_move,
    square_name,
    undo_move,
)
from .storage import load_stats, save_stats


MIN_WIDTH = 80
MIN_HEIGHT = 24
LARGE_WIDTH = 108
LARGE_HEIGHT = 48
SQUARE_W = 12
SQUARE_H = 5
COMPACT_SQUARE_W = 5
COMPACT_SQUARE_H = 2
SPRITE_W = 10
ENGINE_THINK_DELAY = 0.75
ENGINE_POOL = ThreadPoolExecutor(max_workers=1)
LOG_PANEL_W = 28
# Glyphs for boards too small for pixel pieces. U+FE0E stops emoji rendering.
GLYPHS = {"K": "♚", "Q": "♛", "R": "♜", "B": "♝", "N": "♞", "P": "♟"}
TITLE_CONTROLS = "Left/Right or 1/2/3 level   Enter start   Tab graphics   Q quit"
TITLE_ART = [
    "  ██████╗██╗  ██╗███████╗███████╗███████╗",
    " ██╔════╝██║  ██║██╔════╝██╔════╝██╔════╝",
    " ██║     ███████║█████╗  ███████╗███████╗",
    " ██║     ██╔══██║██╔══╝  ╚════██║╚════██║",
    " ╚██████╗██║  ██║███████╗███████║███████║",
    "  ╚═════╝╚═╝  ╚═╝╚══════╝╚══════╝╚══════╝",
]
LIGHT_FILL = "░"
DARK_FILL = "▒"
PIECE_SPRITES = {
    "P": (
        "    XX    ",
        "   XXXX   ",
        "    XX    ",
        "   XXXX   ",
        " XXXXXXXX ",
    ),
    "N": (
        "  XXXX    ",
        " XXXXXXX  ",
        "XX  XXXX  ",
        "    XXX   ",
        " XXXXXXXX ",
    ),
    "B": (
        "    XX    ",
        "   XXXX   ",
        "  XX  XX  ",
        "   XXXX   ",
        " XXXXXXXX ",
    ),
    "R": (
        "XX XXXX XX",
        "XXXXXXXXXX",
        "  XXXXXX  ",
        "  XXXXXX  ",
        "XXXXXXXXXX",
    ),
    "Q": (
        "XX  XX  XX",
        " XXXXXXXX ",
        " XXXXXX X ",
        "  XXXXXX  ",
        "XXXXXXXXXX",
    ),
    "K": (
        "   XXXX   ",
        "XX  XX  XX",
        " XXXXXXXX ",
        "   XXXX   ",
        "XXXXXXXXXX",
    ),
}


@dataclass
class GameState:
    position: Position = field(default_factory=Position)
    difficulty_key: str = "medium"
    stats: dict[str, object] = field(default_factory=load_stats)
    screen: str = "title"
    input_buffer: str = ""
    message: str = ""
    result_text: str = ""
    running: bool = True
    stats_recorded: bool = False
    engine_rng: random.Random = field(default_factory=lambda: random.Random(7))
    human_color: bool = True
    last_move_time: float = 0.0
    cursor_row: int = 6
    cursor_col: int = 4
    selected_square: tuple[int, int] | None = None
    move_log: list[str] = field(default_factory=list)
    engine_move_due_at: float | None = None
    engine_search: Future | None = None
    engine_context: SearchContext | None = None

    @property
    def thinking(self) -> bool:
        return self.engine_move_due_at is not None


def append_log(state: GameState, text: str) -> None:
    state.move_log.append(text)
    state.move_log = state.move_log[-12:]


def init_colors() -> bool:
    if not curses.has_colors():
        return False
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)
    curses.init_pair(2, curses.COLOR_YELLOW, -1)
    curses.init_pair(3, curses.COLOR_GREEN, -1)
    curses.init_pair(4, curses.COLOR_WHITE, -1)
    curses.init_pair(5, curses.COLOR_MAGENTA, -1)
    curses.init_pair(6, curses.COLOR_RED, -1)
    curses.init_pair(7, curses.COLOR_WHITE, -1)
    curses.init_pair(8, curses.COLOR_BLUE, -1)
    return True


def outcome_text(state: GameState) -> str:
    outcome = game_outcome(state.position)
    if outcome is None:
        return ""
    winner, reason = outcome
    if winner == "white":
        return f"White wins. {reason}."
    if winner == "black":
        return f"Black wins. {reason}."
    return reason


def cancel_engine_turn(state: GameState) -> None:
    """Forget the pending reply and stop a search that is still running."""
    if state.engine_context is not None:
        # An expired deadline makes the worker give up at its next node.
        state.engine_context.deadline = 0.0
    state.engine_context = None
    state.engine_search = None
    state.engine_move_due_at = None


def apply_outcome(state: GameState, winner: str, reason: str) -> None:
    cancel_engine_turn(state)
    state.screen = "gameover"
    state.result_text = f"{reason}."
    append_log(state, state.result_text)
    record_result(state, winner)


def record_result(state: GameState, winner: str) -> None:
    if state.stats_recorded:
        return
    bucket = "draws"
    if winner == "black":
        bucket = "losses"
    elif winner == "white":
        bucket = "wins"
    stats_bucket = state.stats[bucket]
    stats_bucket[state.difficulty_key] = int(stats_bucket[state.difficulty_key]) + 1
    state.stats["last_difficulty"] = state.difficulty_key
    save_stats(state.stats)
    state.stats_recorded = True


def start_new_game(state: GameState) -> None:
    state.position = Position()
    state.screen = "playing"
    state.input_buffer = ""
    state.message = "Move the cursor, select a piece, then choose a destination."
    state.result_text = ""
    cancel_engine_turn(state)
    state.stats_recorded = False
    state.last_move_time = time.perf_counter()
    state.cursor_row = 6
    state.cursor_col = 4
    state.selected_square = None
    state.move_log = [f"New game: {DIFFICULTIES[state.difficulty_key].label}"]
    state.stats["last_difficulty"] = state.difficulty_key
    save_stats(state.stats)


def cycle_difficulty(state: GameState, step: int) -> None:
    keys = list(DIFFICULTIES)
    index = keys.index(state.difficulty_key)
    state.difficulty_key = keys[(index + step) % len(keys)]
    state.message = f"Difficulty set to {DIFFICULTIES[state.difficulty_key].label}."


def square_fill(row: int, col: int) -> str:
    return LIGHT_FILL if (row + col) % 2 == 0 else DARK_FILL


def piece_sprite(piece: str) -> tuple[str, ...]:
    if piece == ".":
        return tuple(" " * SPRITE_W for _ in range(SQUARE_H))
    fill = "█" if piece.isupper() else "▓"
    return tuple(line.replace("X", fill) for line in PIECE_SPRITES[piece.upper()])


def legal_destinations_for_selection(state: GameState) -> set[tuple[int, int]]:
    if state.selected_square is None:
        return set()
    from_row, from_col = state.selected_square
    return {
        (move.to_row, move.to_col)
        for move in generate_legal_moves(state.position)
        if move.from_row == from_row and move.from_col == from_col
    }


def build_selected_move_text(state: GameState, to_row: int, to_col: int) -> str | None:
    if state.selected_square is None:
        return None
    from_row, from_col = state.selected_square
    text = square_name(from_row, from_col) + square_name(to_row, to_col)
    piece = state.position.board[from_row][from_col]
    if piece.upper() == "P" and to_row in {0, 7}:
        text += "q"
    return text


def move_cursor(state: GameState, drow: int, dcol: int) -> None:
    state.cursor_row = (state.cursor_row + drow) % 8
    state.cursor_col = (state.cursor_col + dcol) % 8


def clear_selection(state: GameState, message: str | None = None) -> None:
    state.selected_square = None
    if message is not None:
        state.message = message


def select_or_play_cursor_square(state: GameState) -> None:
    if state.screen == "gameover":
        start_new_game(state)
        return
    if not state.position.white_to_move:
        state.message = "Wait for the engine to move."
        return

    piece = state.position.board[state.cursor_row][state.cursor_col]
    if state.selected_square is None:
        if piece == "." or not piece.isupper():
            state.message = "Select one of your white pieces first."
            return
        state.selected_square = (state.cursor_row, state.cursor_col)
        state.message = f"Selected {square_name(*state.selected_square)}. Choose a destination."
        return

    if state.selected_square == (state.cursor_row, state.cursor_col):
        clear_selection(state, "Selection cleared.")
        return
    if piece != "." and piece.isupper():
        state.selected_square = (state.cursor_row, state.cursor_col)
        state.message = f"Selected {square_name(*state.selected_square)}. Choose a destination."
        return

    move_text = build_selected_move_text(state, state.cursor_row, state.cursor_col)
    if move_text is None:
        state.message = "No source square selected."
        return
    clear_selection(state)
    process_command(state, move_text)


def render_small_terminal(stdscr, height: int, width: int) -> None:
    stdscr.erase()
    msg = f"Terminal too small ({width}x{height}). Need {MIN_WIDTH}x{MIN_HEIGHT}."
    hint = "Resize to play chess. Press Q or Esc to quit."
    safe_addstr(stdscr, height // 2 - 1, max(0, (width - len(msg)) // 2), msg, curses.A_BOLD)
    safe_addstr(stdscr, height // 2 + 1, max(0, (width - len(hint)) // 2), hint, curses.A_DIM)
    stdscr.refresh()


def render_title(stdscr, state: GameState, has_color: bool) -> None:
    stdscr.erase()
    height, width = stdscr.getmaxyx()
    if pixels.active():
        _title_frame(state, width, height).show(stdscr)
        return
    title_attr = curses.color_pair(2) | curses.A_BOLD if has_color else curses.A_BOLD
    accent_attr = curses.color_pair(1) | curses.A_BOLD if has_color else curses.A_BOLD
    hint_attr = curses.color_pair(5) | curses.A_BOLD if has_color else curses.A_BOLD
    y = 1
    for line in TITLE_ART:
        safe_addstr(stdscr, y, max(0, (width - len(line)) // 2), line, title_attr)
        y += 1

    description = "Play White against the built-in engine."
    safe_addstr(stdscr, y + 1, max(0, (width - len(description)) // 2), description, hint_attr)

    difficulty = DIFFICULTIES[state.difficulty_key]
    label = f"Difficulty: {difficulty.label}"
    safe_addstr(stdscr, y + 5, max(0, (width - len(label)) // 2), label, accent_attr)
    safe_addstr(stdscr, y + 7, max(0, (width - 48) // 2), "Easy: lighter search and some randomness", curses.A_DIM)
    safe_addstr(stdscr, y + 8, max(0, (width - 43) // 2), "Medium: deeper, cleaner tactical replies", curses.A_DIM)
    safe_addstr(stdscr, y + 9, max(0, (width - 46) // 2), "Hard: the deepest search budget in the cabinet", curses.A_DIM)

    stats = (
        f"W {state.stats['wins'][state.difficulty_key]}  "
        f"L {state.stats['losses'][state.difficulty_key]}  "
        f"D {state.stats['draws'][state.difficulty_key]}"
    )
    safe_addstr(stdscr, y + 12, max(0, (width - len(stats)) // 2), stats, accent_attr)

    footer = TITLE_CONTROLS
    safe_addstr(stdscr, height - 2, max(0, (width - len(footer)) // 2), footer, curses.A_DIM)
    if state.message:
        safe_addstr(stdscr, height - 4, max(0, (width - len(state.message)) // 2), state.message, accent_attr)
    stdscr.refresh()


def draw_compact_square(
    stdscr,
    y: int,
    x: int,
    fill: str,
    piece: str,
    attr: int,
    piece_attr: int,
    *,
    cursor: bool,
    selected: bool,
    target: bool,
    last_move: bool,
) -> None:
    """Draw one square so that every state is also readable without colour."""
    top = "<>" if selected else "[]" if cursor else fill * 2
    bottom = "[]" if cursor else "<>" if selected else fill * 2
    middle = f" {piece} " if piece != "." else fill * 3
    base = "▁" if last_move else fill
    safe_addstr(stdscr, y, x, top[0] + middle + top[1], attr)
    safe_addstr(stdscr, y + 1, x, bottom[0] + base + ("◆" if target else base) + base + bottom[1], attr)
    if piece != ".":
        safe_addstr(stdscr, y, x + 1, middle, piece_attr)


def hud_text(state: GameState) -> str:
    side = "White" if state.position.white_to_move else "Black"
    last_move = state.position.history[-1].move.uci if state.position.history else "--"
    from_square = square_name(*state.selected_square) if state.selected_square else "--"
    return (
        f"CHESS  Turn {side}  Level {DIFFICULTIES[state.difficulty_key].label}  "
        f"Last {last_move}  Cursor {square_name(state.cursor_row, state.cursor_col)}  From {from_square}"
    )


def state_text(state: GameState) -> str:
    position = state.position
    turn = "Engine thinking..." if state.thinking else "Your move" if position.white_to_move else "Engine to move"
    legal_count = len(generate_legal_moves(position))
    return f"Legal {legal_count}  Fullmove {position.fullmove_number}  Halfmove {position.halfmove_clock}  {turn}"


def controls_text(state: GameState, wide: bool) -> str:
    if state.screen == "gameover":
        return "Enter starts a new game. Esc quits."
    if state.input_buffer:
        return f"> {state.input_buffer}   Enter play   Backspace delete   Esc quit"
    if wide:
        return "Arrows move   Space/Enter select   X/Backspace cancel   type e2e4, undo, new or resign   Q/Esc quit"
    return "Arrows+Space or type e2e4   X cancel   undo, new, resign   Q/Esc quit"


def _title_frame(state: GameState, width: int, height: int) -> pixels.Frame:
    frame = pixels.Frame(width, height, pixels.INK)
    for y in range(0, frame.height, 10):
        for x in range(0, width, 12):
            light = (x // 12 + y // 10) % 2 == 0
            frame.rect(x, y, 12, 10, rgb("ffd7af") if light else rgb("af875f"))
    order = "rnbqkbnr"
    for column in range(width // 12):
        frame.stamp(art.piece(order[column % 8], False), column * 12, 0)
        frame.stamp(art.piece(order[column % 8].upper(), False), column * 12, (frame.height - 12) // 10 * 10)
    level = DIFFICULTIES[state.difficulty_key]
    wins, losses, draws = (state.stats[key][state.difficulty_key] for key in ("wins", "losses", "draws"))
    lines = [(line, rgb("ffd787")) for line in TITLE_ART]
    lines += [
        ("", pixels.WHITE),
        ("Play White against the built-in engine", rgb("bcbcbc")),
        (f"\u2190  {level.label}  \u2192", rgb("ffd700")),
        (f"Won {wins}   Lost {losses}   Drawn {draws}", rgb("87d7af")),
    ]
    frame.panel(lines, rgb("5f3a00"))
    frame.center(height - 1, TITLE_CONTROLS, rgb("bcbcbc"), pixels.INK)
    return frame


def _pixel_square(width: int, height: int) -> tuple[int, int]:
    """Return the largest square, in pixels, that the window has room for."""
    for square in ((12, 10), (10, 8), (6, 4)):
        if height * 2 >= square[1] * 8 + 14 and width >= square[0] * 8 + 8:
            return square
    return 6, 4


def _board_frame(state: GameState, width: int, height: int) -> pixels.Frame:
    frame = pixels.Frame(width, height, rgb("121212"))
    square_w, square_h = _pixel_square(width, height)
    board_w, board_h = square_w * 8, square_h * 8
    # The rank labels need 5 columns on the left and the log a gap of 4.
    room = width - board_w - 9
    show_log = room >= 20
    log_w = min(LOG_PANEL_W, room)
    left = 5 + (room - log_w) // 2 if show_log else (width - board_w) // 2
    top = max(4, (height - board_h // 2 - 4) // 2 * 2)
    frame.rect(left - 2, top - 2, board_w + 4, board_h + 4, rgb("5f3a00"))
    frame.rect(left - 1, top - 1, board_w + 2, board_h + 2, rgb("af875f"))

    last = state.position.history[-1].move if state.position.history else None
    moved = {(last.from_row, last.from_col), (last.to_row, last.to_col)} if last else set()
    targets = legal_destinations_for_selection(state)
    cursor = (state.cursor_row, state.cursor_col)
    for row in range(8):
        for column in range(8):
            spot, light = (row, column), (row + column) % 2 == 0
            x, y = left + column * square_w, top + row * square_h
            color = rgb("ffd7af") if light else rgb("af875f")
            if spot == state.selected_square:
                color = rgb("5fafff")
            elif spot in moved:
                color = rgb("d7d75f") if light else rgb("afaf00")
            piece = state.position.board[row][column]
            small = square_h == 4
            if small and spot in targets:
                color = rgb("87d787") if light else rgb("5faf5f")
            frame.rect(x, y, square_w, square_h, color)
            if spot == cursor and not small:
                for edge in ((x, y, square_w, 1), (x, y + square_h - 1, square_w, 1), (x, y, 1, square_h), (x + square_w - 1, y, 1, square_h)):
                    frame.rect(*edge, rgb("ff5f00"))
            if small:
                if spot == cursor:
                    frame.rect(x, y, 1, square_h, rgb("ff5f00"))
                    frame.rect(x + square_w - 1, y, 1, square_h, rgb("ff5f00"))
                if piece != ".":
                    tile, ink = (pixels.WHITE, pixels.BLACK) if piece.isupper() else (rgb("262626"), pixels.WHITE)
                    frame.rect(x + 1, y, 4, 4, tile)
                    frame.text(x + 2, y // 2, GLYPHS[piece.upper()] + "\ufe0e", ink)
                    frame.text(x + 2, y // 2 + 1, piece.upper(), ink)
                continue
            if piece != ".":
                sprite = art.piece(piece, square_h == 8)
                frame.stamp(sprite, x + (square_w - sprite.width) // 2, y + (square_h - sprite.height) // 2)
            if spot in targets:
                middle_x, middle_y = x + square_w // 2 - 1, y + square_h // 2 - 1
                frame.rect(middle_x - 1, middle_y, 4, 2, rgb("008700"))
                frame.rect(middle_x, middle_y - 1, 2, 4, rgb("008700"))

    label = rgb("d7af87")
    for index in range(8):
        middle = left + index * square_w + square_w // 2 - (square_w == 6)
        frame.text(middle, (top + board_h) // 2 + 1, "ABCDEFGH"[index], label)
        frame.text(left - 4, (top + index * square_h + square_h // 2) // 2, str(8 - index), label)
    if show_log:
        log_x = left + board_w + 4
        frame.text(log_x, top // 2, "Move log", rgb("ffd700"))
        for offset, entry in enumerate(state.move_log):
            newest = offset == len(state.move_log) - 1
            frame.text(log_x, top // 2 + 2 + offset, entry[:log_w], pixels.WHITE if newest else rgb("8a8a8a"))

    status = state.result_text if state.screen == "gameover" else state.message
    if state.thinking and state.screen != "gameover":
        status = "Engine is thinking" + "." * (int(time.perf_counter() * 3) % 4)
    trouble = state.screen == "gameover" or "Illegal" in status or "Unknown" in status
    frame.center(0, status, rgb("ff5f5f") if trouble else rgb("ffd700"))
    frame.center(height - 3, state_text(state), rgb("87d7af"))
    frame.center(height - 2, hud_text(state), rgb("bcbcbc"))
    controls = controls_text(state, wide=width >= 108)
    frame.center(height - 1, controls, rgb("5fffff") if state.input_buffer else rgb("8a8a8a"))
    return frame


def render_board(stdscr, state: GameState, has_color: bool) -> None:
    stdscr.erase()
    height, width = stdscr.getmaxyx()
    if pixels.active():
        _board_frame(state, width, height).show(stdscr)
        return
    large = width >= LARGE_WIDTH and height >= LARGE_HEIGHT
    square_w, square_h = (SQUARE_W, SQUARE_H) if large else (COMPACT_SQUARE_W, COMPACT_SQUARE_H)
    accent_attr = curses.color_pair(1) | curses.A_BOLD if has_color else curses.A_BOLD
    success_attr = curses.color_pair(3) | curses.A_BOLD if has_color else curses.A_BOLD
    danger_attr = curses.color_pair(6) | curses.A_BOLD if has_color else curses.A_BOLD
    box_attr = curses.A_DIM
    cursor_attr = curses.color_pair(2) | curses.A_REVERSE | curses.A_BOLD if has_color else curses.A_REVERSE
    selected_attr = curses.color_pair(5) | curses.A_REVERSE | curses.A_BOLD if has_color else (curses.A_REVERSE | curses.A_BOLD)
    target_attr = curses.color_pair(3) | curses.A_BOLD if has_color else curses.A_BOLD
    white_piece_attr = curses.color_pair(7) | curses.A_BOLD if has_color else curses.A_BOLD
    black_piece_attr = curses.color_pair(8) | curses.A_BOLD if has_color else curses.A_BOLD

    board_w = 8 * square_w
    board_h = 8 * square_h
    show_log = width >= 138 or not large
    total_w = 3 + board_w + 3 + (LOG_PANEL_W + 3 if show_log else 0)
    origin_x = max(1, (width - total_w) // 2)
    board_x = origin_x + 3
    board_y = 4 if large else 3
    file_label_y = board_y - 1
    destinations = legal_destinations_for_selection(state)
    last = state.position.history[-1].move if state.position.history else None
    last_squares = {(last.from_row, last.from_col), (last.to_row, last.to_col)} if last else set()
    hud = hud_text(state)
    safe_addstr(stdscr, 1, max(1, (width - len(hud)) // 2), hud, accent_attr)

    for col, file_name in enumerate("A B C D E F G H".split()):
        safe_addstr(stdscr, file_label_y, board_x + col * square_w + square_w // 2, file_name, accent_attr)
    for row in range(8):
        rank_label = str(8 - row)
        square_y = board_y + row * square_h
        rank_y = square_y + (SQUARE_H // 2 if large else 0)
        safe_addstr(stdscr, rank_y, origin_x, rank_label, accent_attr)
        for col in range(8):
            square_x = board_x + col * square_w
            attr = box_attr
            if state.selected_square == (row, col):
                attr = selected_attr
            elif (state.cursor_row, state.cursor_col) == (row, col):
                attr = cursor_attr
            elif (row, col) in destinations:
                attr = target_attr

            piece = state.position.board[row][col]
            if not large:
                draw_compact_square(
                    stdscr,
                    square_y,
                    square_x,
                    square_fill(row, col),
                    piece,
                    attr,
                    curses.A_REVERSE | curses.A_BOLD if piece.isupper() else accent_attr,
                    cursor=(state.cursor_row, state.cursor_col) == (row, col),
                    selected=state.selected_square == (row, col),
                    target=(row, col) in destinations,
                    last_move=(row, col) in last_squares,
                )
                continue

            for line in range(SQUARE_H):
                safe_addstr(stdscr, square_y + line, square_x, square_fill(row, col) * SQUARE_W, attr)

            if piece != ".":
                piece_attr = white_piece_attr if piece.isupper() else black_piece_attr
                if attr in (cursor_attr, selected_attr):
                    piece_attr = attr
                for line, sprite_line in enumerate(piece_sprite(piece)):
                    sprite_x = square_x + (SQUARE_W - SPRITE_W) // 2
                    safe_addstr(stdscr, square_y + line, sprite_x, sprite_line, piece_attr)
            elif (row, col) in destinations:
                safe_addstr(stdscr, square_y + 2, square_x + SQUARE_W // 2, "◆", target_attr)
        safe_addstr(stdscr, rank_y, board_x + board_w + 2, rank_label, accent_attr)
    for col, file_name in enumerate("A B C D E F G H".split()):
        safe_addstr(stdscr, board_y + board_h, board_x + col * square_w + square_w // 2, file_name, accent_attr)

    if show_log:
        log_x = board_x + board_w + 5
        safe_addstr(stdscr, board_y, log_x, "Move log", accent_attr)
        for offset, entry in enumerate(state.move_log[-18:]):
            safe_addstr(stdscr, board_y + 2 + offset, log_x, entry[:LOG_PANEL_W], curses.A_DIM)

    bottom_y = board_y + board_h + 2
    state_line = state_text(state)
    state_attr = danger_attr if state.thinking else success_attr
    if state.screen == "gameover":
        state_line, state_attr = state.result_text, danger_attr
    safe_addstr(stdscr, bottom_y, max(1, (width - len(state_line)) // 2), state_line, state_attr)

    controls_attr = curses.A_DIM
    controls = controls_text(state, wide=large)
    if state.input_buffer and state.screen != "gameover":
        controls_attr = accent_attr
    safe_addstr(stdscr, bottom_y + 1, max(1, (width - len(controls)) // 2), controls, controls_attr)

    message_attr = danger_attr if "Illegal" in state.message or "Unknown" in state.message else success_attr
    if state.message:
        safe_addstr(stdscr, bottom_y - 1, max(1, (width - len(state.message)) // 2), state.message, message_attr)
    stdscr.refresh()


def process_command(state: GameState, command: str) -> None:
    text = command.strip().lower()
    if not text:
        state.message = "Type a move like e2e4 or a command."
        return
    if text in {"q", "quit", "exit"}:
        state.running = False
        return
    if text == "new":
        start_new_game(state)
        return
    if text == "resign":
        clear_selection(state)
        apply_outcome(state, "black", "You resigned")
        return
    if text == "undo":
        if not state.position.history:
            state.message = "Nothing to undo."
            return
        if state.position.white_to_move and len(state.position.history) >= 2:
            undo_move(state.position)
            undo_move(state.position)
            state.message = "Undid the last full turn."
        elif not state.position.white_to_move:
            undo_move(state.position)
            state.message = "Undid your move."
        else:
            state.message = "Nothing to undo."
        state.screen = "playing"
        state.result_text = ""
        state.stats_recorded = False
        cancel_engine_turn(state)
        clear_selection(state)
        return

    if state.screen == "gameover":
        state.message = "Press Enter for a new game or Q to quit."
        return
    if not state.position.white_to_move:
        state.message = "Wait for the engine to move."
        return

    move = legal_move_from_text(state.position, text)
    if move is None:
        state.message = "Illegal or unknown move. Use UCI like e2e4 or e7e8q."
        return

    apply_move(state.position, move)
    clear_selection(state)
    state.message = f"You played {move.uci}."
    append_log(state, f"You: {move.uci}")
    state.last_move_time = time.perf_counter()
    outcome = game_outcome(state.position)
    if outcome:
        winner, reason = outcome
        apply_outcome(state, winner, reason)
    elif not state.position.white_to_move:
        state.engine_move_due_at = time.perf_counter() + ENGINE_THINK_DELAY


def handle_title_input(stdscr, state: GameState) -> None:
    while True:
        key = stdscr.getch()
        if key == -1:
            return
        stdscr.timeout(0)
        if key == pixels.TOGGLE_KEY:
            pixels.toggle()
        if key in (ord("q"), ord("Q"), 27):
            state.running = False
            return
        if key in (curses.KEY_LEFT, ord("h"), ord("H")):
            cycle_difficulty(state, -1)
        elif key in (curses.KEY_RIGHT, ord("l"), ord("L")):
            cycle_difficulty(state, 1)
        elif key == ord("1"):
            state.difficulty_key = "easy"
        elif key == ord("2"):
            state.difficulty_key = "medium"
        elif key == ord("3"):
            state.difficulty_key = "hard"
        elif key in (10, 13, curses.KEY_ENTER, ord(" ")):
            start_new_game(state)
            return


def handle_playing_input(stdscr, state: GameState) -> None:
    while True:
        key = stdscr.getch()
        if key == -1:
            return
        stdscr.timeout(0)
        if key == 27 or (key in (ord("q"), ord("Q")) and not state.input_buffer):
            state.running = False
            return
        if key == pixels.TOGGLE_KEY:
            pixels.toggle()
            continue
        if key == curses.KEY_UP:
            move_cursor(state, -1, 0)
            continue
        if key == curses.KEY_DOWN:
            move_cursor(state, 1, 0)
            continue
        if key == curses.KEY_LEFT:
            move_cursor(state, 0, -1)
            continue
        if key == curses.KEY_RIGHT:
            move_cursor(state, 0, 1)
            continue
        if key in (ord("x"), ord("X")) and not state.input_buffer:
            clear_selection(state, "Selection cleared.")
            continue
        if key in (10, 13, curses.KEY_ENTER):
            if not state.input_buffer:
                select_or_play_cursor_square(state)
                return
            if state.screen == "gameover":
                start_new_game(state)
                return
            command = state.input_buffer
            state.input_buffer = ""
            process_command(state, command)
            return
        if key == ord(" "):
            if state.input_buffer:
                state.input_buffer += " "
            else:
                select_or_play_cursor_square(state)
                return
            continue
        if key in (curses.KEY_BACKSPACE, 127, 8):
            if not state.input_buffer and state.selected_square is not None:
                clear_selection(state, "Selection cleared.")
                continue
            state.input_buffer = state.input_buffer[:-1]
            continue
        if 32 <= key <= 126 and len(state.input_buffer) < 20:
            state.input_buffer += chr(key)


def drive_engine_turn(state: GameState) -> None:
    if state.engine_move_due_at is None:
        return
    if state.engine_search is None:
        difficulty = DIFFICULTIES[state.difficulty_key]
        state.engine_context = SearchContext(
            difficulty=difficulty,
            deadline=state.engine_move_due_at + difficulty.time_limit,
            node_limit=difficulty.node_limit,
        )
        # The board keeps drawing and accepting undo, so the worker needs its own copy.
        state.engine_search = ENGINE_POOL.submit(
            search_best_move, state.position.clone(), state.difficulty_key, state.engine_rng, state.engine_context
        )
        state.message = "Engine is thinking..."
        return
    if time.perf_counter() < state.engine_move_due_at or not state.engine_search.done():
        return

    move = state.engine_search.result()
    cancel_engine_turn(state)
    apply_move(state.position, move)
    state.message = f"Engine played {move.uci}."
    append_log(state, f"Engine: {move.uci}")
    outcome = game_outcome(state.position)
    if outcome:
        winner, reason = outcome
        apply_outcome(state, winner, reason)


def main(stdscr) -> None:
    prepare_screen()
    stdscr.nodelay(True)
    stdscr.keypad(True)
    has_color = init_colors()
    pixels.start(has_color)

    state = GameState()
    last_difficulty = state.stats.get("last_difficulty")
    if last_difficulty in DIFFICULTIES:
        state.difficulty_key = last_difficulty
    state.message = f"Starting on {DIFFICULTIES[state.difficulty_key].label}."

    try:
        while state.running:
            # The input handlers drop this to 0 after the first key of a burst.
            stdscr.timeout(100)
            height, width = stdscr.getmaxyx()
            if height < MIN_HEIGHT or width < MIN_WIDTH:
                render_small_terminal(stdscr, height, width)
                key = stdscr.getch()
                if key in (ord("q"), ord("Q"), 27):
                    break
                continue

            if state.screen == "title":
                render_title(stdscr, state, has_color)
                handle_title_input(stdscr, state)
            else:
                render_board(stdscr, state, has_color)
                handle_playing_input(stdscr, state)
                drive_engine_turn(state)
    finally:
        cancel_engine_turn(state)


def run() -> None:
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
