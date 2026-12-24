"""Fetch a daily Story per category, with internet-first + offline fallback.

The fetcher exposes one main entry point — `fetch_story(category, force_refresh)` —
that consults the on-disk cache, then the network, and finally a bundled set
of curated fallbacks. The fallback path never writes to the cache, so a future
online open can still bring fresh content.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import random
import re
import unicodedata
from itertools import islice

from wonder.data.fallback import FALLBACKS
from wonder.storage import load_cache, save_cache

USER_AGENT = "terminal-arcade-wonder/0.6"
DEFAULT_TIMEOUT = 5
MAX_RESPONSE_BYTES = 1024 * 1024
FEED_ITEMS = 10
SYSTEM_CA_FILE = "/etc/ssl/cert.pem"

CATEGORIES = ["funny", "heartwarming", "weird", "inspiring"]
SURPRISE = "surprise"

CATEGORY_LABELS = {
    "funny": "Funny",
    "heartwarming": "Heartwarming",
    "weird": "Weird Facts",
    "inspiring": "Inspiring",
    SURPRISE: "Surprise me",
}

CATEGORY_ICONS = {
    "funny": "😄",
    "heartwarming": "💛",
    "weird": "🤯",
    "inspiring": "✨",
    SURPRISE: "🎲",
}


def _today() -> str:
    return _dt.date.today().isoformat()


def _ssl_context():
    import ssl

    context = ssl.create_default_context()
    # python.org builds on macOS point at a CA file that is only there if the user ran an extra installer.
    if ssl.get_default_verify_paths().cafile is None and os.path.exists(SYSTEM_CA_FILE):
        context.load_verify_locations(SYSTEM_CA_FILE)
    return context


# The ambient hook imports this module on every tool call, so network and XML
# modules are imported inside the functions that fetch.
def _fetch_text(url: str, timeout: int, accept: str = "application/json") -> str:
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
        raw = resp.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("response too large")
    return raw.decode("utf-8", errors="replace")


def _fetch_json(url: str, timeout: int) -> dict | list:
    return json.loads(_fetch_text(url, timeout))


def _strip_controls(text: str) -> str:
    """Drop characters that can drive the terminal, reorder text or fail to encode."""
    return "".join(ch for ch in text if ch == "\n" or unicodedata.category(ch) not in ("Cc", "Cf", "Cs"))


def _story(category: str, title: str, body: str, source: str, url: str | None, origin: str) -> dict:
    return {
        "category": category,
        "title": _strip_controls(title or "").strip(),
        "body": _strip_controls(body or "").strip(),
        "source": source,
        "url": _strip_controls(url) if url else None,
        "fetched_at": _today(),
        "origin": origin,
    }


def _from_dadjoke(timeout: int) -> dict:
    payload = _fetch_json("https://icanhazdadjoke.com/", timeout)
    body = payload.get("joke", "") if isinstance(payload, dict) else ""
    if not body:
        raise ValueError("empty dad joke")
    return _story("funny", "Dad joke", body, "icanhazdadjoke.com", "https://icanhazdadjoke.com/", "live")


def _from_uselessfacts(timeout: int) -> dict:
    payload = _fetch_json(
        "https://uselessfacts.jsph.pl/api/v2/facts/random?language=en", timeout
    )
    body = payload.get("text", "") if isinstance(payload, dict) else ""
    src_url = payload.get("source_url") if isinstance(payload, dict) else None
    if not body:
        raise ValueError("empty fact")
    return _story("weird", "Did you know?", body, "uselessfacts.jsph.pl", src_url, "live")


def _plain_text(markup: str) -> str:
    import html

    return " ".join(html.unescape(re.sub(r"<[^<>]*>", " ", markup)).split())


def _from_rss(category: str, url: str, source: str, timeout: int, exclude_titles: list[str]) -> dict:
    import textwrap
    import xml.etree.ElementTree as ET

    feed = _fetch_text(url, timeout, accept="application/rss+xml")
    # Entities can only be declared in a DOCTYPE; refusing one rules out expansion attacks.
    if "<!DOCTYPE" in feed:
        raise ValueError("feed declares a doctype")
    stories = []
    for item in islice(ET.fromstring(feed).iter("item"), FEED_ITEMS):
        title = _plain_text((item.findtext("title") or "")[:300])
        # WordPress ends each description with a "The post ... appeared first on ..." paragraph.
        excerpt = (item.findtext("description") or "").split("<p>The post <a ")[0]
        body = _plain_text(excerpt[:4000]).replace(" […]", "…")
        if title.replace("’", "'").lower().startswith("what we're reading"):
            continue
        if title and body and title not in exclude_titles:
            stories.append((title, body, (item.findtext("link") or "").strip()))
    if not stories:
        raise ValueError("no stories in feed")
    title, body, link = random.choice(stories)
    if not link.startswith(("https://", "http://")):
        link = None
    return _story(category, title, textwrap.shorten(body, 700, placeholder="…"), source, link, "live")


def _fallback_story(category: str, current: dict | None = None) -> dict:
    bundle = FALLBACKS.get(category) or []
    if not bundle:
        return _story(category, "Wonder", "No fallback available.", "Bundled", None, "fallback")
    if current:
        pick = random.choice([s for s in bundle if s["body"] != current.get("body")])
    else:
        pick = random.Random(f"{_today()}|{category}|").choice(bundle)
    return _story(
        category,
        pick.get("title", "Wonder"),
        pick.get("body", ""),
        pick.get("source", "Bundled"),
        None,
        "fallback",
    )


def _try_fetch(category: str, timeout: int, exclude_titles: list[str]) -> dict:
    if category == "funny":
        return _from_dadjoke(timeout)
    if category == "weird":
        return _from_uselessfacts(timeout)
    if category == "heartwarming":
        return _from_rss(
            category, "https://www.goodnewsnetwork.org/feed/", "Good News Network", timeout, exclude_titles
        )
    if category == "inspiring":
        return _from_rss(
            category, "https://reasonstobecheerful.world/feed/", "Reasons to be Cheerful", timeout, exclude_titles
        )
    raise ValueError(f"unknown category: {category}")


def fetch_story(
    category: str,
    *,
    force_refresh: bool = False,
    current: dict | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict:
    """Return a Story dict for `category`, using cache → network → fallback.

    `current` is the story on screen; a refresh picks a different one.
    """
    if category == SURPRISE:
        seed = f"{_today()}|surprise"
        pick = random.Random(seed).choice(CATEGORIES)
        story = fetch_story(pick, force_refresh=force_refresh, current=current, timeout=timeout)
        return story

    today = _today()
    cache = load_cache()
    day = cache.get(today, {})

    if not force_refresh and category in day:
        cached = dict(day[category])
        cached["origin"] = "cache"
        return cached

    try:
        story = _try_fetch(category, timeout, [current["title"]] if current else [])
    except Exception:  # noqa: BLE001 — a bad response of any kind means an offline pick
        return _fallback_story(category, current)

    cache.setdefault(today, {})[category] = story
    try:
        save_cache(cache)
    except OSError:
        pass
    return story
