"""Nokia-style Snake — terminal game built with curses."""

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

# ── Constants ────────────────────────────────────────────────────────────────

FPS = 20
FRAME_TIME = 1.0 / FPS

CELL_W = 2  # each cell is 2 chars wide for square aspect ratio

# Grid fills a bit over two thirds of the terminal, computed at runtime
GRID_FILL = 0.68

INITIAL_SPEED = 6.0  # moves per second
MAX_SPEED = 14.0
SPEED_STEP = 0.8
SPEED_FOOD_INTERVAL = 5  # speed up every N food items

FOOD_SCORE = 10
BONUS_SCORE = 30
BONUS_SPAWN_CHANCE = 0.15
BONUS_LIFETIME = 120  # frames (~6 seconds)

SCORE_FLASH_FRAMES = 8

MAX_QUEUED_TURNS = 2

PIXEL_MIN_GRID = (22, 12)
TITLE_CONTROLS = "Arrows/WASD move  P pause  Tab graphics  Q quit"

MIN_WIDTH = 50
MIN_HEIGHT = 20

# Direction vectors
UP = (0, -1)
DOWN = (0, 1)
LEFT = (-1, 0)
RIGHT = (1, 0)

OPPOSITES = {UP: DOWN, DOWN: UP, LEFT: RIGHT, RIGHT: LEFT}

# Snake characters (head shows direction with a small connector to the body)
HEAD_CHARS = {
    UP: "▀▀",
    DOWN: "▄▄",
    LEFT: "◀█",
    RIGHT: "█▶",
}
BODY_CHAR = "██"
FOOD_CHAR = "◆◆"
BONUS_CHAR = "★★"

# ── Title Art ────────────────────────────────────────────────────────────────

TITLE_ART = [
    "  ███████╗███╗   ██╗ █████╗ ██╗  ██╗███████╗",
    "  ██╔════╝████╗  ██║██╔══██╗██║ ██╔╝██╔════╝",
    "  ███████╗██╔██╗ ██║███████║█████╔╝ █████╗  ",
    "  ╚════██║██║╚██╗██║██╔══██║██╔═██╗ ██╔══╝  ",
    "  ███████║██║ ╚████║██║  ██║██║  ██╗███████╗",
    "  ╚══════╝╚═╝  ╚═══╝╚═╝  ╚═╝╚═╝  ╚═╝╚══════╝",
]

SNAKE_ART = [
    "      ██████████████████████████████████████████████████►► ◆◆",
    "      ██",
    "      ████████████████████████████████►►",
]


# ── Grid sizing ──────────────────────────────────────────────────────────────

def compute_grid_size(term_h: int, term_w: int) -> tuple[int, int]:
    """Compute grid dimensions to fill ~80% of the terminal."""
    if pixels.active():
        # Larger cells than 4 would shrink the board too far below the classic one.
        for cell in (4, 3, 2):
            grid_w, grid_h = (term_w - 6) // cell, (term_h * 2 - 10) // cell
            if grid_w >= PIXEL_MIN_GRID[0] and grid_h >= PIXEL_MIN_GRID[1]:
                break
        return max(15, grid_w), max(10, grid_h)

    # Reserve 3 rows for HUD (top) and 1 for bottom margin
    available_h = term_h - 4
    # Reserve 2 cols for border chars
    available_w = term_w - 2

    grid_h = max(10, int(available_h * GRID_FILL))
    grid_w = max(15, int((available_w * GRID_FILL) / CELL_W))

    return grid_w, grid_h


# ── State ────────────────────────────────────────────────────────────────────

@dataclass
class GameState:
    grid_w: int = 30
    grid_h: int = 20
    snake: list[tuple[int, int]] = field(default_factory=list)
    direction: tuple[int, int] = field(default_factory=lambda: RIGHT)
    turns: list[tuple[int, int]] = field(default_factory=list)
    food: tuple[int, int] = field(default_factory=lambda: (0, 0))
    bonus_food: tuple[int, int] | None = None
    bonus_timer: int = 0
    score: int = 0
    high_score: int = 0
    speed: float = INITIAL_SPEED
    started: bool = False
    is_dead: bool = False
    is_paused: bool = False
    frame_count: int = 0
    move_timer: float = 0.0
    food_eaten: int = 0
    score_flash_timer: int = 0
    new_high_score: bool = False
    high_score_dirty: bool = False
    running: bool = True
    death_anim_frame: int = 0


def new_game(high_score: int, grid_w: int = 30, grid_h: int = 20) -> GameState:
    state = GameState()
    state.grid_w = grid_w
    state.grid_h = grid_h
    state.high_score = high_score
    # Start snake in the center
    cx, cy = grid_w // 2, grid_h // 2
    state.snake = [(cx, cy), (cx - 1, cy), (cx - 2, cy)]
    state.food = spawn_food(state)
    return state


# ── Game Logic ───────────────────────────────────────────────────────────────

def spawn_food(state: GameState) -> tuple[int, int]:
    occupied = set(state.snake)
    if state.bonus_food:
        occupied.add(state.bonus_food)
    while True:
        pos = (random.randint(0, state.grid_w - 1), random.randint(0, state.grid_h - 1))
        if pos not in occupied:
            return pos


def spawn_bonus(state: GameState) -> tuple[int, int] | None:
    if random.random() < BONUS_SPAWN_CHANCE:
        occupied = set(state.snake)
        occupied.add(state.food)
        for _ in range(50):
            pos = (random.randint(0, state.grid_w - 1), random.randint(0, state.grid_h - 1))
            if pos not in occupied:
                return pos
    return None


def move_snake(state: GameState) -> None:
    if state.turns:
        state.direction = state.turns.pop(0)
    hx, hy = state.snake[0]
    dx, dy = state.direction
    new_head = (hx + dx, hy + dy)

    # Wall collision ends the run.
    if not (0 <= new_head[0] < state.grid_w and 0 <= new_head[1] < state.grid_h):
        state.is_dead = True
        return

    # Self-collision
    if new_head in set(state.snake):
        state.is_dead = True
        return

    state.snake.insert(0, new_head)

    ate_food = False
    ate_bonus = False

    if new_head == state.food:
        ate_food = True
        state.score += FOOD_SCORE
        state.food_eaten += 1
        state.score_flash_timer = SCORE_FLASH_FRAMES
        state.food = spawn_food(state)

        # Speed progression
        if state.food_eaten % SPEED_FOOD_INTERVAL == 0 and state.speed < MAX_SPEED:
            state.speed = min(MAX_SPEED, state.speed + SPEED_STEP)

        # Maybe spawn bonus
        if state.bonus_food is None:
            state.bonus_food = spawn_bonus(state)
            if state.bonus_food:
                state.bonus_timer = BONUS_LIFETIME

    elif state.bonus_food and new_head == state.bonus_food:
        ate_bonus = True
        state.score += BONUS_SCORE
        state.score_flash_timer = SCORE_FLASH_FRAMES
        state.bonus_food = None
        state.bonus_timer = 0

    if not ate_food and not ate_bonus:
        state.snake.pop()

    # Update high score
    if state.score > state.high_score:
        state.high_score = state.score
        state.new_high_score = True
        state.high_score_dirty = True


def update(state: GameState) -> None:
    if not state.started or state.is_dead or state.is_paused:
        return

    state.frame_count += 1

    # Bonus food timer
    if state.bonus_food:
        state.bonus_timer -= 1
        if state.bonus_timer <= 0:
            state.bonus_food = None

    # Score flash timer
    if state.score_flash_timer > 0:
        state.score_flash_timer -= 1

    # Move snake based on speed
    state.move_timer += state.speed / FPS
    while state.move_timer >= 1.0:
        state.move_timer -= 1.0
        move_snake(state)
        if state.is_dead:
            break

    if state.is_dead:
        state.death_anim_frame = 0


# ── Input ────────────────────────────────────────────────────────────────────

def handle_input(stdscr, state: GameState) -> str | None:
    keys = []
    while True:
        key = stdscr.getch()
        if key == -1:
            break
        keys.append(key)

    has_quit = False
    has_start = False
    has_pause = False
    new_dirs = []

    for key in keys:
        if key in (ord("q"), ord("Q"), 27):  # Q or Esc
            has_quit = True
        elif key in (ord(" "), curses.KEY_ENTER, 10, 13):
            has_start = True
        elif key in (ord("p"), ord("P")):
            has_pause = True
        elif key == pixels.TOGGLE_KEY:
            pixels.toggle()
        elif key in (curses.KEY_UP, ord("w"), ord("W")):
            new_dirs.append(UP)
        elif key in (curses.KEY_DOWN, ord("s"), ord("S")):
            new_dirs.append(DOWN)
        elif key in (curses.KEY_LEFT, ord("a"), ord("A")):
            new_dirs.append(LEFT)
        elif key in (curses.KEY_RIGHT, ord("d"), ord("D")):
            new_dirs.append(RIGHT)

    if has_quit:
        return "quit"

    if not state.started:
        return "restart" if has_start else None

    if state.is_dead:
        state.death_anim_frame += 1
        if has_start and state.death_anim_frame > 10:
            return "restart"
        return None

    if has_pause:
        state.is_paused = not state.is_paused
        return None

    if state.is_paused:
        return None

    # No 180° reversals; repeats are skipped so a held key cannot fill the queue
    for new_dir in new_dirs:
        heading = state.turns[-1] if state.turns else state.direction
        if len(state.turns) < MAX_QUEUED_TURNS and new_dir not in (heading, OPPOSITES[heading]):
            state.turns.append(new_dir)

    return None


# ── Rendering ────────────────────────────────────────────────────────────────

def init_colors() -> bool:
    if not curses.has_colors():
        return False
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_GREEN, -1)   # snake
    curses.init_pair(2, curses.COLOR_RED, -1)      # food
    curses.init_pair(3, curses.COLOR_YELLOW, -1)   # bonus / title
    curses.init_pair(4, curses.COLOR_WHITE, -1)    # border
    curses.init_pair(5, curses.COLOR_CYAN, -1)     # UI text
    curses.init_pair(6, curses.COLOR_RED, -1)      # game over
    return True


def render_title(stdscr, state: GameState, height: int, width: int, has_color: bool) -> None:
    title_attr = curses.color_pair(1) | curses.A_BOLD if has_color else curses.A_BOLD
    dim_attr = curses.A_DIM
    art_attr = curses.color_pair(3) | curses.A_BOLD if has_color else curses.A_BOLD

    # Center vertically
    total_lines = len(TITLE_ART) + 1 + len(SNAKE_ART) + 8
    y = max(1, (height - total_lines) // 2)

    for line in TITLE_ART:
        safe_addstr(stdscr, y, max(0, (width - len(line)) // 2), line, title_attr)
        y += 1

    y += 1
    for line in SNAKE_ART:
        safe_addstr(stdscr, y, max(0, (width - len(line)) // 2), line, art_attr)
        y += 1

    y += 2
    sub = "classic nokia snake for your terminal"
    safe_addstr(stdscr, y, max(0, (width - len(sub)) // 2), sub, dim_attr)

    y += 2
    if state.high_score > 0:
        hi = f"High Score: {state.high_score}"
        safe_addstr(stdscr, y, max(0, (width - len(hi)) // 2), hi, art_attr)
        y += 1

    y += 1
    start = "Press SPACE or ENTER to play"
    if (state.frame_count // 10) % 2:
        safe_addstr(stdscr, y, max(0, (width - len(start)) // 2), start, curses.A_BOLD)

    controls = TITLE_CONTROLS
    safe_addstr(stdscr, height - 2, max(0, (width - len(controls)) // 2), controls, dim_attr)


def render_game(stdscr, state: GameState, height: int, width: int, has_color: bool) -> None:
    snake_attr = curses.color_pair(1) | curses.A_BOLD if has_color else curses.A_BOLD
    food_attr = curses.color_pair(2) | curses.A_BOLD if has_color else curses.A_BOLD
    bonus_attr = curses.color_pair(3) | curses.A_BOLD if has_color else curses.A_BOLD
    border_attr = curses.color_pair(4) if has_color else curses.A_DIM
    dead_attr = curses.color_pair(6) | curses.A_BOLD if has_color else curses.A_BOLD

    gw = state.grid_w
    gh = state.grid_h

    # Grid pixel dimensions (border included)
    grid_pixel_w = gw * CELL_W + 2
    grid_pixel_h = gh + 2

    # Center the grid in the terminal
    ox = max(0, (width - grid_pixel_w) // 2)
    oy = max(2, (height - grid_pixel_h) // 2)

    # ── HUD row (above the grid) ──
    hud_y = oy - 1
    score_text = f"Score: {state.score}"
    length_text = f"Length: {len(state.snake)}"
    speed_text = f"Speed: {state.speed:.0f}"
    hi_text = f"HI {state.high_score}" if state.high_score > 0 else ""

    if state.score_flash_timer > 0 and state.score_flash_timer % 2 == 0:
        score_attr = curses.A_NORMAL
    else:
        score_attr = curses.color_pair(3) | curses.A_BOLD if has_color else curses.A_BOLD

    safe_addstr(stdscr, hud_y, ox + 1, score_text, score_attr)
    safe_addstr(stdscr, hud_y, ox + (grid_pixel_w - len(length_text)) // 2, length_text, curses.A_DIM)
    right_text = f"{hi_text}  {speed_text}" if hi_text else speed_text
    safe_addstr(stdscr, hud_y, ox + grid_pixel_w - len(right_text) - 1, right_text, curses.A_DIM)

    # ── Border ──
    safe_addstr(stdscr, oy, ox, "╔" + "═" * (gw * CELL_W) + "╗", border_attr)
    for row in range(gh):
        safe_addstr(stdscr, oy + 1 + row, ox, "║", border_attr)
        safe_addstr(stdscr, oy + 1 + row, ox + 1 + gw * CELL_W, "║", border_attr)
    safe_addstr(stdscr, oy + gh + 1, ox, "╚" + "═" * (gw * CELL_W) + "╝", border_attr)

    # ── Grid contents ──
    snake_set = set(state.snake)
    head = state.snake[0] if state.snake else None

    for row in range(gh):
        for col in range(gw):
            pos = (col, row)
            # Skip empty cells for performance
            if pos not in snake_set and pos != state.food and pos != state.bonus_food:
                continue

            cx = ox + 1 + col * CELL_W
            cy = oy + 1 + row

            if pos == head:
                char = HEAD_CHARS.get(state.direction, "██")
                attr = dead_attr if state.is_dead else snake_attr
                safe_addstr(stdscr, cy, cx, char, attr)
            elif pos in snake_set:
                attr = dead_attr if state.is_dead else snake_attr
                safe_addstr(stdscr, cy, cx, BODY_CHAR, attr)
            elif pos == state.food:
                safe_addstr(stdscr, cy, cx, FOOD_CHAR, food_attr)
            elif pos == state.bonus_food:
                if state.bonus_timer > 30 or state.frame_count % 4 < 3:
                    safe_addstr(stdscr, cy, cx, BONUS_CHAR, bonus_attr)


def render_pause(stdscr, height: int, width: int, has_color: bool) -> None:
    attr = curses.color_pair(3) | curses.A_BOLD if has_color else curses.A_BOLD
    text = "P A U S E D"
    hint = "Press P to resume"
    safe_addstr(stdscr, height // 2 - 1, max(0, (width - len(text)) // 2), text, attr)
    safe_addstr(stdscr, height // 2 + 1, max(0, (width - len(hint)) // 2), hint, curses.A_DIM)


def render_game_over(stdscr, state: GameState, height: int, width: int, has_color: bool) -> None:
    attr = curses.color_pair(6) | curses.A_BOLD if has_color else curses.A_BOLD

    title = "G A M E   O V E R"
    score = f"Score: {state.score}"
    best = f"Best:  {state.high_score}"
    restart = "Press SPACE or ENTER to retry"

    cy = height // 2 - 2
    safe_addstr(stdscr, cy, max(0, (width - len(title)) // 2), title, attr)
    safe_addstr(stdscr, cy + 2, max(0, (width - len(score)) // 2), score, curses.A_BOLD)
    safe_addstr(stdscr, cy + 3, max(0, (width - len(best)) // 2), best, curses.A_BOLD)

    if state.new_high_score:
        nb = "*** NEW BEST ***"
        safe_addstr(stdscr, cy + 4, max(0, (width - len(nb)) // 2), nb, curses.A_DIM)

    if (state.death_anim_frame // 10) % 2 == 0:
        safe_addstr(stdscr, cy + 6, max(0, (width - len(restart)) // 2), restart, curses.A_DIM)


def _draw_meadow(frame: pixels.Frame, left: int, top: int, cell: int, columns: int, rows: int) -> None:
    grass = (rgb("87d75f"), rgb("afd75f"))
    frame.rect(left - 2, top - 2, columns * cell + 4, rows * cell + 4, rgb("5f3a00"))
    frame.rect(left - 1, top - 1, columns * cell + 2, rows * cell + 2, rgb("af5f00"))
    for row in range(rows):
        for column in range(columns):
            frame.rect(left + column * cell, top + row * cell, cell, cell, grass[(row + column) % 2])


def _draw_snake(frame: pixels.Frame, left: int, top: int, cell: int, snake, direction, dead: bool, flick: bool) -> None:
    body, dark, spot = rgb("0087ff"), rgb("005faf"), rgb("ffd700")
    if dead:
        body, dark, spot = rgb("a8a8a8"), rgb("626262"), rgb("d0d0d0")
    for index in range(len(snake) - 1, -1, -1):
        x, y = snake[index]
        px, py = left + x * cell, top + y * cell
        joined = {
            (other[0] - x, other[1] - y)
            for other in snake[max(0, index - 1) : index + 2]
        }
        frame.rect(px, py, cell, cell, dark)
        # Leave a dark rim on every side that has no neighbouring segment.
        x0, y0 = 0 if LEFT in joined else 1, 0 if UP in joined else 1
        x1, y1 = cell if RIGHT in joined else cell - 1, cell if DOWN in joined else cell - 1
        frame.rect(px + x0, py + y0, x1 - x0, y1 - y0, body)
        if index % 2 and cell > 2:
            middle = (cell - 1) // 2
            frame.rect(px + middle, py + middle, 2 - cell % 2, 2 - cell % 2, spot)

    x, y = snake[0]
    px, py = left + x * cell, top + y * cell
    dx, dy = direction
    frame.rect(px, py, cell, cell, rgb("bcbcbc") if dead else rgb("00afff"))
    # The eyes sit side by side, across the direction of travel.
    ahead = cell // 2 if cell > 2 else 0
    for side in (0, cell - 1):
        eye_x = px + (side if dx == 0 else ahead)
        eye_y = py + (side if dy == 0 else ahead)
        frame.rect(eye_x, eye_y, 1, 1, pixels.INK if dead else pixels.WHITE)
        if cell > 3 and not dead:
            frame.rect(eye_x + dx, eye_y + dy, 1, 1, pixels.INK)
    if flick and not dead:
        tip_x = px + (cell if dx > 0 else -1 if dx < 0 else cell // 2)
        tip_y = py + (cell if dy > 0 else -1 if dy < 0 else cell // 2)
        frame.rect(tip_x, tip_y, 1, 1, rgb("ff0000"))
        if cell > 3:
            frame.rect(tip_x + dx, tip_y + dy, 1, 1, rgb("ff0000"))


SMALL_APPLES = {
    3: ("  g  ", " ### ", "#+###", "#####", " ### "),
    4: ("   g  ", " #### ", "#+####", "######", "######", " #### "),
}


@lru_cache(maxsize=16)
def _treat(kind: str, cell: int) -> pixels.Sprite:
    size = cell + 2
    middle = size / 2
    treat = pixels.Art(size, size)
    if kind == "apple" and cell in SMALL_APPLES:
        colors = {"#": rgb("d70000"), "+": rgb("ffafaf"), "g": rgb("008700")}
        treat.pattern(0, 0, SMALL_APPLES[cell], colors)
    elif kind == "apple":
        treat.ellipse(middle, middle + 0.3, cell / 2 + 0.2, cell / 2, rgb("d70000"))
        treat.dot(middle, 0, rgb("5f3a00"))
        treat.dot(middle + 1, 0, rgb("008700"))
        treat.dot(middle - cell / 4 - 0.4, middle - cell / 4, rgb("ffafaf"))
    else:
        reach = cell / 2 + 0.8
        treat.polygon([(middle, middle - reach), (middle + reach, middle), (middle, middle + reach), (middle - reach, middle)], rgb("ff8700"))
        treat.ellipse(middle, middle, cell / 4 + 0.3, cell / 4 + 0.3, rgb("ffff87"))
    return treat.bake()


def _title_frame(state: GameState, width: int, height: int) -> pixels.Frame:
    frame = pixels.Frame(width, height, pixels.INK)
    cell = 4
    columns, rows = (width - 4) // cell, (height * 2 - 4) // cell
    left, top = (width - columns * cell) // 2, (height * 2 - rows * cell) // 2
    _draw_meadow(frame, left, top, cell, columns, rows)
    # A demo snake laps the edge of the meadow.
    loop = [(x, 0) for x in range(columns)] + [(columns - 1, y) for y in range(1, rows)]
    loop += [(x, rows - 1) for x in range(columns - 2, -1, -1)] + [(0, y) for y in range(rows - 2, 0, -1)]
    at = state.frame_count // 2
    snake = [loop[(at - i) % len(loop)] for i in range(14)]
    direction = snake[0][0] - snake[1][0], snake[0][1] - snake[1][1]
    _draw_snake(frame, left, top, cell, snake, direction, False, at % 6 < 2)
    apple = loop[(at // len(loop) * len(loop) + len(loop) - 1) % len(loop)]
    frame.stamp(_treat("apple", cell), left + apple[0] * cell - 1, top + apple[1] * cell - 1)

    lines = [(line.strip(), rgb("5fff5f")) for line in TITLE_ART]
    widest = max(len(line) for line, _ in lines)
    lines = [(line.ljust(widest), color) for line, color in lines]
    if width < widest + 8:
        lines = [("S N A K E", rgb("5fff5f"))]
    lines += [("", pixels.WHITE), (f"Best {state.high_score}", rgb("ffd700"))]
    lines += [("Press SPACE or ENTER to play" if state.frame_count // 10 % 2 else "", pixels.WHITE)]
    frame.panel(lines, rgb("5fd700"))
    frame.center(height - 1, TITLE_CONTROLS, rgb("a8a8a8"), pixels.INK)
    return frame


def _game_frame(state: GameState, width: int, height: int) -> pixels.Frame:
    frame = pixels.Frame(width, height, pixels.INK)
    columns, rows = state.grid_w, state.grid_h
    cell = max(2, min(4, (width - 6) // columns, (height * 2 - 10) // rows))
    left = (width - columns * cell) // 2
    top = 5 + max(0, (height * 2 - 9 - rows * cell) // 2)
    _draw_meadow(frame, left, top, cell, columns, rows)
    frame.stamp(_treat("apple", cell), left + state.food[0] * cell - 1, top + state.food[1] * cell - 1)
    if state.bonus_food and (state.bonus_timer > 30 or state.frame_count % 4 < 3):
        frame.stamp(_treat("bonus", cell), left + state.bonus_food[0] * cell - 1, top + state.bonus_food[1] * cell - 1)
    if state.snake:
        _draw_snake(frame, left, top, cell, state.snake, state.direction, state.is_dead, state.frame_count % 24 < 5)

    line = max(0, top // 2 - 2)
    flash = state.score_flash_timer % 2 == 1
    frame.text(left, line, f"SCORE {state.score}", pixels.WHITE if flash else rgb("ffd700"))
    frame.center(line, f"LENGTH {len(state.snake)}", rgb("bcbcbc"))
    right = f"BEST {state.high_score}  SPEED {state.speed:.0f}"
    frame.text(left + columns * cell - len(right), line, right, rgb("8a8a8a"))
    if state.is_paused:
        frame.panel([("P A U S E D", rgb("ffd700")), ("Press P to resume", rgb("bcbcbc"))])
    elif state.is_dead:
        lines = [("G A M E   O V E R", rgb("ff5f5f")), (f"Score {state.score}   Best {state.high_score}", pixels.WHITE)]
        if state.new_high_score:
            lines.append(("New best!", rgb("ffd700")))
        frame.panel([*lines, ("Press SPACE or ENTER to retry", rgb("bcbcbc"))])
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
        render_game(stdscr, state, height, width, has_color)
        if state.is_paused:
            render_pause(stdscr, height, width, has_color)
        elif state.is_dead:
            render_game_over(stdscr, state, height, width, has_color)

    stdscr.refresh()


# ── Main Loop ────────────────────────────────────────────────────────────────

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
    stdscr.nodelay(True)
    stdscr.timeout(0)
    has_color = init_colors()
    pixels.start(has_color)

    high_score = load_high_score()
    height, width = stdscr.getmaxyx()
    grid_w, grid_h = compute_grid_size(height, width)
    state = new_game(high_score, grid_w, grid_h)

    try:
        while state.running:
            frame_start = time.monotonic()

            # Tick frame counter for title screen animation
            if not state.started:
                state.frame_count += 1

            action = handle_input(stdscr, state)

            if action == "quit":
                state.running = False
                break
            elif action == "restart":
                # The window or the graphics may have changed since the last grid.
                height, width = stdscr.getmaxyx()
                grid_w, grid_h = compute_grid_size(height, width)
                state = new_game(state.high_score, grid_w, grid_h)
                state.started = True
                continue

            height, width = stdscr.getmaxyx()
            if (height < MIN_HEIGHT or width < MIN_WIDTH) and state.started and not state.is_dead:
                state.is_paused = True

            update(state)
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


if __name__ == "__main__":
    run()
