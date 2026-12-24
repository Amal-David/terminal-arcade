"""Pixel-art ships, explosions and deep space for Star Blast."""

from __future__ import annotations

import math
import random
from functools import lru_cache

from terminal_arcade.pixels import BLACK, INK, RGB, WHITE, Art, Frame, Sprite, mix, rgb, xterm

NEBULAE = (("5f005f", "00005f"), ("00005f", "005f5f"), ("5f0000", "5f005f"))
PLANET_RADIUS = 10
PLANETS = (("d7875f", "ffaf87"), ("5f87d7", "afd7ff"), ("af5f5f", "ffaf00"))


@lru_cache(maxsize=8)
def player(thrust: int) -> Sprite:
    art = Art(17, 16)
    hull, wing, tip = rgb("d7d7d7"), rgb("0087ff"), rgb("ff5f00")
    art.polygon([(6.4, 6), (1.5, 10.5), (1.5, 12.5), (6.4, 11.6)], wing)
    art.polygon([(10.6, 6), (15.5, 10.5), (15.5, 12.5), (10.6, 11.6)], wing)
    art.polygon([(8.5, 0.5), (11, 5), (11, 12.6), (6, 12.6), (6, 5)], hull)
    art.rect(1, 8, 1, 5, tip)
    art.rect(15, 8, 1, 5, tip)
    art.shade(0.3)
    art.ellipse(8.5, 6.2, 1.5, 2.3, rgb("00d7ff"))
    art.dot(8, 5, WHITE)
    art.outline()
    flame = 2 + thrust % 2
    art.rect(7, 13, 3, flame, rgb("ff8700"))
    art.rect(8, 13, 1, flame - 1, rgb("ffffaf"))
    return art.bake()


@lru_cache(maxsize=32)
def enemy(kind: str, step: int, hurt: bool = False) -> Sprite:
    if kind == "debris":
        art = Art(11, 9)
        rock = rgb("87875f")
        points = [(1, 4), (3, 1.4), (6.6, 1), (9.6, 3), (9.8, 6), (7, 7.8), (3, 7.6), (1.2, 6)]
        if step % 2:
            points = [(11 - x, y) for x, y in points]
        art.polygon(points, rock)
        art.shade(0.35)
        for x, y in ((3 + step % 3, 3), (7 - step % 2, 5)):
            art.rect(x, y, 2, 1, mix(rock, BLACK, 0.45))
    elif kind == "scout":
        art = Art(11, 9)
        art.polygon([(5.5, 8), (1, 1.6), (4, 2.6), (7, 2.6), (10, 1.6)], rgb("d70000"))
        art.rect(1, 1, 1, 5, rgb("ff5f5f"))
        art.rect(9, 1, 1, 5, rgb("ff5f5f"))
        art.shade(0.35)
        art.rect(5, 3, 1, 2, rgb("ffff00"))
    elif kind == "zigzag":
        art = Art(11, 9)
        art.ellipse(5.5, 4, 2.6, 3, rgb("5faf00"))
        droop = 6.5 if step % 2 else 2
        art.polygon([(4, 3), (0.8, droop), (4, 5.6)], rgb("87d700"))
        art.polygon([(7, 3), (10.2, droop), (7, 5.6)], rgb("87d700"))
        art.shade(0.3)
        art.dot(4, 4, rgb("ff5fff"))
        art.dot(6, 4, rgb("ff5fff"))
    elif kind == "turret":
        art = Art(13, 10)
        art.polygon([(3, 1), (10, 1), (12, 4), (10, 7), (3, 7), (1, 4)], rgb("8787af"))
        art.rect(5, 6, 3, 3, rgb("5f5f87"))
        art.shade(0.35)
        art.ellipse(6.5, 4, 1.9, 1.7, rgb("ff8700") if step % 2 else rgb("ff0000"))
        art.dot(6, 3, WHITE)
    else:
        art = Art(22, 15)
        plate, trench = rgb("8787af"), rgb("5f5f87")
        art.polygon([(1, 5), (6, 1.4), (16, 1.4), (21, 5), (18.6, 10), (13.6, 9), (11, 13.6), (8.4, 9), (3.4, 10)], plate)
        art.polygon([(6, 3), (16, 3), (13, 8), (9, 8)], trench)
        art.shade(0.35)
        glow = rgb("ff5f00") if step % 2 else rgb("ffaf00")
        art.rect(3, 6, 2, 2, glow)
        art.rect(17, 6, 2, 2, glow)
        art.ellipse(11, 5.4, 2.4, 2, rgb("ff005f"))
        art.dot(10, 4, WHITE)
    if hurt:
        art.tint(WHITE, 0.6)
    return art.outline().bake()


@lru_cache(maxsize=48)
def blast(kind: str, stage: int) -> Sprite:
    """Return one of six stages of an explosion."""
    size = {"spark": 3, "enemy": 7, "player": 12, "boss": 16}[kind]
    art = Art(size * 2 + 2, size * 2 + 2)
    middle, grow = size + 1, size * (0.35 + stage * 0.13)
    if kind == "spark":
        for angle in range(0, 360, 60):
            turn = math.radians(angle + stage * 12)
            art.dot(middle + math.cos(turn) * grow, middle + math.sin(turn) * grow, rgb("ffff5f"))
        return art.bake()
    rng = random.Random(size)
    for heat, color in ((1.0, "d70000"), (0.78, "ff5f00"), (0.55, "ffaf00"), (0.32, "ffffaf")):
        if stage > 1 + heat * 4:
            continue
        for _ in range(9):
            turn, out = rng.random() * math.tau, rng.uniform(0.2, 0.62) * grow
            radius = max(0.6, grow * heat * 0.45 * (1 - stage * 0.12))
            art.ellipse(middle + math.cos(turn) * out, middle + math.sin(turn) * out, radius, radius, rgb(color))
    for spark in range(8):
        turn = spark * math.tau / 8 + 0.3
        art.dot(middle + math.cos(turn) * grow * 1.15, middle + math.sin(turn) * grow * 1.15, rgb("ffff87"))
    return art.bake()


@lru_cache(maxsize=2)
def bolt(friendly: bool) -> Sprite:
    art = Art(3, 4)
    if friendly:
        art.rect(1, 0, 1, 4, rgb("5fffff"))
        art.dot(1, 0, WHITE)
    else:
        art.ellipse(1.5, 2, 1.5, 1.5, rgb("ff5f00"))
        art.dot(1, 1, rgb("ffffaf"))
    return art.bake()


def planet_center(columns: int, height: int) -> tuple[float, float]:
    return columns * 0.86, height * 0.3


@lru_cache(maxsize=6)
def space(columns: int, lines: int, stage: int) -> Frame:
    frame = Frame(columns, lines)
    rng = random.Random(stage + 9)
    clouds = [[0.0] * columns for _ in range(frame.height)]
    for _ in range(9):
        cx, cy, reach = rng.uniform(0, columns), rng.uniform(0, frame.height), rng.uniform(9, 20)
        for y in range(max(0, int(cy - reach)), min(frame.height, int(cy + reach))):
            for x in range(max(0, int(cx - reach * 1.7)), min(columns, int(cx + reach * 1.7))):
                away = math.hypot((x - cx) / 1.7, y - cy) / reach
                if away < 1:
                    clouds[y][x] += (1 - away) * 0.6
    # An ordered dither fades the clouds into black without banding.
    grid = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
    bright, dim = (xterm(rgb(color)) for color in NEBULAE[stage % 3])
    for y, row in enumerate(clouds):
        for x, density in enumerate(row):
            threshold = (grid[y % 4][x % 4] + 1) / 17
            if density - 0.45 > threshold * 0.8:
                frame.rows[y][x] = bright
            elif density > threshold:
                frame.rows[y][x] = dim
    art = Art(columns, frame.height)
    base, band = (rgb(color) for color in PLANETS[stage % 3])
    (cx, cy), radius = planet_center(columns, frame.height), PLANET_RADIUS
    art.ellipse(cx, cy, radius, radius, mix(base, BLACK, 0.5))
    art.ellipse(cx - 1.5, cy - 1.2, radius - 1.8, radius - 1.8, base)
    for offset in (-5, -1, 3):
        half = math.sqrt((radius - 2) ** 2 - offset**2) - 1
        art.rect(cx - 1.5 - half, cy + offset, int(half * 1.7), 1, band)
    frame.stamp(art.bake(), 0, 0)
    return frame


@lru_cache(maxsize=2)
def stars(columns: int, height: int) -> tuple[tuple[int, int, int, int], ...]:
    """Return (x, y, speed, colour) for every star."""
    rng = random.Random(1)
    shades: tuple[RGB, ...] = (rgb("585858"), rgb("a8a8a8"), rgb("ffffff"))
    picks = [(rng.randrange(columns), rng.randrange(height), rng.randrange(3)) for _ in range(columns * height // 110)]
    return tuple((x, y, speed + 1, xterm(shades[speed])) for x, y, speed in picks)


@lru_cache(maxsize=1)
def life() -> Sprite:
    art = Art(5, 4)
    art.pattern(0, 0, ("  #  ", " ### ", "#####", "#   #"), {"#": rgb("5fd7ff")})
    return art.bake()
