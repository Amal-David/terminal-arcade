"""Install, uninstall and report the ambient hooks of Bookshelf, Wonder and Polyglot.

Claude Code: a PostToolUse entry in ~/.claude/settings.json.
Codex:       a Stop entry in ~/.codex/hooks.json (or under $CODEX_HOME).

Both files belong to the user, so changes are spliced into the existing text
instead of re-serialising it. Each change is previewed as a unified diff and
confirmed, and the original is backed up once.
"""

from __future__ import annotations

import argparse
import ast
import difflib
import json
import os
import re
import shlex
import stat
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable, Iterator, NamedTuple

from terminal_arcade.platform import atomic_write_text

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APPS = ("bookshelf", "wonder", "polyglot")
HOSTS = {"claude": "Claude Code", "codex": "Codex"}
EVENTS = {"claude": "PostToolUse", "codex": "Stop"}

Confirm = Callable[[str, str], bool]


class InstallResult(Enum):
    INSTALLED = "installed"
    ALREADY_PRESENT = "already_present"
    REMOVED = "removed"
    NOT_FOUND = "not_found"
    SKIPPED = "skipped"
    DECLINED = "declined"
    FAILED = "failed"


@dataclass
class HookOutcome:
    target: str  # "claude" | "codex"
    result: InstallResult
    message: str


# -----------------------------------------------------------------------------
# Paths and commands
# -----------------------------------------------------------------------------

def _host_dir(variable: str, default: str) -> Path:
    override = os.environ.get(variable)
    return Path(override).expanduser() if override else Path.home() / default


def hooks_path(host: str) -> Path:
    if host == "codex":
        return _host_dir("CODEX_HOME", ".codex") / "hooks.json"
    return _host_dir("CLAUDE_CONFIG_DIR", ".claude") / "settings.json"


def codex_config_path() -> Path:
    return hooks_path("codex").with_name("config.toml")


def hook_script(app: str) -> Path:
    return PROJECT_ROOT / app / "skill" / "hook.py"


def hook_command(app: str, host: str) -> str:
    # python3 exits 2 when the script is missing (a moved clone), and both hosts
    # hand an exit-2 hook's stderr to the model.
    return f"python3 {shlex.quote(str(hook_script(app)))} --host {host} 2>/dev/null || true"


def _hook_group(app: str, host: str) -> dict:
    return {"hooks": [{"type": "command", "command": hook_command(app, host), "timeout": 5}]}


def snippet(app: str, host: str) -> str:
    return json.dumps({"hooks": {EVENTS[host]: [_hook_group(app, host)]}}, indent=2, ensure_ascii=False)


def _is_our_script(path: str, app: str, filename: str) -> bool:
    """Whether `path` is this project's `<app>/skill/<filename>`, in this or another clone.

    The standalone bookshelf and polyglot repositories contain the same relative
    path; those have no terminal_arcade package, and clone to a folder named
    after the app.
    """
    if not path.endswith(f"/{app}/skill/{filename}"):
        return False
    root = Path(path).parents[2]
    return (root / "terminal_arcade").is_dir() or (not Path(path).exists() and root.name != app)


_HOOK_COMMAND = re.compile(r"\S*python[\d.]*\s+(.+?)(?: --host \w+)?(?: 2>/dev/null \|\| true)?")


def _is_our_command(command: object, app: str) -> bool:
    """Whether `command` only runs our hook; a user's own command may mention the script too."""
    match = _HOOK_COMMAND.fullmatch(command) if isinstance(command, str) else None
    if match is None:
        return False
    # Earlier versions wrote the path unquoted, which shlex splits at spaces.
    if match.group(1) == str(hook_script(app)):
        return True
    try:
        words = shlex.split(match.group(1))
    except ValueError:
        return False
    return len(words) == 1 and _is_our_script(words[0], app, "hook.py")


# -----------------------------------------------------------------------------
# Text-preserving JSON edits
# -----------------------------------------------------------------------------

class _Item(NamedTuple):
    key: str | int
    start: int
    value: int
    end: int


class _Entry(NamedTuple):
    # (container offset, item index) for the hooks block, event, group and handler.
    chain: tuple[tuple[int, int], ...]
    event: str
    command: str
    span: tuple[int, int]


_SPACE = re.compile(r"\s*")
_DECODER = json.JSONDecoder()


def _skip(text: str, pos: int) -> int:
    return _SPACE.match(text, pos).end()


def _items(text: str, start: int) -> list[_Item]:
    """Locate the children of the object or array that opens at `start`."""
    items: list[_Item] = []
    pos = _skip(text, start + 1)
    while text[pos] not in "]}":
        item, key = pos, len(items)
        if text[start] == "{":
            key, pos = _DECODER.raw_decode(text, pos)
            pos = _skip(text, _skip(text, pos) + 1)
        value = pos
        _, end = _DECODER.raw_decode(text, value)
        items.append(_Item(key, item, value, end))
        pos = _skip(text, end)
        if text[pos] == ",":
            pos = _skip(text, pos + 1)
    return items


def _child(text: str, start: int, key: str) -> _Item | None:
    return next((item for item in _items(text, start) if item.key == key), None)


def _check_shape(text: str) -> None:
    """Raise ValueError unless `text` is a config whose hooks can be edited."""
    root = json.loads(text)
    if not isinstance(root, dict):
        raise ValueError("the top level is not an object")
    hooks = root.get("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError('"hooks" is not an object')
    for event, groups in hooks.items():
        if not isinstance(groups, list):
            raise ValueError(f'"hooks.{event}" is not a list')


def _our_entries(text: str, app: str) -> Iterator[_Entry]:
    root = _skip(text, 0)
    for h, hooks in enumerate(_items(text, root)):
        if hooks.key != "hooks":
            continue
        for e, event in enumerate(_items(text, hooks.value)):
            for g, group in enumerate(_items(text, event.value)):
                handlers = _child(text, group.value, "hooks") if text[group.value] == "{" else None
                if handlers is None or text[handlers.value] != "[":
                    continue
                for i, handler in enumerate(_items(text, handlers.value)):
                    command = _child(text, handler.value, "command") if text[handler.value] == "{" else None
                    if command is None:
                        continue
                    value = json.loads(text[command.value:command.end])
                    if _is_our_command(value, app):
                        yield _Entry(
                            ((root, h), (hooks.value, e), (event.value, g), (handlers.value, i)),
                            event.key,
                            value,
                            (command.value, command.end),
                        )


def _remove(text: str, chain: tuple[tuple[int, int], ...]) -> str:
    """Remove the last item of `chain`, and every parent that this leaves empty."""
    start, index = chain[-1]
    items = _items(text, start)
    if len(items) == 1 and len(chain) > 1:
        return _remove(text, chain[:-1])
    if index:
        cut = items[index - 1].end, items[index].end
    elif len(items) > 1:
        cut = items[0].start, items[1].start
    else:
        cut = start + 1, _skip(text, items[0].end)
    return text[:cut[0]] + text[cut[1]:]


def _append(text: str, start: int, value: object, key: str | None = None) -> str:
    """Append `value` to the container at `start`, following the file's own layout."""
    prefix = "" if key is None else json.dumps(key) + ": "
    items = _items(text, start)
    if items:
        gap_start = len(text[:items[-1].start].rstrip())
        gap = text[gap_start:items[-1].start]
        if "\n" not in gap:
            rendered = json.dumps(value, ensure_ascii=False)
            return text[:items[-1].end] + "," + (gap or " ") + prefix + rendered + text[items[-1].end:]
    newline = "\r\n" if "\r\n" in text else "\n"
    unit_match = re.search(r"\n([ \t]+)\S", text)
    unit = unit_match.group(1) if unit_match else "  "
    if items:
        indent = gap.rpartition("\n")[2]
        before, after = text[:items[-1].end] + "," + gap, text[items[-1].end:]
    else:
        line = text[text.rfind("\n", 0, start) + 1:start]
        outer = line[:len(line) - len(line.lstrip())]
        indent = outer + unit
        before = text[:start + 1] + newline + indent
        after = newline + outer + text[_skip(text, start + 1):]
    rendered = json.dumps(value, indent=unit, ensure_ascii=False).replace("\n", newline + indent)
    return before + prefix + rendered + after


def _with_hook(text: str, app: str, host: str) -> str:
    """Point one entry at this clone, adding it if needed and dropping duplicates."""
    event = EVENTS[host]
    entries = [entry for entry in _our_entries(text, app) if entry.event == event]
    for entry in reversed(entries[1:]):
        text = _remove(text, entry.chain)
    if entries:
        # Edited in place: Codex keys its trust records by position.
        start, end = entries[0].span
        return text[:start] + json.dumps(hook_command(app, host), ensure_ascii=False) + text[end:]

    group = _hook_group(app, host)
    root = _skip(text, 0)
    hooks = _child(text, root, "hooks")
    if hooks is None:
        return _append(text, root, {event: [group]}, "hooks")
    groups = _child(text, hooks.value, event)
    if groups is None:
        return _append(text, hooks.value, [group], event)
    return _append(text, groups.value, group)


def _without_hook(text: str, app: str) -> str:
    for entry in reversed(list(_our_entries(text, app))):
        text = _remove(text, entry.chain)
    return text


# -----------------------------------------------------------------------------
# Codex config.toml (Python 3.10 has no tomllib)
# -----------------------------------------------------------------------------

def _without_dead_notify(text: str) -> str:
    """Drop a root `notify` that runs one of our removed codex_notify.py scripts."""
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if line.startswith("["):
            break
        match = re.match(r"notify\s*=\s*(\[.*)", line)
        if not match:
            continue
        try:
            value = ast.literal_eval(match.group(1))
        except (SyntaxError, ValueError):
            break
        if len(value) == 2 and any(
            _is_our_script(str(value[1]), app, "codex_notify.py") for app in APPS
        ):
            del lines[index]
        break
    return "".join(lines)


def _standalone_plugin_enabled(text: str, app: str) -> bool:
    """Whether the separately published Codex plugin, with its own Stop hook, is on."""
    header = re.compile(rf"""\s*\[\s*plugins\s*\.\s*["']{app}@[^"']+["']\s*\]""")
    inside = enabled = False
    for line in text.splitlines():
        if line.lstrip().startswith("["):
            inside = bool(header.match(line))
            enabled = enabled or inside
        elif inside and re.match(r"\s*enabled\s*=\s*false\b", line):
            enabled = inside = False
    return enabled


# -----------------------------------------------------------------------------
# Install / uninstall / status
# -----------------------------------------------------------------------------

def _read(path: Path) -> str | None:
    try:
        return path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return None


def _atomic_backup_once(path: Path, app: str) -> None:
    """Snapshot `path` to `<path>.<app>.bak` exactly once, atomically.

    Uses O_CREAT|O_EXCL so two concurrent installs cannot race past each
    other and overwrite the original-known-good copy with already-modified
    content. If the backup already exists, we leave it alone.
    """
    backup = path.with_name(f"{path.name}.{app}.bak")
    source_mode = stat.S_IMODE(path.stat().st_mode)
    source_bytes = path.read_bytes()
    try:
        fd = os.open(str(backup), os.O_CREAT | os.O_EXCL | os.O_WRONLY, source_mode)
    except FileExistsError:
        return
    try:
        os.fchmod(fd, source_mode)
        os.write(fd, source_bytes)
    except BaseException:
        os.close(fd)
        backup.unlink(missing_ok=True)
        raise
    else:
        os.close(fd)


def _write(path: Path, text: str, app: str) -> None:
    # Replacing a symlink would detach a dotfiles-managed config from its source.
    path = path.resolve()
    mode = None
    if path.exists():
        mode = stat.S_IMODE(path.stat().st_mode)
        _atomic_backup_once(path, app)
    atomic_write_text(path, text)
    if mode is not None:
        path.chmod(mode)


def confirm_in_terminal(diff: str, label: str) -> bool:
    print(f"\n=== {label} ===")
    print(diff)
    try:
        reply = input(f"Apply this {label} change? [y/N] ").strip().lower()
    except EOFError:
        return False
    return reply in {"y", "yes"}


def _change(
    app: str,
    host: str,
    edit: Callable[[str], str],
    confirm: Confirm | None,
) -> bool | None:
    """Apply `edit` to the host's hooks file, plus the notify cleanup for Codex.

    Returns True when written, False when nothing had to change, None when declined.
    Raises OSError or ValueError, before writing anything, if a file cannot be edited.
    """
    edits: list[tuple[Path, str | None, str]] = []
    path = hooks_path(host)
    try:
        before = _read(path)
        current = "{}\n" if before is None else before
        _check_shape(current)
        after = edit(current)
        if after != current:
            edits.append((path, before, after))
        if host == "codex":
            path = codex_config_path()
            before = _read(path)
            current = before or ""
            after = _without_dead_notify(current)
            if after != current:
                edits.append((path, before, after))
    except ValueError as exc:
        raise ValueError(f"{path} was not changed: {exc}") from exc

    if not edits:
        return False
    diff = "".join(
        line if line.endswith("\n") else line + "\n"
        for path, before, after in edits
        for line in difflib.unified_diff(
            (before or "").splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=str(path),
            tofile=f"{path} (proposed)",
        )
    )
    if confirm and not confirm(diff, f"{app} / {HOSTS[host]}"):
        return None
    for path, before, _ in edits:
        if _read(path) != before:
            raise ValueError(f"{path} was not changed: it was edited while waiting. Run this again.")
    for path, _, after in edits:
        _write(path, after, app)
    return True


def install(app: str, host: str, confirm: Confirm | None = confirm_in_terminal) -> HookOutcome:
    path = hooks_path(host)
    if not path.parent.is_dir():
        return HookOutcome(
            host, InstallResult.SKIPPED, f"{HOSTS[host]} is not set up here ({path.parent} does not exist)."
        )
    try:
        plugin = host == "codex" and _standalone_plugin_enabled(_read(codex_config_path()) or "", app)
        edit = (lambda text: text) if plugin else (lambda text: _with_hook(text, app, host))
        changed = _change(app, host, edit, confirm)
    except (OSError, ValueError) as exc:
        return HookOutcome(
            host,
            InstallResult.FAILED,
            f"{exc}\nTo install by hand, merge this into {path}:\n{snippet(app, host)}",
        )
    if plugin:
        return HookOutcome(
            host,
            InstallResult.SKIPPED,
            f"the standalone {app} plugin is enabled in {codex_config_path()} and has its own "
            "Stop hook, so a second one would show everything twice. Disable the plugin to use this hook.",
        )
    if changed is None:
        return HookOutcome(host, InstallResult.DECLINED, "nothing was changed.")
    if not changed:
        return HookOutcome(host, InstallResult.ALREADY_PRESENT, f"{path} already runs this hook.")
    after = (
        "Codex skips new hooks until you trust them: it asks at startup, or run /hooks."
        if host == "codex"
        else "Restart Claude Code to load it."
    )
    return HookOutcome(host, InstallResult.INSTALLED, f"wrote {path}. {after}")


def uninstall(app: str, host: str, confirm: Confirm | None = confirm_in_terminal) -> HookOutcome:
    path = hooks_path(host)
    try:
        changed = _change(app, host, lambda text: _without_hook(text, app), confirm)
    except (OSError, ValueError) as exc:
        return HookOutcome(host, InstallResult.FAILED, str(exc))
    if changed is None:
        return HookOutcome(host, InstallResult.DECLINED, "nothing was changed.")
    if not changed:
        return HookOutcome(host, InstallResult.NOT_FOUND, f"no {app} hook in {path}.")
    # Codex records trust by position in the list.
    after = " Codex may ask you to review the hooks listed after it again." if host == "codex" else ""
    return HookOutcome(host, InstallResult.REMOVED, f"removed the {app} hook from {path}.{after}")


def status(app: str, host: str) -> str:
    try:
        text = _read(hooks_path(host))
        text = "{}" if text is None else text
        _check_shape(text)
        commands = [entry.command for entry in _our_entries(text, app) if entry.event == EVENTS[host]]
        plugin = host == "codex" and _standalone_plugin_enabled(_read(codex_config_path()) or "", app)
    except (OSError, ValueError):
        return "unreadable"
    if not commands:
        state = "not installed"
    elif commands == [hook_command(app, host)]:
        state = "installed"
    else:
        state = "outdated, run install again"
    return f"{state} (standalone {app} plugin is enabled)" if plugin else state


def print_snippets(app: str) -> None:
    for host, label in HOSTS.items():
        print(f"=== {label}: merge into {hooks_path(host)} ===")
        print(snippet(app, host))
        print()


# -----------------------------------------------------------------------------
# CLI
# -----------------------------------------------------------------------------

def build_parser(app: str) -> tuple[argparse.ArgumentParser, argparse._SubParsersAction]:
    parser = argparse.ArgumentParser(
        prog=f"{app}.skill.installer",
        description=f"Install or remove the {app} ambient hooks for Claude Code and Codex.",
    )
    commands = parser.add_subparsers(dest="cmd", required=True)
    p_install = commands.add_parser("install", help="Install the Claude Code and Codex hooks.")
    p_install.add_argument("--print", dest="print_only", action="store_true", help="Print snippets only.")
    p_uninstall = commands.add_parser("uninstall", help="Remove the hooks from both hosts.")
    for sub in (p_install, p_uninstall):
        only = sub.add_mutually_exclusive_group()
        for host, label in HOSTS.items():
            only.add_argument(
                f"--{host}-only", dest="hosts", action="store_const", const=(host,), help=f"Only {label}."
            )
        sub.add_argument("--yes", action="store_true", help="Skip confirmation prompts.")
        sub.set_defaults(hosts=tuple(HOSTS))
    commands.add_parser("status", help="Show what is installed.")
    return parser, commands


def run(app: str, args: argparse.Namespace) -> int:
    if args.cmd == "status":
        for host, label in HOSTS.items():
            print(f"{label + ' hook:':<18}{status(app, host)}  ({hooks_path(host)})")
        print(f"{'Hook script:':<18}{hook_script(app)}")
        return 0
    if args.cmd == "install" and args.print_only:
        print_snippets(app)
        return 0
    action = install if args.cmd == "install" else uninstall
    outcomes = [action(app, host, None if args.yes else confirm_in_terminal) for host in args.hosts]
    for outcome in outcomes:
        print(f"[{outcome.target}] {outcome.result.value}: {outcome.message}")
    return int(any(outcome.result is InstallResult.FAILED for outcome in outcomes))


def main(app: str, argv: list[str] | None = None) -> int:
    return run(app, build_parser(app)[0].parse_args(argv))
