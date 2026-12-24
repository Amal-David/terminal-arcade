"""Pixel-art chess pieces."""

from __future__ import annotations

from functools import lru_cache

from terminal_arcade.pixels import INK, WHITE, Art, Sprite, rgb

LARGE = {
    "P": (
        "    ##    ",
        "   ####   ",
        "   ####   ",
        "    ##    ",
        "   ####   ",
        "   ####   ",
        "  ######  ",
        " ######## ",
    ),
    "R": (
        " ## ## ## ",
        " ######## ",
        "  ######  ",
        "   ####   ",
        "   ####   ",
        "   ####   ",
        "  ######  ",
        " ######## ",
    ),
    "N": (
        "    # #   ",
        "   #####  ",
        "  ##o#### ",
        " ######## ",
        " ##  #### ",
        "    ####  ",
        "   #####  ",
        " ######## ",
    ),
    "B": (
        "    ##    ",
        "   ##o#   ",
        "  ##o###  ",
        "  ######  ",
        "   ####   ",
        "    ##    ",
        "   ####   ",
        " ######## ",
    ),
    "Q": (
        "*   **   *",
        "#   ##   #",
        "##  ##  ##",
        "### ## ###",
        " ######## ",
        "  *#**#*  ",
        "  ######  ",
        " ######## ",
    ),
    "K": (
        "    **    ",
        "  ******  ",
        "    **    ",
        " ### #### ",
        "##########",
        " ######## ",
        "  *#**#*  ",
        " ######## ",
    ),
}
SMALL = {
    "P": ("       ", "  ##   ", " ####  ", "  ##   ", " ####  ", "###### "),
    "R": ("# ## # ", "###### ", " ####  ", " ####  ", " ####  ", "###### "),
    "N": ("  # #  ", " ##### ", "##o####", "#  ### ", "  #### ", " ##### "),
    "B": ("  ##   ", " ##o#  ", " #o##  ", " ####  ", "  ##   ", "###### "),
    "Q": ("*  *  *", "## # ##", " ##### ", " ##### ", " *#*#* ", "#######"),
    "K": ("   *   ", "  ***  ", "## * ##", "#######", " *#*#* ", "#######"),
}


@lru_cache(maxsize=32)
def piece(kind: str, small: bool) -> Sprite:
    white = kind.isupper()
    body, side, glint, rim = (
        (rgb("ffffff"), rgb("bcbcbc"), rgb("ffffff"), rgb("5f3a00"))
        if white
        else (rgb("444444"), rgb("262626"), rgb("8a8a8a"), rgb("080808"))
    )
    rows = (SMALL if small else LARGE)[kind.upper()]
    art = Art(len(rows[0]) + 2, len(rows) + 2)
    art.pattern(1, 1, rows, {"#": body, "o": INK if white else WHITE, "*": rgb("ffaf00")})
    for y, row in enumerate(rows):
        for x, key in enumerate(row):
            if key != "#":
                continue
            if row[x + 1 : x + 2] in ("", " "):
                art.dot(x + 1, y + 1, side)
            elif x == 0 or row[x - 1] == " ":
                art.dot(x + 1, y + 1, glint)
    return art.outline(rim).bake()
