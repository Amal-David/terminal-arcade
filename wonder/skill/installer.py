#!/usr/bin/env python3
"""Install or remove the wonder ambient hooks for Claude Code and Codex.

CLI usage:
    python3 -m wonder.skill.installer status
    python3 -m wonder.skill.installer install [--print] [--claude-only | --codex-only] [--yes]
    python3 -m wonder.skill.installer uninstall [--claude-only | --codex-only] [--yes]
"""

from terminal_arcade.hook_installer import main

if __name__ == "__main__":
    raise SystemExit(main("wonder"))
