"""Structured listing schema — the extractor subagents return this exact shape."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ListingEntry(BaseModel):
    """Facts extracted from one hackathon / bounty listing page."""

    name: str = Field(description="Exact event name as printed on the listing")
    platform: str = Field(description="Platform hosting the event, e.g. DoraHacks, Devpost")
    url: str = Field(default="", description="Canonical listing URL, empty if unknown")
    deadline_iso: str = Field(
        default="",
        description="Submission deadline as YYYY-MM-DD in the event's stated timezone; empty if not stated",
    )
    deadline_text: str = Field(default="", description="Deadline exactly as written on the page")
    prize_usd: float | None = Field(
        default=None,
        description="Total prize pool converted to USD; null if not stated or not cash/crypto",
    )
    prize_text: str = Field(default="", description="Prize exactly as written on the page")
    entry_fee_usd: float = Field(default=0, description="Entry fee in USD; 0 when free")
    format: str = Field(
        default="unknown",
        description="One of: online, in-person, hybrid, unknown",
    )
    solo_allowed: str = Field(
        default="unknown",
        description="One of: yes, no, unknown — whether a solo participant may enter",
    )
    live_presentation_required: bool = Field(
        default=False,
        description="True only if finalists/participants must present live (video call or demo day)",
    )
    judging_notes: str = Field(
        default="",
        description="How entries are judged, incl. any traction/usage-based judging; empty if not stated",
    )
    summary: str = Field(default="", description="One-sentence description of what must be built")
