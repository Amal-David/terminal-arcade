# Bookshelf launch video — run from the repo root: vhs videos/vhs/bookshelf-launch.tape
# Beat 1: agent session with the ambient quote hook firing (real hook output)
# Beat 2: the bookshelf TUI (983 books, 8 genres)
# Beat 3: CTA

Require python3

Output videos/bookshelf-launch.mp4
Output videos/bookshelf-launch.gif

Set Theme "GruvboxDarkHard"
Set FontSize 20
Set Width 1560
Set Height 760
Set Padding 12
Set TypingSpeed 40ms
Set Framerate 30
Set WindowBar Colorful
Set WindowBarSize 36

Env BOOKSHELF_HOOK_SEED "4"

# --- setup (hidden): scratch HOME so no real state is touched ---
Hide
Type "source videos/vhs/lib/record_env.sh && clear"
Enter
Type "python3 videos/vhs/lib/claude_session.py bookshelf"
Enter
Sleep 500ms
Show

# --- beat 1: session + hero quote ---
Wait+Screen@30s /unique quotes shown/
Screenshot videos/vhs/frames/bookshelf-hero.png
Sleep 4.5s
Wait@15s
Sleep 1s

# --- beat 2: the TUI ---
Hide
Type "clear"
Enter
Show
Type "python3 -m bookshelf"
Enter
Sleep 2.5s
Screenshot videos/vhs/frames/bookshelf-shelf.png
Down@250ms 4
Sleep 800ms
Tab
Sleep 1s
Tab
Sleep 1s
Enter
Sleep 2s
Screenshot videos/vhs/frames/bookshelf-detail.png
Right@500ms 2
Sleep 1.5s
Escape
Sleep 600ms
Escape
Sleep 1.5s

# --- beat 3: CTA ---
Hide
Enter
Sleep 300ms
Type "clear"
Enter
Sleep 300ms
Show
Type@60ms "# 983 books · 2,539 quotes · one hook — github.com/Amal-David/bookshelf"
Sleep 4s
Screenshot videos/vhs/frames/bookshelf-cta.png
