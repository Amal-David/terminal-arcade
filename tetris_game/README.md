# Tetris

Classic endless Tetris for the terminal arcade with hold, a ghost piece, three next-piece previews, standard wall kicks, level-based speed-up, and persistent high scores.

![Gameplay](../assets/screenshots/tetris_gameplay.png)

## Run

```bash
# From the repo root
python3 -m tetris_game

# Or install and run anywhere
pip install -e .
tetris
```

## Controls

| Key | Action |
|---|---|
| `Left` / `A` | Move left |
| `Right` / `D` | Move right |
| `Down` / `S` | Soft drop (does not lock) |
| `Space` | Hard drop and lock |
| `Up` / `X` | Rotate clockwise |
| `Z` | Rotate counterclockwise |
| `C` | Hold / swap, once per piece |
| `P` | Pause / Resume |
| `Enter` / `Space` | Start / Restart |
| `Tab` | Switch between pixel and classic graphics |
| `Q` / `Esc` | Quit |

## Gameplay

- Endless marathon on a `10x20` board
- Standard 7-bag randomizer
- Fits an `80x24` terminal (minimum `72x24`)
- Three next-piece previews, one hold slot, and a ghost (`░░`) showing where the piece will land
- A landed piece locks after about half a second; each move or rotation restarts that delay, up to 15 times per piece
- Holding `Down` stops at the next piece; release it and press again to keep dropping
- Standard wall kicks
- Level increases every 10 cleared lines
- Top-out ends the run

## Scoring

- Single: `100 x level`
- Double: `300 x level`
- Triple: `500 x level`
- Tetris: `800 x level`
- Soft drop: `+1` per row
- Hard drop: `+2` per row

High score is stored locally in `tetris-game/high_score.json` under your platform app-data directory.

![Title Screen](../assets/screenshots/tetris_title.png)

## License

[MIT](../LICENSE)
