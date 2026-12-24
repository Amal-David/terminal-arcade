"""Pixel-art fighters, effects and arena for Terminal Kombat."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from functools import lru_cache

from terminal_arcade.pixels import BLACK, INK, RGB, WHITE, Art, Frame, Sprite, mix, rgb, xterm

SPRITE_W = 76
SPRITE_H = 62
GROUND = 58
CENTER = 38

JOINTS = (
    "head", "chest", "hip", "far_knee", "far_foot", "near_knee", "near_foot",
    "far_elbow", "far_hand", "near_elbow", "near_hand",
)  # fmt: skip

# Joint positions for a fighter facing right: x from the body centre, y above the floor.
POSES: dict[str, tuple[tuple[float, float], ...]] = {
    "idle": ((4, 43), (1, 35), (-1, 22), (-7, 13), (-10, 1), (6, 13), (7, 1), (9, 30), (15, 36), (-1, 26), (7, 32)),
    "walk": ((5, 43), (2, 35), (0, 22), (3, 12), (-3, 1), (2, 13), (-1, 1), (9, 29), (15, 35), (0, 26), (8, 31)),
    "crouch": ((6, 31), (2, 23), (-2, 12), (-10, 10), (-9, 1), (9, 11), (8, 1), (9, 18), (15, 25), (0, 15), (8, 21)),
    "jump": ((5, 44), (2, 36), (0, 24), (-6, 16), (-12, 11), (8, 19), (4, 9), (9, 35), (14, 42), (-6, 33), (-10, 40)),
    "punch": ((9, 42), (5, 34), (1, 22), (-6, 13), (-12, 1), (8, 13), (9, 1), (2, 27), (7, 33), (14, 35), (23, 36)),
    "kick": ((-8, 43), (-5, 35), (0, 23), (0, 12), (-2, 1), (10, 29), (22, 37), (2, 29), (7, 36), (-11, 28), (-5, 33)),
    "low_kick": ((-3, 41), (-3, 33), (-1, 21), (-5, 12), (-6, 1), (9, 14), (21, 8), (4, 28), (9, 34), (-6, 25), (1, 30)),
    "heavy": ((9, 41), (6, 33), (2, 21), (-6, 12), (-12, 1), (9, 12), (10, 1), (3, 25), (7, 31), (14, 37), (20, 46)),
    "sweep": ((-9, 28), (-9, 20), (-5, 9), (-13, 8), (-7, 1), (7, 6), (23, 2), (-13, 12), (-15, 3), (-3, 16), (4, 20)),
    "throw": ((10, 41), (6, 33), (2, 21), (-6, 12), (-11, 1), (8, 12), (9, 1), (14, 33), (22, 37), (13, 28), (21, 31)),
    "block": ((-1, 41), (-1, 33), (-2, 21), (-9, 13), (-11, 1), (5, 13), (6, 1), (7, 33), (7, 44), (6, 28), (9, 39)),
    "special": ((6, 40), (3, 32), (0, 19), (-9, 11), (-14, 1), (9, 11), (10, 1), (12, 31), (21, 34), (10, 27), (20, 30)),
    "finisher": ((12, 41), (8, 34), (3, 22), (-5, 13), (-12, 1), (11, 12), (13, 1), (16, 39), (24, 34), (15, 34), (23, 29)),
    "hit": ((-11, 39), (-6, 32), (-1, 21), (-6, 12), (-10, 1), (6, 12), (8, 1), (1, 27), (7, 25), (-12, 25), (-14, 17)),
    "ko": ((-23, 5), (-14, 5), (-1, 4), (8, 4), (17, 2), (8, 9), (15, 1), (-12, 3), (-5, 2), (-17, 3), (-25, 1)),
    "victory": ((2, 45), (0, 36), (-1, 23), (-5, 12), (-7, 1), (4, 12), (6, 1), (8, 41), (7, 52), (-8, 41), (-8, 52)),
}  # fmt: skip


@dataclass(frozen=True)
class Look:
    skin: RGB
    cloth: RGB
    trim: RGB
    hair: RGB
    glow: RGB
    bulk: float
    face: str
    sleeves: bool = False


LOOKS = {
    "volt": Look(rgb("d7875f"), rgb("005fd7"), rgb("ffd700"), rgb("ffd75f"), rgb("5fffff"), 1.0, "spikes"),
    "nyx": Look(rgb("d7af87"), rgb("8700d7"), rgb("d75fff"), rgb("5f00af"), rgb("ff5fff"), 0.86, "hood", True),
    "kade": Look(rgb("af875f"), rgb("870000"), rgb("a8a8a8"), rgb("3a1c00"), rgb("ff5f00"), 1.2, "beard"),
}


def _muscle(art: Art, start, end, radius: float, color: RGB, tip: float) -> None:
    """Draw a limb lit from the upper left: shadow, body colour, then a highlight."""
    (x1, y1), (x2, y2) = start, end
    art.limb(start, end, radius + 0.9, mix(color, BLACK, 0.78), tip + 0.9)
    art.limb(start, end, radius, mix(color, BLACK, 0.42), tip)
    art.limb((x1 - 0.5, y1 - 0.6), (x2 - 0.5, y2 - 0.6), radius - 0.7, color, max(0.5, tip - 0.7))
    art.limb((x1 - 1, y1 - 1.1), (x2 - 0.8, y2 - 0.8), max(0.5, radius * 0.3), mix(color, WHITE, 0.32), 0.5)


def _leg(art: Art, look: Look, hip, knee, foot, near: bool) -> None:
    cloth = look.cloth if near else mix(look.cloth, BLACK, 0.45)
    boot = mix(look.cloth, BLACK, 0.5 if near else 0.66)
    _muscle(art, hip, knee, 3.9 * look.bulk, cloth, 2.8 * look.bulk)
    middle = (knee[0] + (foot[0] - knee[0]) * 0.35, knee[1] + (foot[1] - knee[1]) * 0.35)
    _muscle(art, knee, middle, 2.6 * look.bulk, cloth, 2.7 * look.bulk)
    _muscle(art, middle, foot, 2.5 * look.bulk, boot, 1.8)
    art.ellipse(knee[0] + 0.4, knee[1], 1.7, 1.7, mix(look.trim, BLACK, 0.1 if near else 0.5))
    if abs(foot[1] - knee[1]) > abs(foot[0] - knee[0]):
        toe = (foot[0] + 4.5, foot[1] + 0.3)
    else:
        toe = (foot[0] + 1.2, foot[1] - 4)
    _muscle(art, foot, toe, 1.7, boot, 1.2)


def _arm(art: Art, look: Look, shoulder, elbow, hand, near: bool) -> None:
    dim = 0.0 if near else 0.38
    skin = mix(look.skin, BLACK, dim)
    upper = mix(look.cloth, BLACK, dim) if look.sleeves else skin
    glove = mix(look.trim, BLACK, dim)
    _muscle(art, shoulder, elbow, 2.9 * look.bulk, upper, 2.0 * look.bulk)
    _muscle(art, elbow, hand, 2.2 * look.bulk, skin, 1.7 * look.bulk)
    wrist = (elbow[0] + (hand[0] - elbow[0]) * 0.55, elbow[1] + (hand[1] - elbow[1]) * 0.55)
    _muscle(art, wrist, hand, 1.9 * look.bulk, glove, 1.9 * look.bulk)
    art.ellipse(hand[0], hand[1], 2.9 * look.bulk, 2.6 * look.bulk, mix(glove, BLACK, 0.7))
    art.ellipse(hand[0], hand[1], 2.2 * look.bulk, 2.0 * look.bulk, skin if look.sleeves else glove)
    art.dot(hand[0] - 0.8, hand[1] - 1, mix(glove, WHITE, 0.5))
    if near:
        # The shoulder cap sits over the top of the arm.
        art.ellipse(shoulder[0], shoulder[1], 3.5 * look.bulk, 3.2 * look.bulk, mix(upper, BLACK, 0.42))
        art.ellipse(shoulder[0] - 0.5, shoulder[1] - 0.6, 2.7 * look.bulk, 2.4 * look.bulk, upper)
        art.ellipse(shoulder[0] - 1, shoulder[1] - 1.4, 1.4, 0.9, mix(upper, WHITE, 0.32))


def _torso(art: Art, look: Look, chest, hip) -> None:
    cx, cy = chest
    hx, hy = hip
    dx, dy = hx - cx, hy - cy
    length = math.hypot(dx, dy) or 1
    down, side = (dx / length, dy / length), (dy / length, -dx / length)

    def at(across: float, along: float) -> tuple[float, float]:
        return (
            cx + side[0] * across * look.bulk + down[0] * along,
            cy + side[1] * across * look.bulk + down[1] * along,
        )

    waist = length
    shape = [(-6.4, -3), (6.6, -3), (6.8, 2), (4.2, waist - 2), (4.4, waist + 2), (-4.2, waist + 2), (-3.8, waist - 2), (-6.4, 2)]
    front = look.cloth if look.face != "beard" else look.skin
    art.polygon([at(a * 1.13, b + (0.8 if b > 0 else -0.8)) for a, b in shape], mix(front, BLACK, 0.78))
    art.polygon([at(a, b) for a, b in shape], mix(front, BLACK, 0.4))
    art.polygon([at(a * 0.86 - 0.7, b) for a, b in shape], front)

    skin, shadow = look.skin, mix(look.skin, BLACK, 0.4)
    if look.face == "hood":
        art.limb(at(-5, -2), at(3.5, waist - 1), 0.9, look.trim)
        art.limb(at(5.5, -2), at(-2.5, waist - 1), 0.9, mix(look.trim, BLACK, 0.4))
        art.ellipse(*at(0.6, waist * 0.42), 1.5, 1.5, look.glow)
    else:
        if look.face == "spikes":
            art.polygon([at(-2.5, -3), at(6, -3), at(4.6, 4), at(2.8, waist - 1), at(0.5, waist - 1)], skin)
            art.limb(at(-2.5, -3), at(1, waist - 1), 0.8, look.trim)
        art.ellipse(*at(3.6, 1), 2.8, 2.3, mix(skin, WHITE, 0.18))
        art.limb(at(1, 3.4), at(6, 3.2), 0.5, shadow)
        for row in (5.4, 7.6):
            art.limb(at(1.4, row), at(4.6, row), 0.45, shadow)
        art.limb(at(2.8, 3.6), at(2.6, waist - 2), 0.45, shadow)
        if look.face == "beard":
            art.ellipse(*at(-2.4, 1), 2.7, 2.3, mix(skin, WHITE, 0.1))
            art.limb(at(-6, -3), at(4.4, waist - 1), 1, mix(look.trim, BLACK, 0.55))
            art.ellipse(*at(-0.5, waist * 0.45), 1.5, 1.5, look.trim)
    _muscle(art, at(-3.8, waist + 0.5), at(3.8, waist + 0.5), 1.4, look.trim, 1.4)


def _head(art: Art, look: Look, head, chest, hurt: bool) -> None:
    hx, hy = head
    skin, shadow = look.skin, mix(look.skin, BLACK, 0.4)
    _muscle(art, (chest[0] + (hx - chest[0]) * 0.25, chest[1] - 2), (hx - 0.6, hy + 2), 2.3 * look.bulk, shadow, 2)
    edge = mix(look.hair, BLACK, 0.7)
    if look.face == "hood":
        art.ellipse(hx - 0.4, hy, 5.2, 5.6, edge)
        art.ellipse(hx - 0.8, hy - 0.2, 4.4, 4.8, look.hair)
        art.limb((hx - 3, hy - 3.6), (hx + 2, hy - 4), 0.8, mix(look.hair, WHITE, 0.25))
        art.ellipse(hx + 1.4, hy + 0.2, 2.9, 3.3, INK)
        art.rect(hx + 0.4, hy - 1, 4, 2, skin)
        art.dot(hx + 1, hy - 1, look.glow)
        art.dot(hx + 3, hy - 1, look.glow)
        return

    art.ellipse(hx, hy, 4.4, 5, mix(skin, BLACK, 0.75))
    art.ellipse(hx, hy - 0.3, 3.7, 4.3, shadow)
    art.ellipse(hx + 0.2, hy - 0.8, 3.4, 3.7, skin)
    art.rect(hx + 3, hy - 0.4, 2, 1, skin)
    art.rect(hx - 1.6, hy - 0.4, 1, 2, shadow)
    if look.face == "spikes":
        points = [(-4.6, 1), (-7, -1.6), (-4.8, -2.4), (-6.4, -5.6), (-3, -5), (-2.4, -8.6), (0.4, -5.8), (3.4, -8), (3.6, -4.8), (5, -4), (3.4, -2.6), (-1.4, -2.6), (-2.4, 0.6)]
        art.polygon([(hx + x, hy + y) for x, y in points], look.hair)
        art.limb((hx - 3.6, hy - 4), (hx + 2.4, hy - 4.6), 0.6, mix(look.hair, WHITE, 0.5))
        art.limb((hx - 3.8, hy - 2), (hx + 3.6, hy - 2), 0.6, look.cloth)
    else:
        art.polygon([(hx - 2.4, hy + 0.6), (hx - 0.6, hy + 1.8), (hx + 4.2, hy + 1.6), (hx + 3.8, hy + 5), (hx + 1, hy + 6.4), (hx - 2, hy + 4.4)], look.hair)
        art.limb((hx - 1.6, hy - 4), (hx + 1, hy - 4.2), 0.6, mix(skin, WHITE, 0.4))
        art.rect(hx + 1, hy + 2.6, 3, 1, mix(skin, BLACK, 0.55))
    art.rect(hx, hy - 1.4, 4, 1, mix(look.hair, BLACK, 0.5))
    for x in (0.6, 2.8):
        art.dot(hx + x, hy - 0.4, INK if hurt else WHITE)
    if look.face == "spikes":
        art.rect(hx + 1, hy + 2.4, 3, 1, rgb("870000") if hurt else mix(skin, BLACK, 0.5))


def _between(first: str, second: str, amount: float) -> dict[str, tuple[float, float]]:
    return {
        name: (
            CENTER + a[0] + (b[0] - a[0]) * amount,
            GROUND - (a[1] + (b[1] - a[1]) * amount),
        )
        for name, a, b in zip(JOINTS, POSES[first], POSES[second])
    }


@lru_cache(maxsize=512)
def fighter_sprite(fighter: str, pose: str, step: int = 4, breath: int = 0, flip: bool = False, flash: bool = False) -> Sprite:
    """Return a fighter *step* quarters of the way from the guard into *pose*."""
    look = LOOKS[fighter]
    j = _between("idle", pose, step / 4)
    if breath:
        for name in ("head", "chest", "far_elbow", "far_hand", "near_elbow", "near_hand"):
            j[name] = (j[name][0], j[name][1] + breath)
    art = Art(SPRITE_W, SPRITE_H)
    chest, hip = j["chest"], j["hip"]
    if look.face == "hood":
        # The scarf trails behind the neck.
        back = (chest[0] - 4, chest[1] - 3)
        for drop, color in ((0, look.trim), (2.4, mix(look.trim, BLACK, 0.4))):
            art.limb(back, (back[0] - 7, back[1] + 1 + drop + breath), 1.4, color, 1)
            art.limb((back[0] - 7, back[1] + 1 + drop + breath), (back[0] - 13, back[1] - 1 + drop * 2), 1, color, 0.6)
    _arm(art, look, (chest[0] + 3.5, chest[1]), j["far_elbow"], j["far_hand"], near=False)
    _leg(art, look, (hip[0] + 1.6, hip[1] + 1), j["far_knee"], j["far_foot"], near=False)
    _leg(art, look, (hip[0] - 0.6, hip[1] + 1), j["near_knee"], j["near_foot"], near=True)
    _torso(art, look, chest, hip)
    _head(art, look, j["head"], chest, hurt=pose in {"hit", "ko"})
    _arm(art, look, (chest[0] - 4.2 * look.bulk, chest[1] - 0.4), j["near_elbow"], j["near_hand"], near=True)
    if flash:
        art.tint(WHITE, 0.6)
    return art.bake(flip)


@lru_cache(maxsize=32)
def burst(kind: str, stage: int, color: RGB) -> Sprite:
    art = Art(30, 30)
    if kind == "block":
        for spread in (0, 1.2):
            art.limb((15 - spread, 6 + stage), (18 - spread, 15), 0.9, mix(color, WHITE, 0.6 - spread / 3))
            art.limb((18 - spread, 15), (15 - spread, 24 - stage), 0.9, mix(color, WHITE, 0.6 - spread / 3))
        return art.bake()
    size = (9, 13, 11, 7)[stage]
    for ray in range(12):
        angle = ray * math.pi / 6 + stage * 0.2
        reach = size * (1 if ray % 2 else 0.6)
        inner = reach * (0, 0.15, 0.5, 0.75)[stage]
        shade = color if ray % 2 else rgb("ffd700")
        art.limb(
            (15 + math.cos(angle) * inner, 15 + math.sin(angle) * inner),
            (15 + math.cos(angle) * reach, 15 + math.sin(angle) * reach),
            1.5 if stage < 2 else 0.8, shade, 0.4,
        )  # fmt: skip
    if stage < 2:
        art.ellipse(15, 15, 4 - stage, 3.6 - stage, WHITE)
    return art.bake()


@lru_cache(maxsize=16)
def energy(color: RGB, stage: int, flip: bool) -> Sprite:
    """Return the glowing bolt that a special attack throws."""
    art = Art(26, 18)
    for tail in range(5):
        art.limb((4 + tail * 2, 9 + math.sin(stage + tail) * 3), (15, 9), 1.2, mix(color, BLACK, 0.35), 2.5)
    art.ellipse(17, 9, 6, 6, mix(color, BLACK, 0.3))
    art.ellipse(17, 9, 4.8, 4.8, color)
    art.ellipse(17.6, 8.6, 2.8 + stage % 2 * 0.6, 2.8 + stage % 2 * 0.6, WHITE)
    return art.bake(flip)


@lru_cache(maxsize=1)
def shadow() -> Sprite:
    art = Art(28, 4)
    art.ellipse(14, 2, 14, 2, INK)
    return art.bake()


@lru_cache(maxsize=3)
def spotlight(color: RGB) -> Sprite:
    art = Art(SPRITE_W, 8)
    art.ellipse(CENTER, 4, 20, 4, mix(color, BLACK, 0.55))
    art.ellipse(CENTER, 4, 16, 3, mix(color, BLACK, 0.3))
    return art.bake()


@lru_cache(maxsize=2)
def arena(columns: int, lines: int, floor: int) -> Frame:
    """Paint the temple courtyard. *floor* is the pixel row where the paving starts."""
    frame = Frame(columns, lines)
    rng = random.Random(4)
    sky = [rgb(c) for c in ("080808", "00005f", "5f005f", "87005f", "af3a3a", "d75f3a")]
    for y in range(floor):
        level = y / floor * 5.2
        for x in range(columns):
            frame.rows[y][x] = xterm(sky[min(5, int(level + ((x + y) % 2) * 0.35))])
    for _ in range(columns // 3):
        frame.rows[rng.randrange(8, floor // 2)][rng.randrange(columns)] = xterm(rgb("bcbcbc"))

    scene = Art(columns, frame.height)
    middle = columns / 2
    scene.ellipse(middle, floor * 0.62, 15, 15, rgb("ffaf5f"))
    scene.ellipse(middle, floor * 0.62, 13.6, 13.6, rgb("ffd787"))
    for x in range(columns):
        ridge = floor - 9 - 6 * abs(math.sin(x * 0.045 + 0.6)) - 1.5 * math.sin(x * 0.21)
        for y in range(int(ridge), floor):
            scene.dot(x, y, rgb("3a1c3a") if y > ridge + 1 else rgb("5f3a5f"))
    for center in (middle - 46, middle + 46):
        for tier in range(4):
            y, half = floor - 46 + tier * 12, 9 + tier * 2
            scene.polygon([(center - half - 5, y + 4), (center + half + 5, y + 4), (center + half - 2, y), (center - half + 2, y)], rgb("3a0000"))
            scene.limb((center - half - 5, y + 4), (center + half + 5, y + 4), 0.6, rgb("870000"))
            scene.rect(center - half + 1, y + 5, half * 2 - 2, 7, INK)
            for window in range(-half + 4, half - 3, 5):
                scene.rect(center + window, y + 7, 2, 3, rgb("d78700"))
    for x in (middle - 27, middle + 27):
        scene.rect(x - 1, floor - 16, 3, 16, rgb("303030"))
        scene.rect(x - 3, floor - 18, 7, 2, rgb("585858"))
    for y in range(floor, frame.height):
        depth = y - floor
        for x in range(columns):
            tile = int((x - middle) / (1 + depth * 0.09) // 10) + (depth > 3) + (depth > 8)
            scene.dot(x, y, rgb("767676") if depth == 0 else rgb("444444") if tile % 2 else rgb("3a3a3a"))
    frame.stamp(scene.bake(), 0, 0)
    return frame


@lru_cache(maxsize=4)
def flame(stage: int) -> Sprite:
    art = Art(9, 12)
    sway = (-0.8, 0, 0.8, 0)[stage]
    art.polygon([(1, 11), (0.5, 7), (4.5 + sway, 0), (8.5, 7), (8, 11)], rgb("d75f00"))
    art.polygon([(2.5, 11), (2, 8), (4.5 - sway, 3), (7, 8), (6.5, 11)], rgb("ffaf00"))
    art.polygon([(3.5, 11), (4.5, 7), (5.8, 11)], rgb("ffffaf"))
    return art.bake()
