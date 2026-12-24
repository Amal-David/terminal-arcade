#!/usr/bin/env python3
"""Install or remove the bookshelf ambient hooks for Claude Code and Codex.

CLI usage:
    python3 -m bookshelf.skill.installer status
    python3 -m bookshelf.skill.installer install [--print] [--claude-only | --codex-only] [--yes]
    python3 -m bookshelf.skill.installer uninstall [--claude-only | --codex-only] [--yes]
"""

from terminal_arcade.hook_installer import main

if __name__ == "__main__":
    raise SystemExit(main("bookshelf"))
