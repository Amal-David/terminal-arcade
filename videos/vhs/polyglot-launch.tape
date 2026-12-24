# Polyglot launch video — run from the repo root: vhs videos/vhs/polyglot-launch.tape
# Beat 1: agent session with the ambient phrase hook firing (real hook output, en-de pair)
# Beat 2: the polyglot TUI (70 language pairs)
# Beat 3: CTA

Require python3

Output videos/polyglot-launch.mp4
Output videos/polyglot-launch.gif

Set Theme "Catppuccin Mocha"
Set FontSize 20
Set Width 1560
Set Height 760
Set Padding 12
Set TypingSpeed 40ms
Set Framerate 30
Set WindowBar Colorful
Set WindowBarSize 36

Env POLYGLOT_HOOK_SEED "2"

# --- setup (hidden): scratch HOME with en-de as the active pair ---
Hide
Type "source videos/vhs/lib/record_env.sh en-de && clear"
Enter
Type "python3 videos/vhs/lib/claude_session.py polyglot"
Enter
Sleep 500ms
Show

# --- beat 1: session + hero phrase ---
Wait+Screen@30s /unique phrases shown/
Screenshot videos/vhs/frames/polyglot-hero.png
Sleep 4.5s
Wait@15s
Sleep 1s

# --- beat 2: the TUI ---
Hide
Type "clear"
Enter
Show
Type "python3 -m polyglot"
Enter
Sleep 2.5s
Screenshot videos/vhs/frames/polyglot-list.png
Down@250ms 3
Sleep 800ms
PageDown@400ms 1
Sleep 800ms
Enter
Sleep 2s
Screenshot videos/vhs/frames/polyglot-detail.png
Down@300ms 4
Sleep 1.5s
Type "q"
Sleep 800ms
Type "q"
Sleep 1.5s

# --- beat 3: CTA ---
Hide
Enter
Sleep 300ms
Type "clear"
Enter
Sleep 300ms
Show
Type@60ms "# 70 language pairs · 18,235 phrases · one hook — github.com/Amal-David/polyglot"
Sleep 4s
Screenshot videos/vhs/frames/polyglot-cta.png
