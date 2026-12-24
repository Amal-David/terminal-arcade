#!/usr/bin/env bash
# Retake the README screenshots with VHS. Run from the repo root:
#   bash videos/vhs/screenshots.sh [name ...]     (no names: all of them)
# Uses a throwaway HOME, so your saves, books and hook settings are never read.
set -euo pipefail

out=assets/screenshots
work=$(mktemp -d)
stage="python3 videos/vhs/lib/stage.py"
# Staged scenes fill the last line, so wait for it: a busy machine starts them slowly.
staged='Wait+Screen@40s /uit|retry|SCORE|HI |finisher/'
session="python3 videos/vhs/lib/claude_session.py"

shot() { # name, columns, rows, command, then VHS lines to run before the picture
  local name=$1 cols=$2 rows=$3 cmd=$4
  shift 4
  {
    echo "Output \"$work/$name.gif\""
    printf 'Set Theme "Catppuccin Mocha"\nSet FontFamily "JetBrains Mono"\nSet FontSize 20\n'
    printf 'Set Padding 20\nSet WindowBar Colorful\n'
    echo "Set Width $((cols * 1334 / 100 + 46))"
    echo "Set Height $((rows * 266 / 10 + 78))"
    printf 'Env BOOKSHELF_HOOK_SEED "4"\nEnv POLYGLOT_HOOK_SEED "2"\nHide\nType "source videos/vhs/lib/record_env.sh %s && clear"\nEnter\nSleep 400ms\n' "${pair:-}"
    printf 'Type "clear; %s"\nEnter\nSleep 2s\nShow\n' "$cmd"
    printf '%s\n' "$@"
    echo "Screenshot \"$out/$name.png\""
    echo 'Sleep 300ms'
  } >"$work/$name.tape"
  vhs "$work/$name.tape" >"$work/$name.log" 2>&1 || { echo "failed: $name" >&2; cat "$work/$name.log" >&2; return 1; }
  # Terminal screens use few colors, so a palette cuts the file size without visible loss.
  ffmpeg -loglevel error -y -i "$out/$name.png" -vf "split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=none" "$work/$name.png"
  mv "$work/$name.png" "$out/$name.png"
}

arcade_launcher()        { shot "$FUNCNAME" 100 28 "python3 -m terminal_arcade" "Down 2" "Sleep 500ms"; }
star_blast_gameplay()    { shot "$FUNCNAME" 110 38 "$stage star_blast" "$staged"; }
kombat_gameplay()        { shot "$FUNCNAME" 118 38 "$stage kombat" "$staged"; }
dino_gameplay()          { shot "$FUNCNAME" 100 28 "$stage dino" "$staged"; }
dino_title()             { shot "$FUNCNAME" 100 28 "python3 -m dino_game" "Sleep 500ms"; }
dino_gameover()          { shot "$FUNCNAME" 100 28 "$stage dino_over" "$staged"; }
snake_gameplay()         { shot "$FUNCNAME" 80 24 "$stage snake" "$staged"; }
snake_title()            { shot "$FUNCNAME" 80 24 "python3 -m snake_game" "Sleep 500ms"; }
snake_gameover()         { shot "$FUNCNAME" 80 24 "$stage snake_over" "$staged"; }
tetris_gameplay()        { shot "$FUNCNAME" 100 46 "$stage tetris" "$staged"; }
tetris_title()           { shot "$FUNCNAME" 80 24 "python3 -m tetris_game" "Sleep 500ms"; }
chess_gameplay()         { shot "$FUNCNAME" 120 48 "python3 -m chess_game" "Enter" "Sleep 500ms" 'Type "e2e4"' "Enter" "Sleep 5s" 'Type "g1f3"' "Enter" "Sleep 5s"; }
bookshelf_browse()       { shot "$FUNCNAME" 130 32 "python3 -m bookshelf" 'Type "f"' "Down 2" 'Type "f"' "Sleep 500ms"; }
bookshelf_detail()       { shot "$FUNCNAME" 90 28 "python3 -m bookshelf" "Down 2" "Enter" "Sleep 500ms"; }
bookshelf_ambient_hook() { shot "$FUNCNAME" 84 24 "$session bookshelf" "Wait+Screen@40s /unique quotes shown/" "Sleep 1500ms"; }
polyglot_ambient_hook()  { pair=en-es shot "$FUNCNAME" 84 24 "$session polyglot" "Wait+Screen@40s /unique phrases shown/" "Sleep 1500ms"; }
polyglot_pairs()         { shot "$FUNCNAME" 100 28 "python3 -m polyglot" "Down 3" "Sleep 500ms"; }
wonder_moods()           { shot "$FUNCNAME" 90 26 "python3 -m wonder" "Sleep 500ms"; }

all="arcade_launcher star_blast_gameplay kombat_gameplay dino_gameplay dino_title dino_gameover
snake_gameplay snake_title snake_gameover tetris_gameplay tetris_title chess_gameplay bookshelf_browse
bookshelf_detail bookshelf_ambient_hook polyglot_ambient_hook polyglot_pairs wonder_moods"

for name in ${*:-$all}; do
  "$name"
done
rm -rf "$work"
