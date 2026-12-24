"""Confirm-install screen — shown after the user picks a pair."""

from __future__ import annotations

from polyglot.data.pairs import LanguagePair
from polyglot.storage import get_active_pair_id, set_active_pair_id
from terminal_arcade import hook_installer
from terminal_arcade.hook_installer import InstallResult

_MARKERS = {
    InstallResult.INSTALLED: "✓",
    InstallResult.ALREADY_PRESENT: "✓",
    InstallResult.FAILED: "✗",
}


def _wait_for_enter() -> None:
    try:
        input("Press Enter to return to the cabinet...")
    except EOFError:
        pass


def run_install_flow(pair: LanguagePair, *, print_only: bool = False) -> None:
    """Run the installer outside curses so input() works cleanly.

    Caller must restore curses afterward (see polyglot/app.py).
    """
    print()
    print(f"╔══════════════════════════════════════════════╗")
    print(f"║  Polyglot install — {pair.source_lang} → {pair.target_lang}")
    print(f"╚══════════════════════════════════════════════╝")
    print()

    current = get_active_pair_id()
    if print_only:
        hook_installer.print_snippets("polyglot")
        print(f"Active pair: {current or '(none)'}. The hook shows the active pair; to make it {pair.id}, run")
        print(f"  python3 -m polyglot.skill.installer set-pair {pair.id}")
        print()
        _wait_for_enter()
        return

    if current and current != pair.id:
        print(f"Current active pair: {current} → will be replaced by {pair.id}")
    elif current == pair.id:
        print(f"Current active pair: {current} (already active — will refresh hooks)")
    else:
        print(f"Current active pair: (none — first install)")
    print()
    for host, label in hook_installer.HOSTS.items():
        print(f"  {label} hook: {hook_installer.status('polyglot', host)}")
    print()

    set_active_pair_id(pair.id)
    outcomes = [hook_installer.install("polyglot", host) for host in hook_installer.HOSTS]

    print()
    print("--- Result ---")
    for outcome in outcomes:
        print(f"  {_MARKERS.get(outcome.result, '·')} {outcome.target}: {outcome.result.value} — {outcome.message}")
    print()
    print(f"Active pair: {pair.id}.  Run `python3 -m polyglot.skill.cadence` to change frequency.")
    print()
    _wait_for_enter()
