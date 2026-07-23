# Launch Video Scripts — Bookshelf & Polyglot

Recorded with [VHS](https://github.com/charmbracelet/vhs) (v0.11.0). Run from the repo root:

```bash
vhs videos/vhs/bookshelf-launch.tape
vhs videos/vhs/polyglot-launch.tape
```

Outputs land in `videos/` (mp4 + gif); verification stills in `videos/vhs/frames/`.

## Design decisions (from research)

- **The hero moment is the ambient hook firing inline during an agent session** — the
  reference is a real Claude Code session where PostToolUse output (📖 quote / 🌍 phrase)
  appears after tool calls. `lib/claude_session.py` replays a staged session but pipes real
  PostToolUse JSON into the cabinet's actual `skill/hook.py`, so every quote/phrase is
  genuine hook output. The tapes set `BOOKSHELF_HOOK_SEED` / `POLYGLOT_HOOK_SEED` (an
  opt-in env var the hooks honor) so every render reproduces the same pre-screened
  hero pick — bookshelf: "The sleeper must awaken." (Herbert, Dune); polyglot:
  "sprechen — to speak" (en-de). Unset, the hooks stay fully random as in production.
- **State isolation:** `lib/record_env.sh` points `HOME` at a scratch dir, so cadence
  counters start at zero (hook fires exactly on the 5th call) and no real user state is
  read or written. Polyglot's active pair is seeded to `en-de` (macOS path only — the
  recording host is a Mac).
- **Sizing:** 1560x760 @ FontSize 20 gives the curses TUIs a comfortably >80x24 grid
  (both apps show a "terminal too small" guard below that). Emoji render monochrome in
  VHS (known upstream limitation) — accepted as terminal-authentic.
- **Structure** (30-45s, one idea per shot, no install steps, CTA held long enough to read):
  cold-open on the session → hero hook fire (longest hold) → TUI glimpse → CTA.

## Bookshelf — shot list (~40s, GruvboxDarkHard)

1. **Cold open (0-2s):** empty session, user prompt types: "add retry backoff to the
   flaky sync test".
2. **Session (2-12s):** five tool calls stream (Read → Grep → Edit → Bash pytest →
   Write), each with a result line.
3. **Hero (12-18s):** on the 5th call the hook fires:
   `⎿ PostToolUse:Write says: 📖 "<real quote>" — author, title, tags, [1/2539 unique
   quotes shown]`. Held 4.5s.
4. **TUI (18-33s):** `python3 -m bookshelf` → shelf with genre tabs and colored
   spines → arrow down → Tab through genre filters → Enter opens a book detail →
   arrow through quotes → Esc out.
5. **CTA (33-38s):** typed comment: `# 983 books · 2,539 quotes · one hook —
   github.com/Amal-David/bookshelf`, held 4s.

## Polyglot — shot list (~40s, Catppuccin Mocha)

1. **Cold open:** prompt types: "wire up the webhook signature check".
2. **Session:** five tool calls (Read → Grep → Edit → Bash pytest → Bash git diff).
3. **Hero:** 5th call fires the phrase hook:
   `⎿ PostToolUse:Bash says: 🌍 <word> [pronunciation] — "meaning" (English → German)
   [1/262 unique phrases shown]`. Held 4.5s.
4. **TUI:** `python3 -m polyglot` → paginated 70-pair grid → arrow navigation →
   Enter opens a pair's phrase browser → scroll entries → Esc out.
5. **CTA:** `# 70 language pairs · 18,235 phrases · one hook —
   github.com/Amal-David/polyglot`, held 4s.
