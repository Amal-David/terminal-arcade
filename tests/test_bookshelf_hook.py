import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from bookshelf.data.quotes import QUOTES, Quote
from bookshelf.skill.quote_picker import format_quote_message, select_quote_index

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _run_hook_to_fifth_call(script: str, seed_var: str, extra_setup=None) -> str:
    """Fresh state dir, five hook calls with a fixed seed; return the 5th output."""
    with tempfile.TemporaryDirectory() as home:
        if extra_setup:
            extra_setup(Path(home))
        env = dict(os.environ, HOME=home, **{seed_var: "99"})
        out = ""
        for _ in range(5):
            proc = subprocess.run(
                [sys.executable, script],
                input='{"tool_name": "Write", "tool_input": {"file_path": "x.md"}}',
                capture_output=True,
                text=True,
                env=env,
                cwd=PROJECT_ROOT,
                timeout=30,
            )
            out = proc.stdout
        return out


class HookSeedDeterminismTests(unittest.TestCase):
    """The demo tapes rely on <CABINET>_HOOK_SEED reproducing the same pick."""

    def test_bookshelf_seed_env_makes_pick_deterministic(self) -> None:
        script = str(PROJECT_ROOT / "bookshelf" / "skill" / "hook.py")
        first = _run_hook_to_fifth_call(script, "BOOKSHELF_HOOK_SEED")
        second = _run_hook_to_fifth_call(script, "BOOKSHELF_HOOK_SEED")
        self.assertIn("systemMessage", first)
        self.assertEqual(json.loads(first), json.loads(second))

    def test_polyglot_seed_env_makes_pick_deterministic(self) -> None:
        script = str(PROJECT_ROOT / "polyglot" / "skill" / "hook.py")

        def seed_pair(home: Path) -> None:
            for rel in ("Library/Application Support/polyglot", ".local/share/polyglot"):
                cfg_dir = home / rel
                cfg_dir.mkdir(parents=True, exist_ok=True)
                (cfg_dir / "config.json").write_text('{"active_pair_id": "en-de"}')

        first = _run_hook_to_fifth_call(script, "POLYGLOT_HOOK_SEED", seed_pair)
        second = _run_hook_to_fifth_call(script, "POLYGLOT_HOOK_SEED", seed_pair)
        self.assertIn("systemMessage", first)
        self.assertEqual(json.loads(first), json.loads(second))


class BookshelfHookTests(unittest.TestCase):
    def test_select_quote_index_prefers_unseen_quotes_before_repeats(self) -> None:
        quotes = [
            Quote("Seen quote", "Book A", "Author A", "", ["focus"]),
            Quote("Unseen quote 1", "Book B", "Author B", "", []),
            Quote("Unseen quote 2", "Book C", "Author C", "", []),
        ]

        idx = select_quote_index(
            quotes,
            shown_counts={"0": 4},
            recent_indices=[],
            context_tags=["focus"],
        )

        self.assertIn(idx, {1, 2})

    def test_format_quote_message_uses_current_quote_total(self) -> None:
        message = format_quote_message(
            {
                "text": "Stay hungry, stay foolish.",
                "author": "Steve Jobs",
                "book": "Collected Talks",
                "tags": ["ambition", "creativity"],
                "unique_shown": 12,
            },
            len(QUOTES),
        )

        self.assertIn(f"[12/{len(QUOTES)} unique quotes shown]", message)

    def test_recall_prints_and_saves_the_quote_the_hook_showed(self) -> None:
        def run(home: str, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
            return subprocess.run(
                [sys.executable, *args], input=stdin, capture_output=True, encoding="utf-8",
                env=dict(os.environ, HOME=home, PYTHONIOENCODING="utf-8"),
                cwd=PROJECT_ROOT, timeout=60,
            )

        with tempfile.TemporaryDirectory() as home:
            nothing = run(home, "-m", "bookshelf.skill.recall", "--save")
            self.assertEqual((nothing.returncode, nothing.stdout), (1, ""))

            # Older state: counters only, one call short of a quote.
            for rel in ("Library/Application Support/bookshelf", ".local/share/bookshelf"):
                state_dir = Path(home) / rel
                state_dir.mkdir(parents=True)
                (state_dir / "hook_state.json").write_text('{"call_count": 4}')
            shown = json.loads(run(home, "bookshelf/skill/hook.py", stdin="{}").stdout)
            message = shown["systemMessage"].splitlines()
            self.assertEqual(len(message), 4)

            for _ in range(2):
                recalled = run(home, "-m", "bookshelf.skill.recall", "--save").stdout
            self.assertEqual(recalled.splitlines()[0], message[0].removeprefix("📖 "))
            self.assertEqual(recalled.splitlines()[1], message[1].strip())
            saved = [
                json.loads(path.read_text(encoding="utf-8"))["saved_quotes"]
                for path in Path(home).rglob("state.json")
            ]
            self.assertEqual(len(saved), 1)
            self.assertEqual([q["text"] for q in saved[0]], [message[0][3:-1]])


if __name__ == "__main__":
    unittest.main()
