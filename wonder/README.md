# Wonder

Pick a mood — funny, heartwarming, weird, or inspiring — and pull one fresh fact or story from the internet for the day. Caches the day's pick so re-opens are instant, falls back to a bundled curated set when offline, and lets you save anything that landed for later. Zero external dependencies — uses stdlib `urllib` and free public sources (icanhazdadjoke, uselessfacts, Good News Network, Reasons to be Cheerful).

## Run

```bash
python3 -m wonder    # or: wonder
```

## Controls

| Key | Action |
|-----|--------|
| `↑` / `↓` or `j` / `k` | Navigate moods |
| `Enter` | Pull today's wonder for this mood |
| `R` | Force-refresh (fetch new content mid-day; offline, another bundled story) |
| `s` | Save the current wonder to favorites |
| `F` | View saved wonders |
| `q` / `Esc` | Quit |

**From your session** — once a hook has shown a story, the app lists it above the moods with its date. `Enter` opens the full story and `s` saves it. The row holds the last story shown when you opened the app.

## Ambient Hook

The Wonder cabinet doubles as an ambient hook for Claude Code and Codex. Once a day in each (by default) you'll get one fresh fact or story surfaced inline while you work. The hook never touches the network directly — it reads whatever the Wonder app has cached for today, or falls back to a bundled curated pick if nothing's cached yet. Open the cabinet (`python3 -m wonder`) any time to pre-warm the next pick.

**Requirements:** Python 3.10+. Run the commands from the clone.

```bash
python3 -m wonder.skill.installer install                 # both hosts; shows a diff and asks first
python3 -m wonder.skill.installer install --codex-only    # or --claude-only
python3 -m wonder.skill.installer install --print         # print the entries, write nothing
python3 -m wonder.skill.installer status
python3 -m wonder.skill.installer uninstall               # removes only Wonder's entries
```

Add `--yes` to skip the confirmation. The installer leaves the rest of each file as it is, keeps a one-time backup beside it (`.wonder.bak`), and updates an entry that points at an old clone. If you move the clone, run `install` again: until then the hook does nothing.

| Host | Event | Fires | Written to |
|------|-------|-------|------------|
| Claude Code | `PostToolUse` | on the first tool call each day | `~/.claude/settings.json` |
| Codex | `Stop` | after the first turn each day | `~/.codex/hooks.json` (or under `$CODEX_HOME`) |

**Claude Code:** restart it to load the hook.

**Codex:** the next time you start `codex` it says "Hooks need review". Choose *Review hooks* to read the command, or *Trust all and continue*; until you do, Codex skips the hook. `/hooks` opens the same screen later. Codex tracks trust by position in the list, so after an uninstall it can ask about the hooks listed below the removed one again.

Earlier versions used Codex's `notify` setting, which never fired. `install` and `uninstall` remove that line from `config.toml` if it points at our old `codex_notify.py`, and never touch a `notify` of your own.

## Cadence

`daily` is the default, counted separately for each host. A number means every Nth tool call in Claude Code and every Nth turn in Codex. Switch with the CLI:

```bash
python3 -m wonder.skill.cadence                  # show current
python3 -m wonder.skill.cadence daily            # Claude: once per day (default)
python3 -m wonder.skill.cadence 5                # Claude: every 5th tool call
python3 -m wonder.skill.cadence off              # Claude: disable
python3 -m wonder.skill.cadence 10 --codex       # Codex: every 10th turn
python3 -m wonder.skill.cadence daily --both     # both: once per day
```

Pin a mood instead of rotating daily:

```bash
python3 -m wonder.skill.cadence --category funny
python3 -m wonder.skill.cadence --category rotate    # back to daily rotation
```

| Setting | Default | Description |
|---------|---------|-------------|
| `wonder_cadence` | `daily` | Claude hook: `daily` / `<int>` / `off` |
| `codex_wonder_cadence` | `daily` | Codex hook: `daily` / `<int>` / `off` |
| `wonder_category` | `rotate` | `rotate`, `funny`, `heartwarming`, `weird`, `inspiring`, `surprise` |

Config lives alongside the Wonder app data — e.g. `~/Library/Application Support/wonder/` on macOS.

## Troubleshooting

**Nothing appears** — run `python3 -m wonder.skill.installer status`; both hosts should say `installed`. In Codex, check `/hooks`: an untrusted hook is skipped.

**Always shows the same offline pick** — open the Wonder cabinet at least once so it can fetch live content: `python3 -m wonder`. Until then the hook surfaces the deterministic bundled fallback.

**Want a fresh pick mid-day** — inside the cabinet press `R` to force-refresh the current category. The hook picks up the new cached entry on its next fire.

## License

[MIT](../LICENSE)
