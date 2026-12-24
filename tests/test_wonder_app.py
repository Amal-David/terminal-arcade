import curses
import io
import json
import ssl
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from wonder import app, fetcher
from wonder.data.fallback import FALLBACKS
from wonder.screens.category import OPTIONS, CategoryScreen
from wonder.screens.favorites import FavoritesScreen
from wonder.screens.story import StoryScreen
from wonder.ui import colors, widgets
from terminal_arcade.ui import display_width

ROOT = Path(__file__).resolve().parents[1]

ITEM = """<item><title>{title}</title><link>{link}</link>
<description><![CDATA[<p>{body} [&#8230;]</p>
<p>The post <a href="https://example.com/">x</a> appeared first on <a href="/">y</a>.</p>]]></description></item>"""


def rss(*items: tuple[str, str], link: str = "https://example.com/story", prolog: str = "") -> bytes:
    body = "".join(ITEM.format(title=t, body=b, link=link) for t, b in items)
    return f'<?xml version="1.0"?>{prolog}<rss><channel>{body}</channel></rss>'.encode()


class CellScreen:
    """Models terminal cells: later text covers earlier text, wide text takes two."""

    def __init__(self, height=24, width=80, fill=" "):
        self.size = (height, width)
        self.cells = [[fill] * width for _ in range(height)]

    def getmaxyx(self):
        return self.size

    def erase(self):
        self.cells = [[" "] * self.size[1] for _ in range(self.size[0])]

    def addstr(self, y, x, text, attr=0):
        for ch in text:
            self.cells[y][x] = ch
            x += 1
            if display_width(ch) == 2:
                self.cells[y][x] = ""
                x += 1

    def text(self):
        return "\n".join("".join(row) for row in self.cells)


class FetchTests(unittest.TestCase):
    def setUp(self) -> None:
        for target, value in (("load_cache", dict), ("save_cache", lambda cache: None)):
            patcher = patch.object(fetcher, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def fetch(self, category="heartwarming", response=b"", **kwargs):
        with patch("urllib.request.urlopen", side_effect=lambda *a, **k: io.BytesIO(response)) as opened:
            story = fetcher.fetch_story(category, **kwargs)
        return story, opened

    def test_rss_story_is_plain_readable_text(self) -> None:
        for category, host in (
            ("heartwarming", "www.goodnewsnetwork.org"),
            ("inspiring", "reasonstobecheerful.world"),
        ):
            story, opened = self.fetch(
                category, rss(("Man&#8217;s Tale", "He <b>saved</b> a dog &amp; a cat"))
            )
            self.assertEqual(opened.call_args.args[0].host, host)
            self.assertEqual(story["title"], "Man’s Tale")
            self.assertEqual(story["body"], "He saved a dog & a cat…")
            self.assertEqual(story["url"], "https://example.com/story")
            self.assertEqual(story["origin"], "live")
            self.assertTrue(story["source"])

    def test_refresh_never_returns_the_story_on_screen(self) -> None:
        feed = rss(("One", "first"), ("Two", "second"))
        for shown, other in (("One", "Two"), ("Two", "One")):
            for _ in range(5):
                story, _ = self.fetch(
                    response=feed, force_refresh=True, current={"title": shown, "body": "x"}
                )
                self.assertEqual(story["title"], other)

    def test_request_does_not_identify_the_author(self) -> None:
        _, opened = self.fetch(response=rss(("One", "first")))
        self.assertEqual(
            opened.call_args.args[0].get_header("User-agent"), "terminal-arcade-wonder/0.6"
        )

    def test_terminal_controls_are_removed_from_every_source(self) -> None:
        hostile = "a\x9b31mb\u202ec\x7fd"
        story, _ = self.fetch(response=rss((hostile, hostile), link="https://example.com/\u009b2J"))
        joke, _ = self.fetch("funny", json.dumps({"joke": f"{hostile}\x1b]0;x\x07\ud800\r\npunch"}).encode())
        for value in (story["title"], story["body"], story["url"]):
            self.assertTrue(value.isprintable(), value)
        self.assertEqual(joke["body"], "a31mbcd]0;x\npunch")

    def test_unusable_or_hostile_feeds_use_a_bundled_story(self) -> None:
        good = ("One", "first")
        cases = {
            "entity declarations": rss(
                good, prolog='<!DOCTYPE rss [<!ENTITY a "x">]>'
            ),
            "utf-16 cannot hide a doctype": rss(
                good, prolog='<!DOCTYPE rss [<!ENTITY a "x">]>'
            ).decode().encode("utf-16"),
            "oversized": rss(good) + b" " * fetcher.MAX_RESPONSE_BYTES,
            "broken xml": b"<rss><item>",
            "html error page": b"<html><body>blocked</body></html>",
            "no items": rss(),
        }
        for name, response in cases.items():
            with self.subTest(name):
                story, _ = self.fetch(response=response)
                self.assertEqual(story["origin"], "fallback")
                self.assertIn(story["body"], [s["body"] for s in FALLBACKS["heartwarming"]])

    def test_round_ups_are_not_picked_as_stories(self) -> None:
        feed = rss(("What We&#8217;re Reading: Bikes", "links"), ("What We're Reading", "links"), ("One", "first"))
        for _ in range(8):
            story, _ = self.fetch("inspiring", feed)
            self.assertEqual(story["title"], "One")

    def test_only_web_links_are_kept(self) -> None:
        story, _ = self.fetch(response=rss(("One", "first"), link="file:///etc/passwd"))
        self.assertIsNone(story["url"])

    def test_offline_refresh_changes_the_story_every_time(self) -> None:
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
            for category in fetcher.CATEGORIES:
                story = fetcher.fetch_story(category)
                seen = set()
                for _ in range(8):
                    following = fetcher.fetch_story(category, force_refresh=True, current=story)
                    self.assertNotEqual(following["body"], story["body"])
                    story = following
                    seen.add(story["body"])
                self.assertGreater(len(seen), 2)

    def test_system_ca_file_is_used_only_when_the_default_is_missing(self) -> None:
        for default, loads in ((None, 1), ("/some/cert.pem", 0)):
            paths = ssl.get_default_verify_paths()._replace(cafile=default)
            with (
                patch("ssl.get_default_verify_paths", return_value=paths),
                patch.object(fetcher.os.path, "exists", return_value=True),
                patch.object(ssl.SSLContext, "load_verify_locations") as load,
            ):
                _, opened = self.fetch(response=rss(("One", "first")))
            context = opened.call_args.kwargs["context"]
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(context.check_hostname)
            calls = [c for c in load.call_args_list if c.args == ("/etc/ssl/cert.pem",)]
            self.assertEqual(len(calls), loads)

    def test_hook_does_not_load_network_or_xml_modules(self) -> None:
        code = (
            "import sys, wonder.skill.hook\n"
            "print([m for m in ('urllib.request', 'ssl', 'socket', 'xml', 'html') if m in sys.modules])"
        )
        with tempfile.TemporaryDirectory() as home:
            out = subprocess.run(
                [sys.executable, "-B", "-c", code], cwd=ROOT, env={"HOME": home},
                capture_output=True, text=True, check=True,
            )
        self.assertEqual(out.stdout.strip(), "[]")


class ScreenTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = patch.object(curses, "color_pair", return_value=0, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_category_names_are_not_cut_by_their_status(self) -> None:
        screen = CellScreen()
        picker = CategoryScreen({})
        picker.cursor = len(OPTIONS) - 1
        picker.render(screen)
        for option in fetcher.CATEGORIES:
            self.assertIn(f"{fetcher.CATEGORY_LABELS[option]} · ready to fetch", screen.text())

    def test_session_story_sits_above_the_moods_and_keeps_their_number_keys(self) -> None:
        story = {"category": "funny", "title": "Dad joke", "body": "b", "fetched_at": "2026-12-23"}
        picker = CategoryScreen({}, favorites_count=2, session_story=story)
        screen = CellScreen()
        picker.render(screen)
        shown = screen.text()
        self.assertIn("▶ From your session · 2026-12-23 · Dad joke", shown)
        self.assertLess(shown.index("From your session"), shown.index("[1]"))
        self.assertIn("Surprise me", shown)
        self.assertIn("2 saved", shown)
        self.assertEqual(picker.handle_input(ord("1")), "open")
        self.assertEqual(picker.selected_category(), "funny")

    def test_session_story_opens_and_saves_from_the_app(self) -> None:
        story = {
            "category": "weird", "title": "Did you know?", "body": "Honey never spoils.",
            "source": "Bundled", "url": None, "fetched_at": "2026-12-23", "origin": "fallback",
        }
        keys = iter([10, ord("s"), 27, 27])
        frames = []

        class AppScreen(CellScreen):
            def nodelay(self, flag): pass
            def timeout(self, ms): pass
            def refresh(self): frames.append(self.text())
            def getch(self): return next(keys)

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("wonder.storage.app_data_dir", return_value=Path(tmp)),
            patch.object(app, "last_shown_story", return_value=story),
            patch.object(app, "prepare_screen"),
            patch.object(app, "init_colors"),
            patch("urllib.request.urlopen", side_effect=AssertionError("network")),
        ):
            app.main(AppScreen())
            saved = app.load_state()["favorites"]
        self.assertIn("Honey never spoils.", frames[1])
        self.assertIn("♡ save", frames[1])
        self.assertIn("♥ saved", frames[2])
        self.assertEqual([fav["body"] for fav in saved], ["Honey never spoils."])

    def test_favorites_show_the_whole_date(self) -> None:
        story = {"category": "funny", "title": "t", "body": "b", "fetched_at": "2026-12-24"}
        screen = CellScreen()
        favorites = FavoritesScreen([dict(story), dict(story)])
        favorites.render(screen)
        self.assertEqual(screen.text().count("2026-12-24  t"), 2)

    def test_help_overlay_hides_what_is_behind_it(self) -> None:
        screen = CellScreen(fill="#")
        widgets.draw_help_overlay(screen, [("R", "Refresh")] * 9)
        boxed = [line for line in screen.text().splitlines() if "║" in line]
        self.assertEqual(len(boxed), 11)
        for line in boxed:
            self.assertNotIn("#", line.split("║")[1])

    def test_long_headline_and_link_are_shown_in_full(self) -> None:
        title = "His Grandfather Represented MLK and Now This Judge Is Going Viral for Freeing a Convicted Man"
        url = "https://www.goodnewsnetwork.org/" + "-".join(title.lower().split())
        story = {"category": "heartwarming", "title": title, "body": "Body text.", "url": url}
        screen = CellScreen()
        StoryScreen("heartwarming", [story], readonly_story=story).render(screen)
        shown = " ".join(screen.text().replace("♥ saved", "").split())
        self.assertIn(title, shown)
        self.assertIn("Body text.", shown)
        self.assertIn(url, "".join(screen.text().split()))

    def test_body_text_keeps_the_terminal_foreground(self) -> None:
        with (
            patch.object(curses, "start_color"),
            patch.object(curses, "use_default_colors"),
            patch.object(curses, "init_pair") as init_pair,
        ):
            colors.init_colors()
        init_pair.assert_any_call(colors.BODY_TEXT, -1, -1)


if __name__ == "__main__":
    unittest.main()
