<div align="center">

# Terminal Arcade

**Six retro games and three companions for your terminal.**<br>
Pure Python. Zero dependencies. Hooks for Claude Code and Codex.

[![CI](https://github.com/Amal-David/terminal-arcade/actions/workflows/ci.yml/badge.svg)](https://github.com/Amal-David/terminal-arcade/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen)
![macOS and Linux](https://img.shields.io/badge/platform-macOS%20%7C%20Linux-lightgrey)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

![The arcade launcher, listing six games and three companions](assets/screenshots/arcade_launcher.png)

</div>

## Quick start

There is nothing to install. Clone it and play:

```bash
git clone https://github.com/Amal-David/terminal-arcade.git
cd terminal-arcade
python3 -m terminal_arcade
```

Start one directly with `python3 -m terminal_arcade tetris`.

## Games

| | |
|:---:|:---:|
| [![Tetris with a ghost piece, hold slot and three previews](assets/screenshots/tetris_gameplay.png)](tetris_game/README.md)<br>**[Tetris](tetris_game/README.md)**<br>Hold slot, ghost piece, three previews, wall kicks | [![Chess on a pixel-art board](assets/screenshots/chess_gameplay.png)](chess_game/README.md)<br>**[Chess](chess_game/README.md)**<br>Play White against a built-in engine at three levels |
| [![Star Blast, a ship firing at a carrier and enemy craft](assets/screenshots/star_blast_gameplay.png)](star_blast/README.md)<br>**[Star Blast](star_blast/README.md)**<br>Space shooter with bosses, a campaign and endless mode | [![Terminal Kombat, Volt kicking Nyx](assets/screenshots/kombat_gameplay.png)](kombat_game/README.md)<br>**[Terminal Kombat](kombat_game/README.md)**<br>One-on-one fighter whose CPU punishes repeated moves |
| [![Dino Run, a dinosaur jumping over plants](assets/screenshots/dino_gameplay.png)](dino_game/README.md)<br>**[Dino Run](dino_game/README.md)**<br>Endless runner with 10 dinosaurs, 3 biomes and a roar | [![Snake heading for food](assets/screenshots/snake_gameplay.png)](snake_game/README.md)<br>**[Snake](snake_game/README.md)**<br>The Nokia classic, with bonus food and rising speed |

The games draw in pixel art on any terminal with 256 colours, including the Mac's own Terminal. Press `Tab` in any game to switch to the classic text look.

## Companions

### Bookshelf

Browse, search and collect from 983 books across eight genres, with quotes and summaries. [Read more](bookshelf/README.md) · [Website](https://bookshelf-8dz.pages.dev/)

![Bookshelf with the book list on the left and the selected book on the right](assets/screenshots/bookshelf_browse.png)

### Polyglot

Learn a language a phrase at a time. Pick from 70 language pairs, each with at least 250 words and phrases. [Read more](polyglot/README.md) · [Website](https://polyglot-5os.pages.dev/)

![Polyglot's list of language pairs](assets/screenshots/polyglot_pairs.png)

### Wonder

One fact or story a day: funny, heartwarming, weird or inspiring. It works offline too. [Read more](wonder/README.md)

![Wonder's mood menu](assets/screenshots/wonder_moods.png)

## Hooks for Claude Code and Codex

See a book quote, a new phrase or the day's wonder while your coding agent works:

![A Bookshelf quote appearing in a coding session](assets/screenshots/bookshelf_ambient_hook.png)

Run these from the cloned folder. The installer shows what it will change and asks first:

```bash
python3 -m bookshelf.skill.installer install   # or polyglot, or wonder
python3 -m bookshelf.skill.cadence 10          # show one every 10 tool calls
```

- **Claude Code** shows a quote or phrase every few tool calls. **Codex** shows one every few turns, and asks you to trust the hook the first time.
- Wonder appears once a day in each.
- To remove a hook, run the same installer with `uninstall`.

## Get the `arcade` command

To run `arcade`, `tetris` or `bookshelf` from any folder, install with [pipx](https://pipx.pypa.io/):

```bash
pipx install git+https://github.com/Amal-David/terminal-arcade.git
```

Install from GitHub as shown. The `terminal-arcade` package on PyPI is a different project.

<details>
<summary><b>All commands and window sizes</b></summary>

<br>

| Cabinet | After pipx | From the cloned folder | Smallest window |
|---|---|---|---|
| Launcher | `arcade` | `python3 -m terminal_arcade` | 80x24 |
| Dino Run | `dino-run` | `python3 -m dino_game` | 70x20 |
| Snake | `snake-game` | `python3 -m snake_game` | 50x20 |
| Tetris | `tetris` | `python3 -m tetris_game` | 80x24 |
| Chess | `chess-game` | `python3 -m chess_game` | 80x24 (pixel-art pieces: 88x39) |
| Star Blast | `star-blast` | `python3 -m star_blast` | 96x34 |
| Terminal Kombat | `terminal-kombat` | `python3 -m kombat_game` | 118x38 |
| Bookshelf | `bookshelf` | `python3 -m bookshelf` | 80x24 (side-by-side view: 120 wide) |
| Wonder | `wonder` | `python3 -m wonder` | 80x24 |
| Polyglot | `polyglot` | `python3 -m polyglot` | 80x24 |

</details>

<details>
<summary><b>Installation problems</b></summary>

<br>

**`command not found: arcade`** Run `pipx ensurepath`, then open a new terminal.

**`externally-managed-environment`** Homebrew's Python blocks a plain `pip install`. Use pipx as above, or run from the cloned folder.

</details>

## Requirements

- Python 3.10 or newer, on macOS or Linux. Windows is not currently supported.
- Sound plays on macOS only. Every game works without it.

## Contributing

Run the tests with `python3 -m unittest discover -s tests`. Retake the screenshots with `bash videos/vhs/screenshots.sh`, which needs [VHS](https://github.com/charmbracelet/vhs) and ffmpeg.

## License

[MIT](LICENSE)
