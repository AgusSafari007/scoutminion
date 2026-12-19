"""Deterministic fact anchors — the hybrid half of extraction.

A controlled A/B test (see README findings) showed that one hosted gateway
anonymises ENTITIES IN THE REQUEST before the model sees them: dates,
locations and URLs reach the model as <DATE_TIME>, <LOCATION>, <URL> —
with two different models returning byte-identical placeholders, while a
second gateway passed the same text through untouched. Semantic extraction
is the model's job, but exact facts (deadline, prize pool) are too important
to lose to a gateway quirk, so ScoutMinion anchors them deterministically
from the raw page text and only fills fields the model left empty or
placeholder-tainted. Anchors never overwrite a value the model produced.
"""

from __future__ import annotations

import re
from datetime import date

from .schema import ListingEntry

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
}
_DATE_RE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+(\d{1,2}),\s+(\d{4})\b",
    re.IGNORECASE,
)
_AMOUNT_RE = re.compile(r"\$\s?([\d][\d,]*)")


def find_deadline_iso(text: str) -> str:
    """First full date appearing shortly after the word 'deadline'."""
    lowered = text.lower()
    anchor = lowered.find("deadline")
    match = _DATE_RE.search(text, anchor if anchor != -1 else 0)
    if match is None:
        match = _DATE_RE.search(text)
    if match is None:
        return ""
    month = _MONTHS[match.group(1).lower()]
    return date(int(match.group(3)), month, int(match.group(2))).isoformat()


def find_prize_usd(text: str) -> float | None:
    """Largest $ amount on the page — listings state the pool before splits."""
    amounts = [float(m.group(1).replace(",", "")) for m in _AMOUNT_RE.finditer(text)]
    return max(amounts) if amounts else None


def _is_iso_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
        return True
    except (ValueError, TypeError):
        return False


def apply_anchors(entry: ListingEntry, page_text: str) -> list[str]:
    """Fill empty/tainted fact fields from the raw page. Returns patched fields."""
    patched: list[str] = []
    tainted = "<" in (entry.deadline_text or "")
    iso_bad = (
        not entry.deadline_iso or "<" in entry.deadline_iso or not _is_iso_date(entry.deadline_iso)
    )
    if iso_bad or tainted:
        anchored = find_deadline_iso(page_text)
        if anchored and anchored != entry.deadline_iso:
            entry.deadline_iso = anchored
            patched.append("deadline_iso")
    if entry.prize_usd is None:
        anchored_prize = find_prize_usd(page_text)
        if anchored_prize is not None:
            entry.prize_usd = anchored_prize
            patched.append("prize_usd")
    return patched
