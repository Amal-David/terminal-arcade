#!/usr/bin/env python3
"""Hold one mid-game frame on screen for the README screenshots.

The board is set up here, but every frame is drawn by the game's own renderer.
Any key quits. Nothing is saved and no sound is played.

Usage: stage.py tetris|snake|snake_over|star_blast|dino|dino_over|kombat
"""

from __future__ import annotations

import curses
import random
import sys
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from terminal_arcade import pixels
from terminal_arcade.ui import prepare_screen


def tetris(stdscr):
    from tetris_game import game

    rng = random.Random(4)
    state = game.GameState(board=game.empty_board(), high_score=48200)
    game.fill_queue(state, rng)
    state.next_kind = game.pop_next_kind(state, rng)
    game.start_game(state, rng)
    state.score, state.lines, state.level, state.held_kind = 31400, 46, 5, "I"
    state.current = game.Piece("T", x=4, y=5)
    rows = ["J.........", "JJJ....SS.", "LLLOO.SSZZ", "LTTOOI.ZZJ", "TTSSJI.LLJ", "SSZJJIOOLJ", "TZZLJIOO.I"]
    for y, row in enumerate(rows, game.BOARD_H - len(rows)):
        state.board[y] = [None if ch == "." else ch for ch in row]
    return lambda: game.render(stdscr, state, game.init_colors())


def snake(stdscr, dead=False):
    from snake_game import game

    grid_w, grid_h = game.compute_grid_size(*stdscr.getmaxyx())
    state = game.new_game(420, grid_w, grid_h)
    x, y = grid_w // 2 + 3, grid_h // 2 - 2
    body = [(x, y)]
    for dx, dy, steps in ((-1, 0, 8), (0, 1, 4), (1, 0, 11), (0, 1, 3), (-1, 0, 15), (0, -1, 6)):
        for _ in range(steps):
            x, y = x + dx, y + dy
            body.append((x, y))
    head = body[0]
    state.snake, state.started, state.score = body, True, 340
    state.food, state.bonus_food, state.bonus_timer = (head[0] + 6, head[1]), (head[0] - 13, head[1] - 3), 90
    state.is_dead, state.death_anim_frame = dead, 99
    return lambda: game.render(stdscr, state, game.init_colors())


def star_blast(stdscr):
    from star_blast import game

    height, width = stdscr.getmaxyx()
    _, _, field_w, field_h = game.compute_playfield(height, width)
    rng = random.Random(11)
    state = game.GameState(selected_mode=game.MODE_ENDLESS, endless_high_score=9400)
    game.start_game(state, field_w)
    state.score, state.endless_wave, state.banner_timer, state.frame_count = 1260, 8, 0, 90
    for kind, x, y in (
        ("carrier", 33, 2), ("scout", 8, 6), ("zigzag", 66, 8), ("turret", 20, 11),
        ("debris", 72, 17), ("scout", 53, 14), ("debris", 6, 19),
    ):
        enemy = game.spawn_enemy(kind, field_w, field_h, rng)
        enemy.x, enemy.y = float(x), float(y)
        state.enemies.append(enemy)
    state.player_x = 38
    state.bullets = [game.Bullet(44.0, float(y), -1.0, True) for y in (11, 14, 17, 20)]
    state.enemy_bullets = [game.Bullet(float(x), float(y), 1.0, False) for x, y in ((24, 17), (68, 13))]
    game.spawn_visual_effect(state, "enemy", 54.0, 14.0)
    return lambda: game.render(stdscr, state, game.init_colors())


def snake_over(stdscr):
    return snake(stdscr, dead=True)


def dino_over(stdscr):
    return dino(stdscr, dead=True)


def dino(stdscr, dead=False):
    from dino_game import game

    width = stdscr.getmaxyx()[1]
    state = game.GameState(high_score=1840)
    state.started, state.score, state.frame_count, state.running_frames = True, 1265, 400, 400
    state.current_biome = game.biome_for_score(state.score)
    state.banner_timer = 0
    state.roar_charge = game.ROAR_CHARGE_MAX * 0.7
    state.is_jumping, state.dino_y, state.dino_vy = True, -6.0, 0.0
    rng = random.Random(3)
    game.spawn_obstacle_group(state, 26, rng)
    game.spawn_obstacle_group(state, width - 34, rng)
    if dead:
        state.is_dead, state.is_jumping, state.dino_y = True, False, 0.0
    game.init_colors()
    return lambda: game.render(stdscr, state, MagicMock(muted=False))


def kombat(stdscr):
    from kombat_game import game

    state = game.new_match(0)
    state.player.x, state.enemy.x = 38, 64
    state.player.wins, state.round_number = 1, 2
    state.player.health, state.enemy.health = 96, 58
    state.player.meter, state.enemy.meter = 64, 38
    state.round_frames_left = 41 * game.FPS
    game.start_attack(state, "player", "kick")
    return lambda: game.render_game(stdscr, state, game.init_colors())


def main(stdscr) -> None:
    prepare_screen()
    pixels.start(curses.has_colors())
    draw = globals()[sys.argv[1]](stdscr)
    draw()
    stdscr.getch()


if __name__ == "__main__":
    curses.wrapper(main)
