"""The hook scripts, run as a host runs them, on payloads captured from Claude Code and Codex."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bookshelf.skill import hook as bookshelf_hook
from bookshelf.skill.quote_picker import get_context_tags
from terminal_arcade.platform import app_data_dir

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_ROOT / "tests" / "fixtures"
PAYLOADS = {"claude": "claude_post_tool_use_bash", "codex": "codex_stop"}
CADENCE_KEYS = {
    "bookshelf": ("quote_cadence", "codex_quote_cadence"),
    "wonder": ("wonder_cadence", "codex_wonder_cadence"),
    "polyglot": ("phrase_cadence", "codex_phrase_cadence"),
}


def _payload(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def _run(app: str, home: str, *args: str, stdin: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in {"XDG_DATA_HOME", "APPDATA"}}
    return subprocess.run(
        [sys.executable, str(PROJECT_ROOT / app / "skill" / "hook.py"), *args],
        input=stdin,
        capture_output=True,
        text=True,
        env=dict(env, HOME=home),
        cwd=home,
        timeout=30,
    )


def _data_dir(app: str, home: str) -> Path:
    with mock.patch.dict(os.environ, {"HOME": home}):
        os.environ.pop("XDG_DATA_HOME", None)
        return app_data_dir(app)


class HostTests(unittest.TestCase):
    def test_each_host_has_its_own_counter_and_cadence(self) -> None:
        for app, (claude_key, codex_key) in CADENCE_KEYS.items():
            with self.subTest(app=app), tempfile.TemporaryDirectory() as home:
                data = _data_dir(app, home)
                data.mkdir(parents=True)
                (data / "config.json").write_text(
                    json.dumps({claude_key: 2, codex_key: 3, "active_pair_id": "en-es"})
                )
                fired = {"claude": [], "codex": []}
                for _ in range(3):
                    for host, name in PAYLOADS.items():
                        result = _run(app, home, "--host", host, stdin=json.dumps(_payload(name)))
                        self.assertEqual((result.returncode, result.stderr), (0, ""))
                        output = json.loads(result.stdout)
                        self.assertLessEqual(set(output), {"systemMessage"})
                        fired[host].append(bool(output))
                self.assertEqual(fired, {"claude": [False, True, False], "codex": [False, False, True]})

    def test_failure_is_silent_and_exits_zero(self) -> None:
        for app in CADENCE_KEYS:
            with self.subTest(app=app), tempfile.TemporaryDirectory() as home:
                data = _data_dir(app, home)
                data.parent.mkdir(parents=True)
                data.write_text("a file where the data directory should be")
                result = _run(app, home, "--host", "claude", stdin="not json")
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "{}\n", ""))


class ContextMatchingTests(unittest.TestCase):
    def test_tags_come_from_the_nested_tool_input(self) -> None:
        testing = {"discipline", "focus", "perseverance"}
        self.assertEqual(set(get_context_tags(_payload("claude_post_tool_use_bash"))), testing)
        self.assertEqual(set(get_context_tags(_payload("claude_post_tool_use_write"))), testing)

    def test_the_project_folder_name_is_not_context(self) -> None:
        for tool_input in (
            {"file_path": "/home/user/broken-ship/main.py"},
            {"command": "cd /home/user/broken-ship && ls"},
        ):
            with self.subTest(tool_input=tool_input):
                payload = {"cwd": "/home/user/broken-ship", "tool_name": "", "tool_input": tool_input}
                self.assertEqual(get_context_tags(payload), [])

    def test_codex_turns_are_not_matched(self) -> None:
        # The captured message is "done", which is a keyword.
        with mock.patch("bookshelf.skill.config.update_hook_state", return_value=5), mock.patch(
            "bookshelf.skill.config.get_codex_cadence", return_value=5
        ), mock.patch("bookshelf.skill.quote_picker.pick_quote", return_value=None) as pick:
            bookshelf_hook.quote_message("codex", _payload("codex_stop"))
        pick.assert_called_once_with(None)


if __name__ == "__main__":
    unittest.main()
