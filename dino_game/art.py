"""Pixel-art dinosaurs, hazards and landscapes for Dino Run."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from functools import lru_cache

from terminal_arcade.pixels import BLACK, INK, RGB, WHITE, Art, Frame, Sprite, mix, rgb, xterm

DINO_W = 50
DINO_H = 40
DINO_GROUND = 36
RUN_SCALE = 0.76
RUN_STEPS = 8
STRIP = 240


@dataclass(frozen=True)
class Look:
    skin: RGB
    belly: RGB
    stripe: RGB
    crest: RGB
    feature: str
    snout: float = 0.0
    skull: float = 0.0


def _look(skin: str, belly: str, stripe: str, crest: str, feature: str, snout: float = 0, skull: float = 0) -> Look:
    return Look(rgb(skin), rgb(belly), rgb(stripe), rgb(crest), feature, snout, skull)


LOOKS = {
    "tyrant": _look("5faf5f", "d7d787", "005f00", "ff8700", "spikes"),
    "allosaur": _look("d78700", "ffd787", "875f00", "d70000", "brow"),
    "ceratosaur": _look("d75f5f", "ffd7af", "870000", "ffffaf", "nose_horn", 0, -0.6),
    "carnotaur": _look("af5f00", "ffd7af", "5f0000", "ffffd7", "bull_horns", -3),
    "dilophosaur": _look("00af87", "d7ffaf", "005f5f", "ff5f5f", "double_crest", 1, -1.2),
    "monoloph": _look("afaf00", "ffffaf", "5f5f00", "ff5f00", "crest", 0, -0.4),
    "cryoloph": _look("5fafff", "d7ffff", "005faf", "ffd75f", "pompadour"),
    "spinosaur": _look("5f87af", "d7d7ff", "005f87", "ff875f", "sail", 3.5, -1.6),
    "acro": _look("d7af5f", "ffffd7", "87005f", "af5f5f", "ridge"),
    "raptor": _look("af5fd7", "ffd7ff", "5f0087", "00d7ff", "feathers", 1, -2),
}

HURT = rgb("ff5f5f")


@lru_cache(maxsize=256)
def dinosaur(key: str, pose: str, step: int = 0, scale: float = RUN_SCALE) -> Sprite:
    """Draw a dinosaur. *step* counts through one running stride in eighths."""
    look = LOOKS[key]
    art = Art(DINO_W, DINO_H)
    skin = mix(look.skin, HURT, 0.5) if pose == "hit" else look.skin
    far = mix(skin, BLACK, 0.38)
    swing = math.sin(step * math.tau / RUN_STEPS) if pose in {"run", "duck"} else 0.0
    bob = abs(swing) * 0.8
    low = pose == "duck"
    mouth = {"roar": 3.2, "hit": 2.0, "duck": 0.3}.get(pose, 0.9)

    def at(x: float, y: float) -> tuple[float, float]:
        """Place a point of the 46x34 design on the canvas."""
        if low:
            # Flatten the pose: the body sinks and the head reaches forward.
            y = 31 - (31 - y) * 0.42
        return 2 + x * scale, DINO_GROUND + (y + bob - 31) * scale

    def shape(points, color: RGB) -> None:
        art.polygon([at(x, y) for x, y in points], color)

    def bone(a, b, radius: float, color: RGB, tip: float) -> None:
        art.limb(at(*a), at(*b), radius * scale, color, tip * scale)

    def leg(hip_x: float, sway: float, color: RGB) -> None:
        lift = max(0.0, sway * 3.4)
        if pose == "jump":
            knee, ankle = (hip_x + 4, 22.5), (hip_x + 0.5, 26.5)
        else:
            knee, ankle = (hip_x + 3 + sway * 2.4, 23), (hip_x - 1 + sway * 5, 28.4 - lift)
        bone((hip_x, 18), knee, 3.7, color, 2.3)
        bone(knee, ankle, 1.8, color, 1.3)
        bone((ankle[0], ankle[1] + 1.2), (ankle[0] + 4, ankle[1] + 1.5), 1.2, color, 1)

    tail = 8 + swing * 1.2 + (-2 if pose == "jump" else 0)
    leg(17, -swing, far)
    if look.feature == "sail":
        shape([(8, 13), (12, 3), (19, -1), (25, 3), (27, 10), (18, 12)], look.crest)
        for x, top in ((13, 4), (17, 1), (21, 1)):
            bone((x + 0.8, 11), (x, top), 0.5, mix(look.crest, BLACK, 0.4), 0.4)
    elif look.feature == "ridge":
        shape([(5, 12), (12, 6.5), (20, 5), (28, 2), (30, 8), (18, 13)], look.crest)
    elif look.feature in {"spikes", "feathers"}:
        for x, y in ((8, 11), (12, 10.5), (16, 10), (20, 8.5), (24, 5)):
            shape([(x - 1.6, y + 2), (x - 0.8, y - 2.4), (x + 2, y + 2)], look.crest)
    shape([(0, tail), (9, 12), (17, 10.5), (20, 19), (13, 20.4), (6, 16)], skin)
    if low:
        art.ellipse(*at(19, 16), 8.5 * scale, 4 * scale, skin)
    else:
        art.ellipse(*at(19, 16), 8.8 * scale, 6.2 * scale, skin)
    shape([(18, 11), (27, 4), (33, 9), (27, 20), (20, 21)], skin)
    shape([(27, 12), (31, 9.5), (28, 18), (24, 21.5), (17, 21.8), (20, 18.6)], look.belly)

    nose = 43.5 + look.snout
    top = 1 - look.skull
    if look.feature == "bull_horns":
        shape([(29, top + 1), (30.5, top - 5.5), (33.5, top + 0.5)], look.crest)
        shape([(33, top + 1), (35.5, top - 4.5), (36.5, top + 1)], look.crest)
    elif look.feature in {"crest", "double_crest"}:
        shape([(29, top + 1.5), (32, top - 4.5), (38, top - 2.5), (40, top + 2.5)], look.crest)
        if look.feature == "double_crest":
            shape([(26, top + 2), (27, top - 4.5), (32, top - 3), (33, top + 1.5)], mix(look.crest, BLACK, 0.25))
    elif look.feature == "pompadour":
        shape([(31, top + 1), (28, top - 3), (31, top - 5.5), (37, top - 4), (35, top - 1.5), (37, top + 1)], look.crest)
    elif look.feature == "nose_horn":
        shape([(38, top + 2.5), (40.5, top - 4), (42, top + 3)], look.crest)
    shape([(25, 4), (29, top + 0.4), (36, top + 0.6), (nose - 1, top + 3), (nose, 8.2), (33, 9.4), (26, 10)], skin)
    # Lower jaw, then the open mouth between the jaws.
    shape([(28, 9), (nose - 2, 9.4 + mouth), (nose - 3.5, 11.6 + mouth * 1.2), (30, 12.4 + mouth * 0.7)], skin)
    shape([(31.5, 8.8), (nose - 1, 8.4), (nose - 2.5, 9.6 + mouth), (31.5, 9.8 + mouth * 0.5)], rgb("870000"))
    if pose == "roar":
        shape([(33, 10.5), (nose - 5, 11.4), (34, 12)], rgb("ff5f87"))
    if look.feature == "brow":
        bone((30, top + 1.2), (35, top + 1.4), 1.1, look.crest, 0.8)

    leg(20.5, swing, skin)
    bone((27, 15.5), (30.5, 18), 1.2, far, 1)
    bone((30.5, 18), (33, 16.8), 0.9, far, 0.7)
    for x, y in ((6, 11.6), (10, 12), (14, 11.4), (18, 10.6), (22, 8.4), (25, 5.4)):
        bone((x, y + 0.6), (x + 1, y + 3.6), 0.75, look.stripe, 0.5)
    art.shade(0.24)

    for x in range(round(at(33, 0)[0]), round(at(nose - 1, 0)[0]), 2):
        art.dot(x, at(0, 8.8)[1], WHITE)
    eye_x, eye_y = at(32.4, 4.4)
    if pose == "hit":
        art.dot(eye_x, eye_y, INK)
        art.dot(eye_x + 1, eye_y, INK)
    else:
        art.rect(eye_x, eye_y, 2, 2 if scale > 0.9 else 1, WHITE)
        art.dot(eye_x + 1, eye_y, INK)
    art.dot(at(nose - 2.4, 0)[0], at(0, top + 4)[1], mix(skin, BLACK, 0.6))
    return art.outline().bake()


def _cactus(art: Art, x: float, height: float, arms: bool) -> None:
    green, base = rgb("00af00"), art.height - 1
    art.limb((x, base - height + 2), (x, base + 1), 1.7, green)
    if arms:
        for side, level in ((-3.4, 0.55), (3.4, 0.72)):
            y = base - height * level
            art.limb((x, y + 1.4), (x + side, y + 1.4), 0.8, green)
            art.limb((x + side, y - 2), (x + side, y + 1), 0.9, green)


@lru_cache(maxsize=32)
def hazard(name: str, step: int = 0) -> Sprite:
    """Draw a hazard. The bottom row of the art stands on the ground."""
    if name == "scavenger":
        art = Art(18, 14)
        body, wing = rgb("d75f5f"), rgb("ffaf5f")
        tip = 0.5 if step else 13
        art.polygon([(7, 7), (12.5, tip), (12, 7.5)], mix(wing, BLACK, 0.3))
        art.limb((6, 7), (15.5, 7.6), 1.5, body, 0.6)
        art.polygon([(0.5, 7.6), (4, 5), (7, 5.4), (7, 8.4)], body)
        art.polygon([(4.4, 5.6), (8.5, 2.6), (7, 6)], rgb("ffd700"))
        art.polygon([(7.5, 7), (10, tip), (13.5, 7)], wing)
        art.shade(0.3).dot(4, 5, WHITE)
        return art.outline().bake()

    width, height = {
        "desert_pad": (9, 11), "desert_tall": (12, 16), "desert_stump": (9, 9),
        "fossil_ribs": (12, 12), "fossil_spire": (10, 14), "fossil_heap": (10, 9),
        "basalt_spike": (11, 16), "basalt_vent": (11, 12), "basalt_shards": (11, 12),
    }[name]  # fmt: skip
    art = Art(width, height)
    base, middle = height - 1, width / 2
    if name == "desert_pad":
        _cactus(art, middle, 9, False)
        art.ellipse(2.4, 5, 1.8, 2, rgb("00af00"))
        art.ellipse(6.8, 3.4, 1.7, 1.8, rgb("00af00"))
    elif name == "desert_tall":
        _cactus(art, middle, 14, True)
    elif name == "desert_stump":
        art.rect(2, 3, 5, base - 2, rgb("af5f00"))
        art.polygon([(1, height), (2.5, base - 2), (6.5, base - 2), (8, height)], rgb("af5f00"))
    elif name == "fossil_ribs":
        for x in (2, 5, 8):
            art.limb((x, base + 1), (x - 0.4, 4), 0.8, rgb("ffffd7"))
            art.limb((x - 0.4, 4), (x + 2.4, 1.8), 0.8, rgb("ffffd7"))
        art.limb((1, base - 1), (11, base - 1), 1, rgb("d7d7af"))
    elif name == "fossil_spire":
        art.limb((middle, 4), (middle, base + 1), 1.3, rgb("875f00"))
        for reach, y in ((2.6, 3.5), (3.6, 6.5), (4.4, 10)):
            art.polygon([(middle - reach, y + 2), (middle, y - 3), (middle + reach, y + 2)], rgb("5faf00"))
    elif name == "fossil_heap":
        art.ellipse(middle, base - 1.4, 4.4, 3.6, rgb("d7d7af"))
        art.ellipse(middle - 2, base - 3.6, 2, 2, rgb("ffffd7"))
    elif name == "basalt_spike":
        art.polygon([(0.5, height), (middle - 0.6, 1), (width - 1, height)], rgb("5f5f87"))
        art.polygon([(middle + 0.6, 4), (width - 1, height), (middle + 1, height)], rgb("3a3a5f"))
    elif name == "basalt_vent":
        art.polygon([(0.5, height), (3, 4), (8, 4), (10.5, height)], rgb("5f3a3a"))
    else:
        for x, y in ((2, 4), (5.5, 1), (8.6, 5)):
            art.polygon([(x - 1.8, height), (x, y), (x + 1.9, height)], rgb("8787d7"))
    art.shade(0.3)
    if name == "desert_tall":
        for y in range(4, height, 3):
            art.dot(middle, y, rgb("d7ff87"))
        art.dot(middle - 0.5, 1, rgb("ff5faf"))
    elif name == "desert_stump":
        art.rect(3, 3, 3, 1, rgb("ffd787"))
        art.dot(4, 6, rgb("5f3a00"))
    elif name == "fossil_heap":
        art.rect(2, 4, 2, 1, INK)
        art.rect(5, 6, 2, 1, INK)
    elif name == "basalt_vent":
        for x, y in ((4, 3), (5, 2 + step), (6, 3), (5, 5), (4, 7), (6, 8), (5, 10)):
            art.dot(x, y, rgb("ff8700") if y > 3 else rgb("ffd700"))
    return art.outline().bake()


@dataclass(frozen=True)
class World:
    sky: tuple[str, ...]
    far: str
    near: str
    turf: str
    soil: str
    speck: tuple[str, str]


WORLDS = {
    "scrub": World(("5f87d7", "87afff", "afd7ff", "ffd7af"), "af8787", "d7875f", "ffd787", "d7af5f", ("af875f", "ffffaf")),
    "fossil": World(("5fafd7", "87d7d7", "afffd7", "d7ffd7"), "5f8787", "5faf5f", "5fd75f", "875f5f", ("5f5f00", "afaf5f")),
    "basalt": World(("000000", "00005f", "3a0087", "870087"), "3a1c5f", "262640", "ff5f00", "303030", ("1c1c1c", "d75f00")),
}


@lru_cache(maxsize=6)
def sky(biome: str, columns: int, lines: int, floor: int) -> Frame:
    world = WORLDS[biome]
    frame = Frame(columns, lines)
    bands = [rgb(color) for color in world.sky]
    for y in range(floor):
        level = y / floor * (len(bands) - 0.7)
        for x in range(columns):
            frame.rows[y][x] = xterm(bands[min(len(bands) - 1, int(level + (x + y) % 2 * 0.3))])
    art = Art(columns, frame.height)
    x = columns * 0.8
    if biome == "basalt":
        rng = random.Random(3)
        for _ in range(columns // 2):
            art.dot(rng.randrange(columns), rng.randrange(floor * 2 // 3), rgb(rng.choice(("ffffff", "8a8a8a", "afafff"))))
        art.ellipse(x, 11, 5, 5, rgb("ffffd7"))
        for dx, dy in ((-2, -1), (1, 2), (2, -2)):
            art.dot(x + dx, 11 + dy, rgb("d7d7af"))
    else:
        art.ellipse(x, 11, 5.4, 5.4, rgb("ffffaf"))
        art.ellipse(x, 11, 4, 4, WHITE)
        for cx, cy in ((columns * 0.17, 9), (columns * 0.52, 7)):
            for dx, radius in ((0, 4), (4.5, 4), (-4.5, 3)):
                art.ellipse(cx + dx, cy + abs(dx) / 5, radius, radius * 0.6, WHITE)
    frame.stamp(art.bake(), 0, 0)
    return frame


@lru_cache(maxsize=12)
def scenery(biome: str, layer: str, height: int) -> Sprite:
    """Return one repeating strip of the landscape, ``STRIP`` pixels wide."""
    world = WORLDS[biome]
    art = Art(STRIP, height)
    turn = math.tau / STRIP
    if layer == "far":
        color = rgb(world.far)
        for x in range(STRIP):
            if biome == "scrub":
                wave = math.sin(x * turn * 4) + 0.5 * math.sin(x * turn * 7 + 1)
                top = height - (15 if wave > 0.5 else 9 if wave > -0.2 else 5)
            elif biome == "fossil":
                top = height - 8 - 4 * math.sin(x * turn * 3) - 2 * math.sin(x * turn * 8)
            else:
                slope = abs((x % 80) - 40)
                top = height - max(4, 16 - slope * 0.5) if slope > 3 else height - 14
            for y in range(max(0, int(top)), height):
                art.dot(x, y, mix(color, WHITE, 0.25) if y < top + 1 else color)
        if biome == "basalt":
            for x in range(40, STRIP, 80):
                art.limb((x, height - 14), (x + 3, height - 5), 0.8, rgb("ff5f00"), 0.5)
                art.ellipse(x, height - 15, 3, 1.2, rgb("ffaf00"))
    elif layer == "near":
        color = rgb(world.near)
        for x in range(STRIP):
            top = height - 3 - 2 * math.sin(x * turn * 5 + 2) - math.sin(x * turn * 11)
            for y in range(int(top), height):
                art.dot(x, y, color)
        if biome == "fossil":
            for x in range(6, STRIP, 20):
                tall = 9 + x * 7 % 5
                art.limb((x, height), (x, height - tall), 0.8, rgb("5f3a00"))
                for lift, reach in ((0, 5), (3, 4), (6, 2.6)):
                    y = height - tall + 3 - lift
                    art.polygon([(x - reach, y), (x, y - 4), (x + reach, y)], rgb("008700") if x % 40 < 20 else rgb("00875f"))
    else:
        rng = random.Random(5)
        for y in range(height):
            for x in range(STRIP):
                art.dot(x, y, rgb(world.turf) if y == 0 else rgb(world.soil))
        for _ in range(STRIP // 2):
            art.rect(rng.randrange(STRIP), rng.randrange(1, height), rng.choice((1, 2)), 1, rgb(rng.choice(world.speck)))
    return art.bake()


def landscape(biome: str, columns: int, lines: int, floor: int, distance: float) -> Frame:
    frame = sky(biome, columns, lines, floor).copy()
    for layer, pace, height in (("far", 0.12, 18), ("near", 0.35, 16), ("soil", 1.0, frame.height - floor)):
        strip = scenery(biome, layer, height)
        top = floor if layer == "soil" else floor - height
        for x in range(-int(distance * pace) % STRIP - STRIP, columns, STRIP):
            frame.stamp(strip, x, top)
    return frame


@lru_cache(maxsize=4)
def roar_wave(stage: int) -> Sprite:
    art = Art(20, 26)
    for ring in range(3):
        radius = 5 + ring * 4 + stage
        for degree in range(-38, 39, 3):
            angle = math.radians(degree)
            art.dot(math.cos(angle) * radius, 13 + math.sin(angle) * radius, rgb(("ffffff", "ffff5f", "ffaf00")[ring]))
    return art.bake()
