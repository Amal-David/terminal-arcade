# Chess

Terminal chess for the arcade launcher with a built-in rule-based engine, three difficulty levels, and a pixel-art board that fits the terminal.

## Run

```bash
# From the repo root
python3 -m chess_game

# Or install and run anywhere
pip install -e .
chess-game
```

## Controls

| Key / Command | Action |
|---|---|
| `Left` / `Right` on title | Change difficulty |
| `1` / `2` / `3` on title | Select Easy / Medium / Hard |
| `Enter` | Start a game |
| `Arrow keys` | Move the board cursor |
| `Space` / `Enter` | Select a piece or destination square |
| `x` / `Backspace` | Clear the selected square (while no move is typed) |
| `e2e4` | Play a move in UCI form |
| `e7e8q` | Promote to a queen |
| `undo` | Undo the last full turn |
| `new` | Start over |
| `resign` | Concede |
| `q` / `Esc` | Quit (`q` only while no move is typed) |

## Board sizes

- 108x48 and larger shows the pixel-art board.
- 80x24 and larger shows a compact board, and resizing switches between them mid-game.
- On the compact board White is upper-case on a solid tile and Black is lower-case. `[ ]` marks the cursor, `< >` the selected piece, `◆` a legal destination and `▁` the last move.

## Notes

- You always play White in v1.
- The engine is local and rule-based; no network or AI API calls are required.
- The engine searches in the background, so `undo`, `new` and quitting work while it thinks.
- Stats are stored locally per difficulty level.

## License

[MIT](../LICENSE)
