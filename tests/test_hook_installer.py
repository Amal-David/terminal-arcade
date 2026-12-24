"""Hook installer tests — the settings files belong to the user."""

from __future__ import annotations

import contextlib
import io
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from terminal_arcade import hook_installer as installer
from terminal_arcade.hook_installer import APPS, EVENTS, HOSTS, InstallResult

FOREIGN = {"type": "command", "command": "echo other"}

USER_FILES = {
    "no hooks": '{\n  "model": "x"\n}\n',
    "empty object": "{}",
    "four spaces, no final newline": (
        '{\n    "note": "café \\u00e9",\n    "hooks": {\n        "EVENT": [\n'
        '            {"matcher": "Bash", "hooks": [ {"type": "command", "command": "echo other"} ]}\n'
        '        ]\n    },\n    "tail": [1,2,   3]\n}'
    ),
    "tabs and CRLF": '{\r\n\t"hooks": {\r\n\t\t"SessionStart": []\r\n\t},\r\n\t"a": 1.0\r\n}\r\n',
    "compact": '{"hooks":{"EVENT":[{"hooks":[{"type":"command","command":"echo other"}]}]},"a":1}',
}


class InstallerTestCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = mock.patch.dict(
            os.environ,
            {"CLAUDE_CONFIG_DIR": str(self.home / ".claude"), "CODEX_HOME": str(self.home / ".codex")},
        )
        env.start()
        self.addCleanup(env.stop)
        for host in HOSTS:
            installer.hooks_path(host).parent.mkdir()

    def write(self, host: str, text: str) -> Path:
        path = installer.hooks_path(host)
        path.write_bytes(text.encode("utf-8"))
        return path

    def groups(self, host: str) -> list:
        return json.loads(installer.hooks_path(host).read_bytes())["hooks"][EVENTS[host]]

    def commands(self, host: str) -> list[str]:
        return [handler["command"] for group in self.groups(host) for handler in group["hooks"]]


class RoundTripTests(InstallerTestCase):
    def test_uninstall_restores_the_users_file_byte_for_byte(self) -> None:
        for host in HOSTS:
            for name, text in USER_FILES.items():
                with self.subTest(host=host, file=name):
                    original = text.replace("EVENT", EVENTS[host])
                    path = self.write(host, original)
                    for app in APPS:
                        self.assertEqual(installer.install(app, host, None).result, InstallResult.INSTALLED)
                    installed = json.loads(path.read_bytes())
                    ours = installed["hooks"][EVENTS[host]][-3:]
                    self.assertEqual([len(group["hooks"]) for group in ours], [1, 1, 1])
                    for app in APPS:
                        self.assertEqual(installer.uninstall(app, host, None).result, InstallResult.REMOVED)
                    self.assertEqual(path.read_bytes().decode("utf-8"), original)

    def test_uninstall_keeps_other_handlers_in_a_shared_group(self) -> None:
        ours = {"type": "command", "command": installer.hook_command("wonder", "claude")}
        self.write("claude", json.dumps({"hooks": {"PostToolUse": [{"matcher": "Bash", "hooks": [ours, FOREIGN]}]}}))
        installer.uninstall("wonder", "claude", None)
        self.assertEqual(self.groups("claude"), [{"matcher": "Bash", "hooks": [FOREIGN]}])

    def test_second_install_changes_nothing(self) -> None:
        for host in HOSTS:
            installer.install("bookshelf", host, None)
            before = installer.hooks_path(host).read_bytes()
            self.assertEqual(installer.install("bookshelf", host, None).result, InstallResult.ALREADY_PRESENT)
            self.assertEqual(installer.hooks_path(host).read_bytes(), before)


class OwnershipTests(InstallerTestCase):
    def test_stale_entries_become_one_current_entry_in_place(self) -> None:
        stale = [
            "python3 /old/terminal-arcade/bookshelf/skill/hook.py",
            f"python3 {installer.hook_script('bookshelf')}",
        ]
        groups = [{"hooks": [{"type": "command", "command": c, "timeout": 5}]} for c in stale]
        self.write("claude", json.dumps({"hooks": {"PostToolUse": [groups[0], {"hooks": [FOREIGN]}, groups[1]]}}))
        self.assertIn("outdated", installer.status("bookshelf", "claude"))

        installer.install("bookshelf", "claude", None)

        self.assertEqual(
            self.commands("claude"), [installer.hook_command("bookshelf", "claude"), "echo other"]
        )

    def test_standalone_repository_hook_is_not_ours(self) -> None:
        script = self.home / "bookshelf-repo" / "bookshelf" / "skill" / "hook.py"
        script.parent.mkdir(parents=True)
        script.touch()
        for command in (f"python3 {script}", "python3 /gone/bookshelf/bookshelf/skill/hook.py"):
            with self.subTest(command=command):
                text = json.dumps({"hooks": {"PostToolUse": [{"hooks": [{"type": "command", "command": command}]}]}})
                path = self.write("claude", text)
                self.assertEqual(installer.uninstall("bookshelf", "claude", None).result, InstallResult.NOT_FOUND)
                self.assertEqual(path.read_text(), text)

    def test_a_users_command_that_mentions_our_script_is_not_ours(self) -> None:
        script = installer.hook_script("bookshelf")
        for command in (
            f"python3 {script}; python3 {installer.hook_script('wonder')}",
            f"python3 /me/dispatch.py {script}",
            f"ruff check {script}",
        ):
            with self.subTest(command=command):
                text = json.dumps({"hooks": {"PostToolUse": [{"hooks": [{"type": "command", "command": command}]}]}})
                path = self.write("claude", text)
                for app in ("bookshelf", "wonder"):
                    self.assertEqual(installer.uninstall(app, "claude", None).result, InstallResult.NOT_FOUND)
                installer.install("bookshelf", "claude", None)
                self.assertEqual(self.commands("claude")[0], command)

    def test_command_survives_a_path_with_spaces_and_a_missing_script(self) -> None:
        clone = self.home / "my clone's copy"
        script = clone / "wonder" / "skill" / "hook.py"
        script.parent.mkdir(parents=True)
        with mock.patch.object(installer, "PROJECT_ROOT", clone):
            command = installer.hook_command("wonder", "codex")
        # Exit 2 with stderr would send the error text to the model.
        missing = subprocess.run(command, shell=True, capture_output=True, text=True)
        self.assertEqual((missing.returncode, missing.stdout, missing.stderr), (0, "", ""))
        script.write_text("import sys; print(sys.argv[1:])")
        found = subprocess.run(command, shell=True, capture_output=True, text=True)
        self.assertEqual(found.stdout.strip(), "['--host', 'codex']")


class SafetyTests(InstallerTestCase):
    def test_malformed_config_is_left_alone_and_explained(self) -> None:
        for host in HOSTS:
            for text in ('{"hooks": {', "", "[]", '{"hooks": []}', '{"hooks": {"%s": {}}}' % EVENTS[host]):
                with self.subTest(host=host, text=text):
                    path = self.write(host, text)
                    for action in (installer.install, installer.uninstall):
                        outcome = action("bookshelf", host, None)
                        self.assertEqual(outcome.result, InstallResult.FAILED)
                        self.assertIn(str(path), outcome.message)
                    self.assertEqual(path.read_text(), text)

    def test_declined_or_concurrently_edited_file_is_not_written(self) -> None:
        path = self.write("claude", "{}")
        self.assertEqual(
            installer.install("wonder", "claude", lambda diff, label: False).result, InstallResult.DECLINED
        )
        self.assertEqual(path.read_text(), "{}")

        def edit_then_accept(diff: str, label: str) -> bool:
            path.write_text('{"theme": "dark"}')
            return True

        self.assertEqual(installer.install("wonder", "claude", edit_then_accept).result, InstallResult.FAILED)
        self.assertEqual(path.read_text(), '{"theme": "dark"}')

    def test_symlink_permissions_and_first_backup_survive(self) -> None:
        target = self.home / "dotfiles.json"
        target.write_text('{"first": 1}')
        target.chmod(0o640)
        path = installer.hooks_path("claude")
        path.symlink_to(target)

        installer.install("polyglot", "claude", None)
        installer.uninstall("polyglot", "claude", None)

        self.assertTrue(path.is_symlink())
        backup = target.with_name("dotfiles.json.polyglot.bak")
        self.assertEqual(backup.read_text(), '{"first": 1}')
        for file in (target, backup):
            self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o640)

    def test_host_that_is_not_set_up_is_skipped(self) -> None:
        installer.hooks_path("codex").parent.rmdir()
        self.assertEqual(installer.install("wonder", "codex", None).result, InstallResult.SKIPPED)
        self.assertFalse(installer.hooks_path("codex").parent.exists())


class CodexConfigTests(InstallerTestCase):
    def install_with_config(self, config: str, app: str = "bookshelf") -> tuple[InstallResult, str]:
        path = installer.codex_config_path()
        path.write_text(config)
        return installer.install(app, "codex", None).result, path.read_text()

    def test_only_our_dead_notify_is_removed(self) -> None:
        rest = 'model = "x" # keep\n\n[projects."/a b"]\ntrust_level = "trusted"\n'
        ours = 'notify = ["python3", "/old/terminal-arcade/polyglot/skill/codex_notify.py"]\n'
        self.assertEqual(self.install_with_config(ours + rest), (InstallResult.INSTALLED, rest))

        for notify in (
            'notify = ["terminal-notifier", "-title", "Codex"]\n',
            'notify = [\n  "python3",\n  "/me/dispatch.py",\n]\n',
            'notify = ["/me/dispatch", "/old/terminal-arcade/polyglot/skill/codex_notify.py", "/me/other"]\n',
        ):
            with self.subTest(notify=notify):
                self.assertEqual(self.install_with_config(notify + rest)[1], notify + rest)

    def test_enabled_standalone_plugin_blocks_only_its_own_app(self) -> None:
        enabled = '[plugins."bookshelf@bookshelf"]\nenabled = true\n\n[tui]\nenabled = false\n'
        self.assertEqual(self.install_with_config(enabled), (InstallResult.SKIPPED, enabled))
        self.assertFalse(installer.hooks_path("codex").exists())
        self.assertEqual(self.install_with_config(enabled, "wonder")[0], InstallResult.INSTALLED)

        disabled = enabled.replace("true", "false")
        self.assertEqual(self.install_with_config(disabled)[0], InstallResult.INSTALLED)


class CommandLineTests(InstallerTestCase):
    def run_cli(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = installer.main("wonder", list(argv))
        return code, out.getvalue()

    def test_install_status_uninstall(self) -> None:
        self.assertEqual(self.run_cli("install", "--yes", "--codex-only")[0], 0)
        self.assertFalse(installer.hooks_path("claude").exists())
        status = self.run_cli("status")[1]
        self.assertRegex(status, r"Claude Code hook: +not installed")
        self.assertRegex(status, r"Codex hook: +installed")
        self.assertEqual(self.run_cli("uninstall", "--yes")[0], 0)
        self.assertRegex(self.run_cli("status")[1], r"Codex hook: +not installed")

    def test_failure_sets_the_exit_code(self) -> None:
        self.write("claude", "{")
        self.assertEqual(self.run_cli("install", "--yes")[0], 1)


if __name__ == "__main__":
    unittest.main()
