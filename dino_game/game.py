from __future__ import annotations

import curses
import random
import time
from dataclasses import dataclass, field

from terminal_arcade import pixels
from terminal_arcade.pixels import rgb
from terminal_arcade.ui import prepare_screen, safe_addstr

from . import art
from .assets import (
    BIOME_BACKDROP_TILES,
    BIOME_GROUNDS,
    BIOME_LABELS,
    BIOME_SKYLINES,
    DEFAULT_DINOSAUR_KEY,
    DINOSAUR_BLURBS,
    DINOSAUR_BY_KEY,
    DINOSAUR_FRAMES,
    DINOSAUR_NAMES,
    DINOSAUR_ORDER,
    DINOSAUR_SHORT_NAMES,
    HAZARD_SPRITES,
    SCAVENGER_FRAMES,
)
from .audio import AudioManager
from .storage import load_high_score, save_high_score


FPS = 20
FRAME_TIME = 1.0 / FPS

INITIAL_SPEED = 1.7
MAX_SPEED = 4.8
SPEED_ACCELERATION = 0.0015

BASE_JUMP_VELOCITY = -5.25
GRAVITY = 0.72
FAST_FALL_MULTIPLIER = 2.3

CLEAR_TIME_FRAMES = 60
RESTART_DELAY_FRAMES = 12
MIN_WIDTH = 70
MIN_HEIGHT = 20
DINO_X = 10
SCORE_FLASH_FRAMES = 6
CLEAR_OF_HAZARDS = 9
BIOME_LENGTH = 300
BANNER_FRAMES = 40
# Terminals wait about this long before they start repeating a held key.
DUCK_PRESS_FRAMES = FPS // 2
DUCK_REPEAT_FRAMES = 4

ROAR_CHARGE_MAX = 100.0
ROAR_CHARGE_PER_FRAME = 0.65
ROAR_TIMER_FRAMES = 10
ROAR_RANGE = 18
ROAR_SCORE_BONUS = 25

JUMP_KEYS = {curses.KEY_UP, ord(" "), ord("w"), ord("W")}
DUCK_KEYS = {curses.KEY_DOWN, ord("s"), ord("S")}
ROAR_KEYS = {ord("x"), ord("X")}
RESTART_KEYS = {ord(" "), ord("r"), ord("R"), 10, 13}
QUIT_KEYS = {ord("q"), ord("Q"), 27}
PAUSE_KEYS = {ord("p"), ord("P")}
MUTE_KEYS = {ord("m"), ord("M")}
SELECT_LEFT_KEYS = {curses.KEY_LEFT, ord("a"), ord("A")}
SELECT_RIGHT_KEYS = {curses.KEY_RIGHT, ord("d"), ord("D")}
TITLE_NUMBER_KEYS = {
    ord("1"): 0,
    ord("2"): 1,
    ord("3"): 2,
    ord("4"): 3,
    ord("5"): 4,
    ord("6"): 5,
    ord("7"): 6,
    ord("8"): 7,
    ord("9"): 8,
    ord("0"): 9,
}

TITLE_CONTROLS = "SPACE jump  DOWN duck  X roar  P pause  M mute  Tab graphics  Q quit"

HERO_STANDING_BOX = (8, 6)
HERO_DUCK_BOX = (9, 3)
SCAVENGER_BOX = (5, 2)

FAMILY_GROUND_SMALL = "ground_small"
FAMILY_GROUND_LARGE = "ground_large"
FAMILY_FLYER = "flyer"

GROUND_BASE_MIN_GAP = 16
FLYER_BASE_MIN_GAP = 20
GAP_COEFFICIENT = 0.6
MAX_GAP_COEFFICIENT = 1.5
MAX_GROUP_SIZE = 3
MEMBER_SPACING = 1
GROUND_LARGE_GROUP_MIN_SPEED = 2.6
FLYER_MIN_SPEED = 3.0

FAMILY_WEIGHTS = {
    FAMILY_GROUND_SMALL: 5,
    FAMILY_GROUND_LARGE: 4,
    FAMILY_FLYER: 2,
}


@dataclass(frozen=True)
class HazardSpec:
    name: str
    sprite_key: str
    family: str
    fragile: bool
    hitbox: tuple[int, int] = (5, 5)


@dataclass(frozen=True)
class SpawnGroup:
    family: str
    hazard_name: str
    group_size: int
    gap_after: int
    y_offset: int = 0
    speed_offset: float = 0.0


@dataclass
class Obstacle:
    x: float
    hazard_name: str
    biome: str
    family: str
    group_id: int
    group_size: int = 1
    gap_after: int = 0
    following_obstacle_created: bool = True
    y_offset: int = 0
    speed_offset: float = 0.0

    @property
    def spec(self) -> HazardSpec:
        return HAZARD_SPECS[self.hazard_name]


@dataclass
class GameState:
    score: int = 0
    high_score: int = 0
    speed: float = INITIAL_SPEED
    started: bool = False
    is_dead: bool = False
    is_paused: bool = False
    frame_count: int = 0
    running_frames: int = 0

    is_jumping: bool = False
    is_ducking: bool = False
    dino_y: float = 0.0
    dino_vy: float = 0.0
    fast_falling: bool = False
    duck_timer: int = 0

    obstacles: list[Obstacle] = field(default_factory=list)
    ground_offset: float = 0.0
    distance: float = 0.0
    ground_rough: bool = False
    ground_segment_remaining: float = 0.0
    family_history: list[str] = field(default_factory=list)
    next_group_id: int = 0

    current_biome: str = "scrub"
    banner_text: str = BIOME_LABELS["scrub"]
    banner_timer: int = BANNER_FRAMES

    score_flash_timer: int = 0
    death_anim_frame: int = 0
    restart_delay: int = 0
    high_score_dirty: bool = False
    new_high_score: bool = False

    roar_charge: float = 0.0
    roar_timer: int = 0
    roar_ready_pinged: bool = False
    selected_dino: str = DEFAULT_DINOSAUR_KEY


HAZARD_SPECS = {
    "desert_pad": HazardSpec(
        name="desert_pad",
        sprite_key="desert_pad",
        family=FAMILY_GROUND_SMALL,
        fragile=True,
        hitbox=(3, 4),
    ),
    "desert_tall": HazardSpec(
        name="desert_tall",
        sprite_key="desert_tall",
        family=FAMILY_GROUND_LARGE,
        fragile=False,
        hitbox=(5, 6),
    ),
    "desert_stump": HazardSpec(
        name="desert_stump",
        sprite_key="desert_stump",
        family=FAMILY_GROUND_SMALL,
        fragile=True,
        hitbox=(5, 3),
    ),
    "fossil_ribs": HazardSpec(
        name="fossil_ribs",
        sprite_key="fossil_ribs",
        family=FAMILY_GROUND_LARGE,
        fragile=False,
        hitbox=(7, 4),
    ),
    "fossil_spire": HazardSpec(
        name="fossil_spire",
        sprite_key="fossil_spire",
        family=FAMILY_GROUND_LARGE,
        fragile=False,
        hitbox=(5, 5),
    ),
    "fossil_heap": HazardSpec(
        name="fossil_heap",
        sprite_key="fossil_heap",
        family=FAMILY_GROUND_SMALL,
        fragile=True,
        hitbox=(6, 3),
    ),
    "basalt_spike": HazardSpec(
        name="basalt_spike",
        sprite_key="basalt_spike",
        family=FAMILY_GROUND_LARGE,
        fragile=False,
        hitbox=(5, 6),
    ),
    "basalt_vent": HazardSpec(
        name="basalt_vent",
        sprite_key="basalt_vent",
        family=FAMILY_GROUND_LARGE,
        fragile=False,
        hitbox=(5, 4),
    ),
    "basalt_shards": HazardSpec(
        name="basalt_shards",
        sprite_key="basalt_shards",
        family=FAMILY_GROUND_SMALL,
        fragile=True,
        hitbox=(6, 4),
    ),
    "scavenger": HazardSpec(
        name="scavenger",
        sprite_key="scavenger",
        family=FAMILY_FLYER,
        fragile=True,
        hitbox=SCAVENGER_BOX,
    ),
}

BIOME_FAMILY_VARIANTS = {
    "scrub": {
        FAMILY_GROUND_SMALL: ("desert_pad", "desert_stump"),
        FAMILY_GROUND_LARGE: ("desert_tall",),
        FAMILY_FLYER: ("scavenger",),
    },
    "fossil": {
        FAMILY_GROUND_SMALL: ("fossil_heap",),
        FAMILY_GROUND_LARGE: ("fossil_ribs", "fossil_spire"),
        FAMILY_FLYER: ("scavenger",),
    },
    "basalt": {
        FAMILY_GROUND_SMALL: ("basalt_shards",),
        FAMILY_GROUND_LARGE: ("basalt_spike", "basalt_vent"),
        FAMILY_FLYER: ("scavenger",),
    },
}

SCAVENGER_FLIGHT_LEVELS = (
    (-7, 0.2),
    (-4, 0.25),
    (-1, 0.3),
)


def selected_dinosaur_key(state: GameState) -> str:
    return state.selected_dino if state.selected_dino in DINOSAUR_BY_KEY else DEFAULT_DINOSAUR_KEY


def hero_frames_for(state: GameState) -> dict[str, list[list[str]] | list[str]]:
    return DINOSAUR_FRAMES[selected_dinosaur_key(state)]


def choose_dinosaur(state: GameState, index: int) -> bool:
    if not DINOSAUR_ORDER:
        return False
    next_key = DINOSAUR_ORDER[index % len(DINOSAUR_ORDER)]
    if state.selected_dino == next_key:
        return False
    state.selected_dino = next_key
    return True


def cycle_dinosaur(state: GameState, step: int) -> bool:
    current_key = selected_dinosaur_key(state)
    current_index = DINOSAUR_ORDER.index(current_key)
    return choose_dinosaur(state, current_index + step)


def sprite_lines(sprite_key: str, frame_count: int = 0) -> list[str]:
    if sprite_key == "scavenger":
        return SCAVENGER_FRAMES[(frame_count // 5) % 2]
    return HAZARD_SPRITES[sprite_key]


def sprite_dimensions(lines: list[str]) -> tuple[int, int]:
    return max(len(line) for line in lines), len(lines)


def hazard_width(hazard_name: str) -> int:
    spec = HAZARD_SPECS[hazard_name]
    return sprite_dimensions(sprite_lines(spec.sprite_key))[0]


def group_render_width(hazard_name: str, group_size: int) -> int:
    width = hazard_width(hazard_name)
    return (width * group_size) + (MEMBER_SPACING * max(0, group_size - 1))


def biome_for_score(score: int) -> str:
    keys = ("scrub", "fossil", "basalt")
    return keys[(score // BIOME_LENGTH) % len(keys)]


def available_families(speed: float) -> list[str]:
    families = [FAMILY_GROUND_SMALL, FAMILY_GROUND_LARGE]
    if speed >= FLYER_MIN_SPEED:
        families.append(FAMILY_FLYER)
    return families


def trailing_family_count(history: list[str], family: str) -> int:
    count = 0
    for previous in reversed(history):
        if previous != family:
            break
        count += 1
    return count


def choose_spawn_family(speed: float, history: list[str], rng: random.Random) -> str:
    candidates = available_families(speed)
    filtered = [
        family
        for family in candidates
        if trailing_family_count(history, family) < 2
        and not (family == FAMILY_FLYER and history and history[-1] == FAMILY_FLYER)
    ]
    candidates = filtered or candidates
    return rng.choices(candidates, weights=[FAMILY_WEIGHTS[family] for family in candidates], k=1)[0]


def choose_group_size(family: str, speed: float, rng: random.Random) -> int:
    if family == FAMILY_FLYER:
        return 1
    if family == FAMILY_GROUND_LARGE and speed < GROUND_LARGE_GROUP_MIN_SPEED:
        return 1
    return rng.randint(1, MAX_GROUP_SIZE)


def sample_group_gap(family: str, hazard_name: str, group_size: int, speed: float, rng: random.Random) -> int:
    base_min_gap = FLYER_BASE_MIN_GAP if family == FAMILY_FLYER else GROUND_BASE_MIN_GAP
    min_gap = round(group_render_width(hazard_name, group_size) * speed + base_min_gap * GAP_COEFFICIENT)
    max_gap = round(min_gap * MAX_GAP_COEFFICIENT)
    return rng.randint(min_gap, max_gap)


def choose_spawn_group(biome: str, speed: float, history: list[str], rng: random.Random) -> SpawnGroup:
    family = choose_spawn_family(speed, history, rng)
    hazard_name = rng.choice(BIOME_FAMILY_VARIANTS[biome][family])
    group_size = choose_group_size(family, speed, rng)
    y_offset = 0
    speed_offset = 0.0
    if family == FAMILY_FLYER:
        y_offset, speed_offset = rng.choice(SCAVENGER_FLIGHT_LEVELS)
    gap_after = sample_group_gap(family, hazard_name, group_size, speed, rng)
    return SpawnGroup(
        family=family,
        hazard_name=hazard_name,
        group_size=group_size,
        gap_after=gap_after,
        y_offset=y_offset,
        speed_offset=speed_offset,
    )


def centered_hitbox(
    draw_x: int, draw_y: int, sprite: list[str], box_size: tuple[int, int]
) -> tuple[int, int, int, int]:
    sprite_width, sprite_height = sprite_dimensions(sprite)
    box_width, box_height = box_size
    left = draw_x + max(0, (sprite_width - box_width) // 2)
    top = draw_y + max(0, sprite_height - box_height)
    return (left, top, left + box_width, top + box_height)


def boxes_overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def get_hero_sprite(state: GameState) -> list[str]:
    frames = hero_frames_for(state)
    if state.is_dead:
        return frames["hit"]
    if state.roar_timer > 0:
        roar_frames = frames["roar"]
        return roar_frames[state.roar_timer % len(roar_frames)]
    if state.is_jumping:
        if state.dino_vy < -0.8:
            return frames["jump_up"]
        if state.dino_vy > 0.8:
            return frames["fall"]
        return frames["apex"]
    if state.is_ducking:
        duck_frames = frames["duck"]
        return duck_frames[(state.frame_count // 4) % len(duck_frames)]
    if not state.started:
        idle_frames = frames["idle"]
        return idle_frames[(state.frame_count // 12) % len(idle_frames)]
    run_frames = frames["run"]
    return run_frames[(state.frame_count // 2) % len(run_frames)]


def get_title_preview_sprite(state: GameState) -> list[str]:
    frames = hero_frames_for(state)
    phase = (state.frame_count // 18) % 5
    if phase == 4:
        roar_frames = frames["roar"]
        return roar_frames[(state.frame_count // 2) % len(roar_frames)]
    run_frames = frames["run"]
    return run_frames[(state.frame_count // 2) % len(run_frames)]


def get_hero_hitbox(state: GameState, ground_y: int) -> tuple[int, int, int, int]:
    sprite = get_hero_sprite(state)
    draw_y = ground_y - len(sprite) + int(state.dino_y)
    box_size = HERO_DUCK_BOX if state.is_ducking and not state.is_jumping else HERO_STANDING_BOX
    return centered_hitbox(DINO_X, draw_y, sprite, box_size)


def get_obstacle_sprite(obstacle: Obstacle, frame_count: int) -> list[str]:
    return sprite_lines(obstacle.spec.sprite_key, frame_count)


def get_obstacle_hitbox(obstacle: Obstacle, frame_count: int, ground_y: int) -> tuple[int, int, int, int]:
    sprite = get_obstacle_sprite(obstacle, frame_count)
    draw_y = ground_y - len(sprite)
    draw_y += obstacle.y_offset
    return centered_hitbox(int(obstacle.x), draw_y, sprite, obstacle.spec.hitbox)


def draw_sprite(stdscr, sprite: list[str], y: int, x: int, attr: int = 0) -> None:
    for index, line in enumerate(sprite):
        start = None
        for char_index, char in enumerate(line):
            if char != " " and start is None:
                start = char_index
            if char == " " and start is not None:
                safe_addstr(stdscr, y + index, x + start, line[start:char_index], attr)
                start = None
        if start is not None:
            safe_addstr(stdscr, y + index, x + start, line[start:], attr)


def start_jump(state: GameState) -> None:
    state.is_jumping = True
    state.is_ducking = False
    state.duck_timer = 0
    state.fast_falling = False
    state.dino_vy = BASE_JUMP_VELOCITY - state.speed * 0.12


def trigger_roar(state: GameState, audio: AudioManager | None = None) -> bool:
    if state.roar_charge < ROAR_CHARGE_MAX or state.roar_timer > 0:
        return False
    state.roar_charge = 0.0
    state.roar_timer = ROAR_TIMER_FRAMES
    state.roar_ready_pinged = False
    if audio is not None:
        audio.play("roar")
    return True


def handle_input(stdscr, state: GameState, audio: AudioManager) -> str | None:
    keys: list[int] = []
    while True:
        key = stdscr.getch()
        if key == -1:
            break
        keys.append(key)

    if any(key in QUIT_KEYS for key in keys):
        return "quit"

    for key in keys:
        if key in MUTE_KEYS:
            audio.toggle_mute()
        elif key == pixels.TOGGLE_KEY:
            pixels.toggle()

    has_jump = any(key in JUMP_KEYS for key in keys)
    has_duck = any(key in DUCK_KEYS for key in keys)
    has_roar = any(key in ROAR_KEYS for key in keys)
    has_restart = any(key in RESTART_KEYS for key in keys)
    has_pause = any(key in PAUSE_KEYS for key in keys)

    if not state.started:
        changed = False
        for key in keys:
            if key in SELECT_LEFT_KEYS:
                changed = cycle_dinosaur(state, -1) or changed
            elif key in SELECT_RIGHT_KEYS:
                changed = cycle_dinosaur(state, 1) or changed
            elif key in TITLE_NUMBER_KEYS and TITLE_NUMBER_KEYS[key] < len(DINOSAUR_ORDER):
                changed = choose_dinosaur(state, TITLE_NUMBER_KEYS[key]) or changed
        if changed:
            audio.play("menu")
        if has_jump or has_restart:
            state.started = True
            audio.play("menu")
        return None

    if has_pause and not state.is_dead:
        state.is_paused = not state.is_paused
        audio.play("pause")
        return None

    if state.is_paused:
        return None

    if state.is_dead:
        if state.restart_delay > 0:
            state.restart_delay -= 1
            return None
        if has_restart:
            audio.play("menu")
            return "restart"
        return None

    if has_roar:
        trigger_roar(state, audio)

    if has_jump and not state.is_jumping:
        start_jump(state)
        audio.play("jump")

    if has_duck:
        if state.is_jumping:
            state.fast_falling = True
            if state.dino_vy < 0:
                state.dino_vy = 1.0
        else:
            hold = DUCK_REPEAT_FRAMES if state.is_ducking else DUCK_PRESS_FRAMES
            state.is_ducking = True
            state.duck_timer = max(state.duck_timer, hold)
    else:
        if state.duck_timer > 0:
            state.duck_timer -= 1
        else:
            state.is_ducking = False

    return None


def update_physics(state: GameState, audio: AudioManager) -> None:
    if state.roar_timer > 0:
        state.roar_timer -= 1

    if not state.is_jumping:
        return

    gravity = GRAVITY * (FAST_FALL_MULTIPLIER if state.fast_falling else 1.0)
    state.dino_vy += gravity
    state.dino_y += state.dino_vy

    if state.dino_y >= 0:
        state.dino_y = 0
        state.dino_vy = 0
        state.is_jumping = False
        state.fast_falling = False
        audio.play("land")


def obstacle_right_edge(obstacle: Obstacle, frame_count: int) -> float:
    return obstacle.x + sprite_dimensions(get_obstacle_sprite(obstacle, frame_count))[0]


def is_obstacle_visible(obstacle: Obstacle, frame_count: int, screen_width: int) -> bool:
    return obstacle_right_edge(obstacle, frame_count) > 0 and obstacle.x < screen_width


def spawn_obstacle_group(
    state: GameState,
    screen_width: int,
    rng: random.Random,
    group: SpawnGroup | None = None,
) -> SpawnGroup:
    spawn_group = group or choose_spawn_group(state.current_biome, state.speed, state.family_history, rng)
    width = hazard_width(spawn_group.hazard_name)
    x = float(screen_width)

    for index in range(spawn_group.group_size):
        is_last = index == spawn_group.group_size - 1
        state.obstacles.append(
            Obstacle(
                x=x,
                hazard_name=spawn_group.hazard_name,
                biome=state.current_biome,
                family=spawn_group.family,
                group_id=state.next_group_id,
                group_size=spawn_group.group_size,
                gap_after=spawn_group.gap_after if is_last else 0,
                following_obstacle_created=not is_last,
                y_offset=spawn_group.y_offset,
                speed_offset=spawn_group.speed_offset,
            )
        )
        x += width + MEMBER_SPACING

    state.next_group_id += 1
    state.family_history.append(spawn_group.family)
    if len(state.family_history) > 6:
        state.family_history.pop(0)
    return spawn_group


def update_obstacles(state: GameState, screen_width: int, rng: random.Random) -> None:
    state.distance += state.speed
    for obstacle in state.obstacles:
        obstacle.x -= state.speed + obstacle.speed_offset

    state.obstacles = [
        obstacle for obstacle in state.obstacles if obstacle_right_edge(obstacle, state.frame_count) > 0
    ]

    if state.running_frames < CLEAR_TIME_FRAMES:
        return

    if not state.obstacles:
        spawn_obstacle_group(state, screen_width, rng)
        return

    last_obstacle = state.obstacles[-1]
    if (
        not last_obstacle.following_obstacle_created
        and is_obstacle_visible(last_obstacle, state.frame_count, screen_width)
        and obstacle_right_edge(last_obstacle, state.frame_count) + last_obstacle.gap_after <= screen_width
    ):
        last_obstacle.following_obstacle_created = True
        spawn_obstacle_group(state, screen_width, rng)


def apply_roar_hits(state: GameState, frame_count: int) -> int:
    if state.roar_timer <= 0:
        return 0

    destroyed = 0
    surviving: list[Obstacle] = []
    for obstacle in state.obstacles:
        sprite = get_obstacle_sprite(obstacle, frame_count)
        width, _ = sprite_dimensions(sprite)
        in_range = obstacle.x <= DINO_X + ROAR_RANGE and obstacle.x + width >= DINO_X + 4
        if obstacle.spec.fragile and in_range:
            destroyed += 1
            continue
        surviving.append(obstacle)

    if destroyed:
        state.obstacles = surviving
        state.score += destroyed * ROAR_SCORE_BONUS
    return destroyed


def check_collisions(state: GameState, ground_y: int) -> bool:
    hero_box = get_hero_hitbox(state, ground_y)
    for obstacle in state.obstacles:
        obstacle_box = get_obstacle_hitbox(obstacle, state.frame_count, ground_y)
        if boxes_overlap(hero_box, obstacle_box):
            state.is_dead = True
            state.death_anim_frame = 0
            state.restart_delay = RESTART_DELAY_FRAMES
            if state.score > state.high_score:
                state.high_score = state.score
                state.high_score_dirty = True
            return True
    return False


def update_score(state: GameState, audio: AudioManager) -> None:
    state.score += 1
    if state.score > state.high_score:
        state.high_score = state.score
        state.high_score_dirty = True
        state.new_high_score = True
    if state.score % 100 == 0:
        state.score_flash_timer = SCORE_FLASH_FRAMES
        audio.play("checkpoint")


def update_difficulty(state: GameState, audio: AudioManager) -> None:
    if state.speed < MAX_SPEED:
        state.speed = min(MAX_SPEED, state.speed + SPEED_ACCELERATION)

    next_biome = biome_for_score(state.score)
    if next_biome != state.current_biome:
        state.current_biome = next_biome
        state.banner_text = BIOME_LABELS[next_biome]
        state.banner_timer = BANNER_FRAMES
        audio.play("checkpoint")
    elif state.banner_timer > 0:
        state.banner_timer -= 1

    if state.roar_charge < ROAR_CHARGE_MAX:
        state.roar_charge = min(ROAR_CHARGE_MAX, state.roar_charge + ROAR_CHARGE_PER_FRAME + state.speed * 0.03)
    if state.roar_charge >= ROAR_CHARGE_MAX and not state.roar_ready_pinged:
        audio.play("roar_ready")
        state.roar_ready_pinged = True


def reset_state(state: GameState) -> None:
    high_score = state.high_score
    state.score = 0
    state.high_score = high_score
    state.speed = INITIAL_SPEED
    state.started = True
    state.is_dead = False
    state.is_paused = False
    state.frame_count = 0
    state.running_frames = 0
    state.is_jumping = False
    state.is_ducking = False
    state.dino_y = 0.0
    state.dino_vy = 0.0
    state.fast_falling = False
    state.duck_timer = 0
    state.obstacles.clear()
    state.ground_offset = 0.0
    state.distance = 0.0
    state.ground_rough = False
    state.ground_segment_remaining = 0.0
    state.family_history.clear()
    state.next_group_id = 0
    state.current_biome = "scrub"
    state.banner_text = BIOME_LABELS["scrub"]
    state.banner_timer = BANNER_FRAMES
    state.score_flash_timer = 0
    state.death_anim_frame = 0
    state.restart_delay = 0
    state.high_score_dirty = False
    state.new_high_score = False
    state.roar_charge = 0.0
    state.roar_timer = 0
    state.roar_ready_pinged = False


def init_colors() -> None:
    if not curses.has_colors():
        return
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_WHITE, -1)   # hero
    curses.init_pair(2, curses.COLOR_RED, -1)     # hit / game over
    curses.init_pair(3, curses.COLOR_CYAN, -1)    # UI / skyline
    curses.init_pair(4, curses.COLOR_YELLOW, -1)  # title / roar
    curses.init_pair(5, curses.COLOR_GREEN, -1)   # scrub hazards
    curses.init_pair(6, curses.COLOR_GREEN, -1)   # grove hazards
    curses.init_pair(7, curses.COLOR_WHITE, -1)   # basalt hazards


def biome_color_id(biome: str) -> int:
    return {"scrub": 5, "fossil": 6, "basalt": 7}[biome]


def tile_line(width: int, tile: str, offset: int) -> str:
    repeated = tile * ((width // len(tile)) + 4)
    start = offset % len(tile)
    return repeated[start : start + width - 1]


def render(stdscr, state: GameState, audio: AudioManager) -> None:
    stdscr.erase()
    height, width = stdscr.getmaxyx()

    if height < MIN_HEIGHT or width < MIN_WIDTH:
        message = f"Resize terminal (need {MIN_WIDTH}x{MIN_HEIGHT}, have {width}x{height})"
        safe_addstr(stdscr, height // 2, max(0, (width - len(message)) // 2), message)
        stdscr.refresh()
        return
    if pixels.active():
        draw = _game_frame if state.started else _title_frame
        draw(state, audio, width, height).show(stdscr)
        return

    try:
        stdscr.bkgd(" ", 0)
    except curses.error:
        pass

    ground_y = height - 3
    has_color = curses.has_colors()

    if not state.started:
        render_skyline(stdscr, state, width, has_color)
        render_title(stdscr, state, audio, height, width, ground_y, has_color)
    else:
        render_skyline(stdscr, state, width, has_color)
        render_scoreboard(stdscr, state, width, has_color)
        render_roar_meter(stdscr, state, width, has_color)
        render_ground(stdscr, state, ground_y, width)
        render_obstacles(stdscr, state, ground_y, has_color)
        render_hero(stdscr, state, ground_y, has_color)
        render_banner(stdscr, state, width, has_color)
        if state.is_paused:
            render_pause_overlay(stdscr, height, width, has_color)
        if state.is_dead:
            state.death_anim_frame += 1
            render_game_over(stdscr, state, height, width, has_color)

    stdscr.refresh()


def _pixel_pose(state: GameState) -> tuple[str, int]:
    if state.is_dead:
        return "hit", 0
    if state.roar_timer > 0:
        return "roar", 0
    if state.is_jumping:
        return "jump", 0
    return ("duck" if state.is_ducking else "run"), state.frame_count % art.RUN_STEPS


def _visible_jump(rows: int, height: int) -> int:
    """Squeeze the top of a jump, above every hazard, so the dinosaur stays in view."""
    if rows <= CLEAR_OF_HAZARDS:
        return rows
    headroom = max(0, height - 18 - CLEAR_OF_HAZARDS)
    return CLEAR_OF_HAZARDS + min(rows - CLEAR_OF_HAZARDS, round(headroom * (rows - CLEAR_OF_HAZARDS) / 12))


def _title_frame(state: GameState, audio: AudioManager, width: int, height: int) -> pixels.Frame:
    floor = (height - 5) * 2
    biome = tuple(BIOME_LABELS)[state.frame_count // 160 % len(BIOME_LABELS)]
    frame = art.landscape(biome, width, height, floor, state.frame_count * 1.5)
    key = selected_dinosaur_key(state)
    scale = 1.0 if height >= 26 else art.RUN_SCALE
    pose = "roar" if state.frame_count // 18 % 5 == 4 else "run"
    step = state.frame_count % art.RUN_STEPS if pose == "run" else 0
    sprite = art.dinosaur(key, pose, step, scale)
    frame.stamp(sprite, width // 2 - 25 * scale, floor + 1 - art.DINO_GROUND)

    frame.center(1, " D I N O   R U N ", rgb("ffd700"), pixels.INK)
    position = f"{DINOSAUR_ORDER.index(key) + 1}/{len(DINOSAUR_ORDER)}"
    frame.center(3, f" \u2190  {position}  {DINOSAUR_NAMES[key]}  \u2192 ", pixels.INK, art.LOOKS[key].skin)
    frame.rect(0, (height - 4) * 2, width, 8, pixels.INK)
    cell = width // 5
    for index, other in enumerate(DINOSAUR_ORDER):
        label = f"{(index + 1) % 10} {DINOSAUR_SHORT_NAMES[other]}"
        color = art.LOOKS[other].skin if other == key else rgb("8a8a8a")
        frame.text(index % 5 * cell + (cell - len(label)) // 2, height - 4 + index // 5, label, color)
    if state.frame_count // 10 % 2:
        frame.center(height - 2, "Press SPACE or ENTER to run", pixels.WHITE)
    if height >= 26:
        frame.center(4, f" {DINOSAUR_BLURBS[key]} ", pixels.WHITE, pixels.INK)
    if audio.notice:
        frame.center(0, f" {audio.notice} ", rgb("bcbcbc"), pixels.INK)
    frame.center(height - 1, TITLE_CONTROLS, rgb("8a8a8a"))
    return frame


def _game_frame(state: GameState, audio: AudioManager, width: int, height: int) -> pixels.Frame:
    floor = (height - 3) * 2
    frame = art.landscape(state.current_biome, width, height, floor, state.distance)
    for obstacle in state.obstacles:
        sprite = art.hazard(obstacle.hazard_name, state.frame_count // 4 % 2)
        middle = int(obstacle.x) + hazard_width(obstacle.hazard_name) / 2
        lift = obstacle.y_offset * 2 + (3 if obstacle.family == FAMILY_FLYER else 1)
        frame.stamp(sprite, middle - sprite.width / 2, floor - sprite.height + lift)
    pose, step = _pixel_pose(state)
    # The hit area is centred on column 20, where the legs are.
    hero_y = floor + 1 - _visible_jump(-int(state.dino_y), height) * 2
    frame.stamp(art.dinosaur(selected_dinosaur_key(state), pose, step), 3, hero_y - art.DINO_GROUND)
    if state.roar_timer > 0:
        frame.stamp(art.roar_wave(state.roar_timer % 4), 34, hero_y - 37)

    night = state.current_biome == "basalt"
    ink = rgb("ffffaf") if night else rgb("00005f")
    frame.text(2, 0, BIOME_LABELS[state.current_biome], ink)
    if state.score_flash_timer > 0:
        state.score_flash_timer -= 1
    if state.score_flash_timer % 2 == 0:
        frame.text(width - 7, 0, f"{state.score:05d}", ink)
    if state.high_score > 0:
        frame.text(width - 17, 0, f"HI {state.high_score:05d}", ink)
    ready = state.roar_charge >= ROAR_CHARGE_MAX
    frame.text(2, 1, "ROAR", ink)
    frame.rect(7, 2, 22, 2, pixels.INK)
    frame.rect(8, 2, int(state.roar_charge / ROAR_CHARGE_MAX * 20), 2, rgb("ff5f00") if ready else rgb("ffaf00"))
    if ready:
        frame.text(30, 1, "press X!", ink)

    if state.banner_timer > 0:
        frame.center(3, f" {state.banner_text} ", rgb("ffd700"), pixels.INK)
    if state.is_paused:
        frame.center(height // 2 - 1, " PAUSED   P resume ", pixels.INK, rgb("ffd700"))
    if state.is_dead:
        lines = [("G A M E   O V E R", rgb("ff5f5f")), (f"Score {state.score:05d}   Best {state.high_score:05d}", pixels.WHITE)]
        if state.new_high_score:
            lines.append(("New best!", rgb("ffd700")))
        lines.append(("Press ENTER or SPACE to retry", rgb("bcbcbc")))
        frame.panel(lines, top=4)
    return frame


def render_title(stdscr, state: GameState, audio: AudioManager, height: int, width: int, ground_y: int, has_color: bool) -> None:
    title_attr = curses.color_pair(4) | curses.A_BOLD if has_color else curses.A_BOLD
    hero_attr = curses.color_pair(1) | curses.A_BOLD if has_color else curses.A_BOLD

    title = "D I N O   R U N"
    subtitle = "pick a dinosaur and run"
    safe_addstr(stdscr, 1, max(0, (width - len(title)) // 2), title, title_attr)
    safe_addstr(stdscr, 2, max(0, (width - len(subtitle)) // 2), subtitle, curses.A_DIM)

    selected_key = selected_dinosaur_key(state)
    selected_name = DINOSAUR_NAMES[selected_key]
    selected_blurb = DINOSAUR_BLURBS[selected_key]
    selected_index = DINOSAUR_ORDER.index(selected_key)
    picker_hint = f"{selected_index + 1}/{len(DINOSAUR_ORDER)}  {selected_name}"
    safe_addstr(stdscr, 3, max(0, (width - len(picker_hint)) // 2), picker_hint, title_attr)
    safe_addstr(stdscr, 4, max(0, (width - len(selected_blurb)) // 2), selected_blurb, curses.A_DIM)

    preview = get_title_preview_sprite(state)
    preview_x = max(0, (width - sprite_dimensions(preview)[0]) // 2)
    preview_y = 5
    draw_sprite(stdscr, preview, preview_y, preview_x, hero_attr)

    hooks = "Use \u2190/\u2192 or 1-0 to choose. Roar on X. Three biomes."
    hooks_y = preview_y + len(preview) + 1
    safe_addstr(stdscr, hooks_y, max(0, (width - len(hooks)) // 2), hooks, curses.A_DIM)

    cell_width = max(10, width // 5)
    roster_y = hooks_y + 1
    for index, key in enumerate(DINOSAUR_ORDER):
        row = index // 5
        col = index % 5
        number = "0" if index == 9 else str(index + 1)
        label = f"{number} {DINOSAUR_SHORT_NAMES[key]}"
        x = col * cell_width + max(0, (cell_width - len(label)) // 2)
        attr = title_attr if key == selected_key else curses.A_DIM
        safe_addstr(stdscr, roster_y + row, x, label, attr)

    start = "Press SPACE or ENTER to run"
    if (state.frame_count // 10) % 2:
        safe_addstr(stdscr, roster_y + 2, max(0, (width - len(start)) // 2), start, curses.A_BOLD)

    controls = TITLE_CONTROLS
    safe_addstr(stdscr, height - 2, max(0, (width - len(controls)) // 2), controls, curses.A_DIM)
    if audio.notice:
        safe_addstr(stdscr, height - 1, max(0, (width - len(audio.notice)) // 2), audio.notice, curses.A_DIM)

    render_ground(stdscr, state, ground_y, width)


def render_skyline(stdscr, state: GameState, width: int, has_color: bool) -> None:
    attr = curses.color_pair(3) if has_color else curses.A_DIM
    skyline = BIOME_SKYLINES[state.current_biome]
    for row, line in enumerate(skyline):
        safe_addstr(stdscr, 2 + row, max(0, (width - len(line)) // 2), line, attr)
    backdrop_attr = curses.color_pair(biome_color_id(state.current_biome)) | curses.A_DIM if has_color else curses.A_DIM
    backdrop = BIOME_BACKDROP_TILES[state.current_biome]
    offset_seed = int(state.ground_offset * 2)
    for row, tile in enumerate(backdrop):
        tiled = tile_line(width, tile, offset_seed + (row * 3))
        safe_addstr(stdscr, 6 + row, 0, tiled, backdrop_attr)


def render_scoreboard(stdscr, state: GameState, width: int, has_color: bool) -> None:
    if state.score_flash_timer > 0:
        state.score_flash_timer -= 1
        if state.score_flash_timer % 2 == 0:
            return
    score = f"{state.score:05d}"
    safe_addstr(stdscr, 1, width - len(score) - 2, score, curses.A_BOLD)
    if state.high_score > 0:
        hi = f"HI {state.high_score:05d}  "
        safe_addstr(stdscr, 1, width - len(score) - len(hi) - 2, hi, curses.A_DIM)
    biome = BIOME_LABELS[state.current_biome]
    safe_addstr(stdscr, 1, 2, biome, curses.A_DIM)


def render_roar_meter(stdscr, state: GameState, width: int, has_color: bool) -> None:
    filled = int((state.roar_charge / ROAR_CHARGE_MAX) * 12)
    bar = "[" + "█" * filled + "·" * (12 - filled) + "]"
    label = f"ROAR {bar}"
    attr = curses.color_pair(4) | curses.A_BOLD if has_color and state.roar_charge >= ROAR_CHARGE_MAX else curses.A_DIM
    safe_addstr(stdscr, 3, width - len(label) - 2, label, attr)


def render_ground(stdscr, state: GameState, ground_y: int, width: int) -> None:
    ground = BIOME_GROUNDS[state.current_biome]
    pattern = ground["rough"] if state.ground_rough else ground["flat"]
    if not (state.is_paused or state.is_dead):
        state.ground_offset = (state.ground_offset + state.speed) % len(pattern)
        state.ground_segment_remaining -= state.speed
    if state.ground_segment_remaining <= 0:
        state.ground_rough = random.random() < 0.45
        state.ground_segment_remaining = len(pattern)
        pattern = ground["rough"] if state.ground_rough else ground["flat"]
    offset = int(state.ground_offset)
    repeated = pattern * ((width // len(pattern)) + 3)
    safe_addstr(stdscr, ground_y, 0, repeated[offset : offset + width - 1], curses.A_DIM)


def render_hero(stdscr, state: GameState, ground_y: int, has_color: bool) -> None:
    sprite = get_hero_sprite(state)
    draw_y = ground_y - len(sprite) + int(state.dino_y)
    attr = curses.color_pair(2 if state.is_dead else 1) | curses.A_BOLD if has_color else curses.A_BOLD
    draw_sprite(stdscr, sprite, draw_y, DINO_X, attr)


def render_obstacles(stdscr, state: GameState, ground_y: int, has_color: bool) -> None:
    for obstacle in state.obstacles:
        sprite = get_obstacle_sprite(obstacle, state.frame_count)
        draw_y = ground_y - len(sprite) + obstacle.y_offset
        color = curses.color_pair(biome_color_id(obstacle.biome)) | curses.A_BOLD if has_color else curses.A_BOLD
        draw_sprite(stdscr, sprite, draw_y, int(obstacle.x), color)


def render_banner(stdscr, state: GameState, width: int, has_color: bool) -> None:
    if state.banner_timer <= 0:
        return
    attr = curses.color_pair(4) | curses.A_BOLD if has_color else curses.A_BOLD
    safe_addstr(stdscr, 5, max(0, (width - len(state.banner_text)) // 2), state.banner_text, attr)


def render_pause_overlay(stdscr, height: int, width: int, has_color: bool) -> None:
    attr = curses.color_pair(4) | curses.A_BOLD if has_color else curses.A_BOLD
    safe_addstr(stdscr, height // 2 - 1, max(0, (width - 6) // 2), "Paused", attr)
    safe_addstr(stdscr, height // 2, max(0, (width - 18) // 2), "Press P to resume", curses.A_DIM)


def render_game_over(stdscr, state: GameState, height: int, width: int, has_color: bool) -> None:
    title = "G A M E   O V E R"
    score = f"Score: {state.score:05d}"
    best = f"Best:  {state.high_score:05d}"
    restart = "Press ENTER or SPACE to retry"
    attr = curses.color_pair(2) | curses.A_BOLD if has_color else curses.A_BOLD
    safe_addstr(stdscr, height // 2 - 2, max(0, (width - len(title)) // 2), title, attr)
    safe_addstr(stdscr, height // 2, max(0, (width - len(score)) // 2), score, curses.A_BOLD)
    safe_addstr(stdscr, height // 2 + 1, max(0, (width - len(best)) // 2), best, curses.A_BOLD)
    if state.new_high_score:
        safe_addstr(stdscr, height // 2 + 2, max(0, (width - 16) // 2), "*** NEW BEST ***", curses.A_DIM)
    if (state.death_anim_frame // 10) % 2 == 0:
        safe_addstr(stdscr, height // 2 + 4, max(0, (width - len(restart)) // 2), restart, curses.A_DIM)


def main(stdscr) -> None:
    prepare_screen()

    stdscr.nodelay(True)
    stdscr.timeout(0)
    init_colors()
    pixels.start(curses.has_colors())

    state = GameState(high_score=load_high_score())
    audio = AudioManager()
    rng = random.Random()

    try:
        while True:
            frame_start = time.monotonic()
            if not state.is_paused:
                state.frame_count += 1

            action = handle_input(stdscr, state, audio)
            if action == "quit":
                break
            if action == "restart":
                reset_state(state)

            height, width = stdscr.getmaxyx()
            ground_y = height - 3
            if (height < MIN_HEIGHT or width < MIN_WIDTH) and state.started and not state.is_dead:
                state.is_paused = True

            if state.started and not state.is_dead and not state.is_paused:
                state.running_frames += 1
                update_physics(state, audio)
                update_obstacles(state, width, rng)
                if apply_roar_hits(state, state.frame_count):
                    state.score_flash_timer = SCORE_FLASH_FRAMES
                died = check_collisions(state, ground_y)
                if died:
                    audio.play("hit")
                    if state.high_score_dirty:
                        try:
                            save_high_score(state.high_score)
                        except OSError:
                            pass
                        state.high_score_dirty = False
                else:
                    update_score(state, audio)
                    update_difficulty(state, audio)

            if state.started and not state.is_dead and not state.is_paused:
                audio.start_music()
            else:
                audio.stop()

            render(stdscr, state, audio)

            elapsed = time.monotonic() - frame_start
            sleep_ms = max(1, int((FRAME_TIME - elapsed) * 1000))
            curses.napms(sleep_ms)
    finally:
        if state.high_score_dirty:
            try:
                save_high_score(state.high_score)
            except OSError:
                pass
        audio.stop()


def run(show_exit_message: bool = True) -> None:
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
    if show_exit_message:
        print("Thanks for playing Dino Run!")
