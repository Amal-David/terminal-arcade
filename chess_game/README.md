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
| `Tab` | Switch between pixel and classic graphics |
| `q` / `Esc` | Quit (`q` only while no move is typed) |

## Board sizes

- 104x47 and larger shows large pixel-art pieces, and 88x39 and larger shows smaller ones.
- 80x24 and larger shows a compact board with chess symbols and letters. Resizing switches between them mid-game.
- Orange edges mark the cursor, blue the selected piece, green a legal destination and yellow the last move.
- The classic look (`Tab`) needs 108x48 for its large board. On its compact board White is upper-case on a solid tile and Black is lower-case. `[ ]` marks the cursor, `< >` the selected piece, `◆` a legal destination and `▁` the last move.

## Notes

- You always play White in v1.
- The engine is local and rule-based; no network or AI API calls are required.
- The engine searches in the background, so `undo`, `new` and quitting work while it thinks.
- Stats are stored locally per difficulty level.

## License

[MIT](../LICENSE)
