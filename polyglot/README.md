# Polyglot

Pick one of 70 language pairs and Polyglot installs a Claude Code + Codex hook that surfaces a phrase from that pair every Nth tool call (Claude Code) or turn (Codex) — letters, vocab, full sentences with pronunciation, at least 250 items per pair (more than 18,000 total). Switching pairs never re-edits the hook entries; only the active-pair config flips, so override is instant.

![Polyglot — Ambient Hook](../assets/screenshots/polyglot_ambient_hook.png)

## Run

```bash
python3 -m polyglot    # or: polyglot
```

All 70 pairs are in one scrolling list: the active pair first, then the ones you used recently, then the rest. Press `/` and type a language name or code (`japanese`, `ja`, `en-ja`) to filter; `Esc` clears the filter. `Enter` opens a pair, `I` installs it as the active hook, and `C` changes how often phrases appear. The list keeps your place when you come back to it. Polyglot needs a window of at least 80x24.

Inside a pair, `Tab` switches category and `Enter` shows the selected phrase in full, with its whole pronunciation and note.

### Recall

Press `R` inside a pair for five cards. Each shows the phrase; `Space` reveals the meaning, pronunciation and note, then press `Y` if you knew it or `N` if you did not. Cards come from phrases the hook has already shown you. If there are fewer than five, it says so and offers to fill up with unseen ones. A phrase you missed is next in line to come back in the hook. `Q` stops at any point.

## Language Pairs

- **English → another language (52 pairs):** major European, Asian, African, and constructed-language options.
- **Another language → English (18 pairs):** reverse-direction learning for widely used source languages.

Each pair covers script/alphabet, numbers and time, core vocab (colors, family, food, drink, body, weather, animals, verbs, adjectives), travel/work phrases, and ~75 everyday sentences — every entry with a pronunciation hint (Hepburn, Revised Romanization, Pinyin, BGN/PCGN, IAST, ALA-LC, or English-friendly stress hints).

## Ambient Hook

The hook entries always point at `polyglot/skill/hook.py`. On each fire it reads the active pair from polyglot's config, picks a phrase, and emits a `systemMessage`:

```
🌍 hola  [oh-LAH]
   — "hello" (English → Spanish)
   [1/264 unique phrases shown]
```

A phrase becomes due again 5 displays after you first see it, then 20, then 60. At most one display in three is a due phrase; the others are phrases you have not seen yet or, once you have seen them all, the ones that have waited longest. More phrases come due than that limit lets through, so while there are unseen phrases only some of them come back on schedule and the rest wait. Progress is kept for each pair, so you can switch away and back without losing it.

### Installing via the TUI

Open polyglot, pick a pair, press `I`. The installer:

1. Shows the current active pair (if any) and which target it's replacing.
2. Reports whether the Claude and Codex hooks are already installed.
3. For each host, prints a unified diff of the proposed change.
4. Prompts for confirmation (`y/N`) before writing.
5. If a settings file is malformed or can't be written, changes nothing and prints the entry to add by hand.

Switch pairs any time by reopening polyglot and picking a different one — no further confirmation needed since the hook entries are already wired. Pressing `P` inside a pair prints the entries without changing the active pair.

### CLI Installer

```bash
python3 -m polyglot.skill.installer install --pair en-es  # both hosts; shows a diff and asks first
python3 -m polyglot.skill.installer install --codex-only  # or --claude-only
python3 -m polyglot.skill.installer install --print       # print the entries, write nothing
python3 -m polyglot.skill.installer status                # show active pair + hook state
python3 -m polyglot.skill.installer set-pair en-ja        # switch pair without re-installing
python3 -m polyglot.skill.installer uninstall             # removes only Polyglot's entries
```

Add `--yes` to skip the confirmation. The installer leaves the rest of each file as it is, keeps a one-time backup beside it (`.polyglot.bak`), and updates an entry that points at an old clone. If you move the clone, run `install` again: until then the hook does nothing.

| Host | Event | Fires | Written to |
|------|-------|-------|------------|
| Claude Code | `PostToolUse` | every 5th tool call | `~/.claude/settings.json` |
| Codex | `Stop` | every 5th turn (one finished response) | `~/.codex/hooks.json` (or under `$CODEX_HOME`) |

**Claude Code:** restart it to load the hook.

**Codex:** the next time you start `codex` it says "Hooks need review". Choose *Review hooks* to read the command, or *Trust all and continue*; until you do, Codex skips the hook. `/hooks` opens the same screen later. Codex tracks trust by position in the list, so after an uninstall it can ask about the hooks listed below the removed one again.

Earlier versions used Codex's `notify` setting, which never fired. `install` and `uninstall` remove that line from `config.toml` if it points at our old `codex_notify.py`, and never touch a `notify` of your own.

### Codex Desktop plugin

The standalone plugin (skill + its own Stop hook) is an alternative for Codex Desktop:

```bash
codex plugin marketplace add Amal-David/polyglot
codex plugin add polyglot@polyglot
```

Restart Codex Desktop after installing. Use the plugin or this hook, not both: while the plugin is enabled in `config.toml`, `install` skips the Codex hook and says so.

## Cadence

```bash
python3 -m polyglot.skill.cadence              # show current
python3 -m polyglot.skill.cadence 10           # Claude: every 10th tool call
python3 -m polyglot.skill.cadence 20 --codex   # Codex: every 20th turn
python3 -m polyglot.skill.cadence 10 --both    # both
```

## Troubleshooting

**No phrases appearing** — `python3 -m polyglot.skill.installer status` should show an active pair and `installed` for the host you use. The hook fires every 5th tool call or turn by default. In Codex, check `/hooks`: an untrusted hook is skipped.

**Want to switch language without re-confirming the hook change** — open polyglot and pick a new pair (the active pair flips silently), or run `python3 -m polyglot.skill.installer set-pair en-ja`.

**Running Bookshelf's hook too?** Each cabinet keeps its own independent counter, so with both installed you can occasionally get a phrase and a quote at the same time. Raise either cadence if that's too chatty.

## License

[MIT](../LICENSE)
