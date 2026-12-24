# The Bookshelf

A terminal book discovery and collection manager — 983 curated books across 8 genres, 2,539 quotes with context tags, and an ambient hook that surfaces a quote while you code with Claude Code or Codex.

![Browse](../assets/screenshots/bookshelf_browse.png)

## Ambient Hook

A hook that surfaces a quote inline while you code with Claude Code or Codex. In Claude Code the quote is matched to the tool call it follows.

![Ambient Quote Hook](../assets/screenshots/bookshelf_ambient_hook.png)

**Requirements:** Python 3.10+. Run the commands from the clone; `pip install -e .` is only needed for the `bookshelf` terminal command.

```bash
python3 -m bookshelf.skill.installer install                 # both hosts; shows a diff and asks first
python3 -m bookshelf.skill.installer install --codex-only    # or --claude-only
python3 -m bookshelf.skill.installer install --print         # print the entries, write nothing
python3 -m bookshelf.skill.installer status
python3 -m bookshelf.skill.installer uninstall               # removes only Bookshelf's entries
```

Add `--yes` to skip the confirmation. The installer leaves the rest of each file as it is, keeps a one-time backup beside it (`.bookshelf.bak`), and updates an entry that points at an old clone. If you move the clone, run `install` again: until then the hook does nothing.

| Host | Event | Fires | Written to |
|------|-------|-------|------------|
| Claude Code | `PostToolUse` | every 5th tool call | `~/.claude/settings.json` |
| Codex | `Stop` | every 5th turn (one finished response) | `~/.codex/hooks.json` (or under `$CODEX_HOME`) |

**Claude Code:** restart it to load the hook.

**Codex:** the next time you start `codex` it says "Hooks need review". Choose *Review hooks* to read the command, or *Trust all and continue*; until you do, Codex skips the hook. `/hooks` opens the same screen later. Codex tracks trust by position in the list, so after an uninstall it can ask about the hooks listed below the removed one again.

Earlier versions used Codex's `notify` setting, which never fired. `install` and `uninstall` remove that line from `config.toml` if it points at our old `codex_notify.py`, and never touch a `notify` of your own.

> Running Polyglot's hook too? Each cabinet keeps its own independent counter, so with both installed you can occasionally get a quote and a phrase at the same time. Raise either cadence if that's too chatty.

### Codex Desktop plugin

The standalone plugin (skill + its own Stop hook) is an alternative for Codex Desktop:

```bash
codex plugin marketplace add Amal-David/bookshelf
codex plugin add bookshelf@bookshelf
```

Restart Codex Desktop after installing. Use the plugin or this hook, not both: while the plugin is enabled in `config.toml`, `install` skips the Codex hook and says so.

### Recall the last quote

```bash
python3 -m bookshelf.skill.recall           # print the last quote the hook showed
python3 -m bookshelf.skill.recall --save    # print it and save it to the Quotes tab
```

Only quotes shown since this command was added can be recalled; until the hook has shown one, it says so and exits with status 1.

### Cadence

```bash
python3 -m bookshelf.skill.cadence              # show current
python3 -m bookshelf.skill.cadence 10           # Claude: every 10th tool call
python3 -m bookshelf.skill.cadence 20 --codex   # Codex: every 20th turn
python3 -m bookshelf.skill.cadence 10 --both    # both
```

### Configuration

Config file locations:

| Platform | Path |
|----------|------|
| macOS | `~/Library/Application Support/bookshelf/config.json` |
| Linux | `~/.local/share/bookshelf/config.json` |

```json
{
  "quote_cadence": 5,
  "codex_quote_cadence": 5,
  "context_matching": true
}
```

| Setting | Default | Description |
|---------|---------|-------------|
| `quote_cadence` | 5 | Claude Code: show a quote every Nth tool call |
| `codex_quote_cadence` | 5 | Codex: show a quote every Nth turn |
| `context_matching` | true | Claude Code: match quotes to the tool call |

Each host has its own counter. The quote history is shared, so a quote seen in one is not repeated in the other until the unseen ones run out.

When context matching is on, the hook looks for keywords in the tool name, the shell command, and the file path inside your project to pick a relevant quote. Codex quotes are not matched: a finished turn carries only the closing message, and ordinary prose hits too many keywords to mean anything.

| Coding context | Quote tags |
|----------------|------------|
| Debugging, fixing | perseverance, resilience, patience |
| Building, creating | creativity, ambition, innovation |
| Testing | discipline, focus, perseverance |
| Shipping, deploying | courage, risk, ambition |
| Refactoring | simplicity, growth, change |

### Troubleshooting

**No quotes appearing** — run `python3 -m bookshelf.skill.installer status`; both hosts should say `installed`. The hook shows a quote every 5th tool call or turn by default, so use a few first. In Codex, check `/hooks`: an untrusted hook is skipped.

**Quotes aren't matching context** — ensure `context_matching` is `true` in your config (it is by default). Codex quotes are never matched.

## Run the Library

```bash
# From the repo root
python3 -m bookshelf

# Or install and run anywhere
pip install -e .
bookshelf
```

In a window at least 120 columns wide, the shelf shows the selected book beside the list: its genres, your marks, a quote and the summary. Narrower windows, down to 80x24, show the list alone.

## Controls

| Key | Action |
|---|---|
| `Up` / `Down` / `j` / `k` | Navigate books |
| `Enter` / `Right` | Open selected book |
| `Esc` | Back / Quit (works on every screen) |
| `q` | Back / Quit (in Search, `q` types into the query) |
| `PgUp` / `PgDn` | Page up / down (lists and book detail) |
| `Tab` / `Shift+Tab` | Cycle genre filter or collection tabs |
| `/` | Search |
| `c` | Open collection |
| `r` | Pick a random book |
| `f` | Toggle favorite |
| `Left` / `Right` / `n` / `p` | Browse quotes (detail screen) |
| `m` | Mark as read, press again to unmark (detail screen) |
| `w` | Want to read, press again to unmark (detail screen) |
| `y` | Copy the shown quote (detail screen) |
| `s` | Save or remove the selected quote (Quotes tab) |
| `?` | Show help overlay |

## Screens

### Shelf (Main Browse)

Browse all 983 books filtered by genre. Genre tabs at the top cycle through All plus each of the 8 genres, with per-genre counts. A book that belongs to several genres is listed in each.

### Book Detail

View a book's summary, mood tags, and quotes. Scroll through quotes with left/right arrows. Mark books as favorites, read, or want-to-read.

`y` copies the shown quote with its author and title. On a local Mac it uses `pbcopy` and reports whether that worked. Over SSH and on Linux it sends the quote to your terminal with the OSC 52 escape sequence; terminals do not confirm it, and some ignore it (tmux needs `set -g set-clipboard on`).

![Book Detail](../assets/screenshots/bookshelf_detail.png)

### Search

Live search over title, author, genre, mood, year and summary. Every word must match, in any order, and accents are optional: `orwell 1984`, `marquez`, `rainy`. A book with that title comes first, then other title and author matches, then genre, mood and year, then summaries. Part of a word is enough in titles and authors; elsewhere type the start of the word.

### Collection

Manage your reading lists across five tabs:

- **Favorites** — Books you've hearted
- **Read** — Books you've finished
- **Want to Read** — Your wishlist
- **Quotes** — The last 20 quotes the ambient hook showed, and the ones you saved
- **Stats** — Books explored, quotes seen, and library totals

## Library

983 books across 8 genres. The counts add up to more than 983 because 93 books belong to more than one genre:

| Genre | Books | Icon |
|---|---|---|
| Fiction | 189 | ✦ |
| Science | 158 | ◎ |
| Motivation | 132 | ★ |
| Philosophy | 145 | ◇ |
| History | 120 | ▣ |
| Psychology | 147 | ◈ |
| Startup | 106 | ◆ |
| Romance | 83 | ♥ |

Each book includes mood tags (e.g. "hustle mode", "cozy night", "fresh start") and the quote catalog has 2,539 quotes with context tags.

## Persistence

Reading lists, saved quotes and stats are saved to `state.json`, and optional preferences to `config.json`, in the same per-platform directory:

| Platform | Path |
|----------|------|
| macOS | `~/Library/Application Support/bookshelf/` |
| Linux | `~/.local/share/bookshelf/` |

## License

[MIT](../LICENSE)
