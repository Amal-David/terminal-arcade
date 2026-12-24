#!/usr/bin/env python3
"""Install or remove the polyglot ambient hooks for Claude Code and Codex.

Switching the active language pair never touches the hook entries again — only
the polyglot config's `active_pair_id` field flips.

CLI usage:
    python3 -m polyglot.skill.installer status
    python3 -m polyglot.skill.installer install [--pair <pair_id>] [--print] [--claude-only | --codex-only] [--yes]
    python3 -m polyglot.skill.installer uninstall [--claude-only | --codex-only] [--yes]
    python3 -m polyglot.skill.installer set-pair <pair_id>
"""

from __future__ import annotations

from polyglot.data.content_loader import get_pair
from polyglot.storage import get_active_pair_id, set_active_pair_id
from terminal_arcade import hook_installer


def main(argv: list[str] | None = None) -> int:
    parser, commands = hook_installer.build_parser("polyglot")
    commands.choices["install"].add_argument(
        "--pair", dest="pair_id", help="Set this pair as active before installing."
    )
    p_set = commands.add_parser("set-pair", help="Set the active language pair without touching the hooks.")
    p_set.add_argument("pair_id", help="Pair id, e.g. en-es")
    args = parser.parse_args(argv)

    pair_id = getattr(args, "pair_id", None)
    if pair_id and not get_pair(pair_id):
        print(f"Unknown pair id: {pair_id}")
        return 2
    if pair_id and not getattr(args, "print_only", False):
        set_active_pair_id(pair_id)
        print(f"Active pair set to {pair_id}.")
    if args.cmd == "set-pair":
        return 0

    if args.cmd != "uninstall" and not get_active_pair_id():
        print("Active pair:      none, so the hook stays silent. Choose one with set-pair, e.g. set-pair en-es")
    elif args.cmd == "status":
        print(f"Active pair:      {get_active_pair_id()}")
    return hook_installer.run("polyglot", args)


if __name__ == "__main__":
    raise SystemExit(main())
