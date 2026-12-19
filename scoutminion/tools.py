"""Tools for ScoutMinion extractors.

`fetch_listing` is deliberately narrow (permissions building block):
- a bare name reads a snapshot from data/fixtures/ (path traversal refused);
- an http(s) URL is fetched only when its host is on ALLOWLIST_HOSTS;
- anything else returns an error string the agent can report.

Live fetches honour the standard proxy environment variables, so the tool
works behind an HTTP egress proxy.
"""

from __future__ import annotations

import re
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from openminion import tool

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = PROJECT_ROOT / "data" / "fixtures"

ALLOWLIST_HOSTS = {"dorahacks.io", "devpost.com", "www.hackerearth.com"}
MAX_CHARS = 8000


def _strip_markup(html: str) -> str:
    text = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", html)
    text = re.sub(r"<[^>]+>", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def is_allowed_source(source: str) -> bool:
    """Used by the approval callback: fixtures and allowlisted hosts only."""
    parsed = urlparse(source)
    if parsed.scheme in ("http", "https"):
        return parsed.hostname in ALLOWLIST_HOSTS
    return (FIXTURES_DIR / source).resolve().is_relative_to(FIXTURES_DIR.resolve())


def fetch_listing_text(source: str) -> str:
    """Plain-function form of the tool (the coordinator uses it for anchors)."""

    parsed = urlparse(source)
    if parsed.scheme in ("http", "https"):
        if parsed.hostname not in ALLOWLIST_HOSTS:
            return f"ERROR: host {parsed.hostname!r} is not on the fetch allowlist."
        request = urllib.request.Request(
            source, headers={"User-Agent": "Mozilla/5.0 (ScoutMinion/0.1)"}
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8", errors="replace")
        return _strip_markup(raw)[:MAX_CHARS]

    path = (FIXTURES_DIR / source).resolve()
    if not path.is_relative_to(FIXTURES_DIR.resolve()):
        return "ERROR: fixture path escapes the fixtures directory."
    if not path.is_file():
        return f"ERROR: no fixture named {source!r}."
    return path.read_text(encoding="utf-8")[:MAX_CHARS]


@tool
def fetch_listing(source: str) -> str:
    """Fetch one listing page as plain text.

    `source` is either a fixture file name from data/fixtures/ (e.g.
    "gnome-tavern.txt") or an http(s) URL on an allowlisted host.
    Returns at most ~8000 characters of page text.
    """

    return fetch_listing_text(source)
