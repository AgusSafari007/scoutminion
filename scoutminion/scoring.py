"""Deterministic scoring + cross-run memory (seen-store).

The model extracts facts; this module judges them. Keeping the judgement in
plain, tested Python makes every verdict auditable and reproducible — the
brief shows the exact reasons for each score.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

from .schema import ListingEntry

DEFAULT_CRITERIA = {
    "min_days_to_deadline": 3,
    "require_free": True,
    "require_online": True,
    "require_solo": True,
    "penalty_live_presentation": 25,
    "penalty_traction_judged": 15,
    "penalty_unknown_prize": 10,
}


def load_criteria(path: Path) -> dict:
    criteria = dict(DEFAULT_CRITERIA)
    if path.is_file():
        criteria.update(json.loads(path.read_text(encoding="utf-8")))
    return criteria


def score_entry(entry: ListingEntry, criteria: dict, today: date) -> dict:
    """Return {score, verdict, reasons} for one extracted entry."""
    score = 100
    reasons: list[str] = []
    hard_fail = False

    if criteria["require_free"] and entry.entry_fee_usd > 0:
        hard_fail = True
        reasons.append(f"entry fee ${entry.entry_fee_usd:g} (profile requires free)")
    if criteria["require_online"] and entry.format not in ("online", "unknown"):
        hard_fail = True
        reasons.append(f"format is {entry.format} (profile requires online)")
    if entry.format == "unknown":
        score -= 5
        reasons.append("format not stated on the listing (-5)")
    if criteria["require_solo"] and entry.solo_allowed == "no":
        hard_fail = True
        reasons.append("solo entry not allowed")
    if entry.solo_allowed == "unknown":
        score -= 5
        reasons.append("solo eligibility not stated (-5)")

    days_left = None
    if entry.deadline_iso:
        try:
            days_left = (date.fromisoformat(entry.deadline_iso) - today).days
        except ValueError:
            days_left = None
    if days_left is None:
        score -= 10
        reasons.append("deadline could not be parsed (-10)")
    elif days_left < 0:
        hard_fail = True
        reasons.append(f"deadline already passed ({entry.deadline_iso})")
    elif days_left < criteria["min_days_to_deadline"]:
        hard_fail = True
        reasons.append(
            f"only {days_left} day(s) left, below the {criteria['min_days_to_deadline']}-day minimum"
        )
    else:
        reasons.append(f"{days_left} days until deadline")

    if entry.live_presentation_required:
        score -= criteria["penalty_live_presentation"]
        reasons.append(
            f"live presentation required (-{criteria['penalty_live_presentation']})"
        )
    if "traction" in entry.judging_notes.lower() or "adoption" in entry.judging_notes.lower():
        score -= criteria["penalty_traction_judged"]
        reasons.append(
            f"judged mainly on existing traction/adoption (-{criteria['penalty_traction_judged']})"
        )
    if entry.prize_usd is None:
        score -= criteria["penalty_unknown_prize"]
        reasons.append("prize pool not stated in USD terms (-10)")
    elif entry.prize_usd >= 10_000:
        reasons.append(f"large prize pool (${entry.prize_usd:,.0f})")

    score = max(0, min(100, score))
    verdict = "skip" if hard_fail else ("build" if score >= 60 else "watch")
    return {"score": score, "verdict": verdict, "reasons": reasons, "days_left": days_left}


class SeenStore:
    """Persistent memory of listings already reported, across runs/sessions."""

    def __init__(self, path: Path):
        self.path = path
        self.data: dict = {}
        if path.is_file():
            self.data = json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def key_for(entry: ListingEntry) -> str:
        return f"{entry.platform.strip().lower()}::{entry.name.strip().lower()}"

    @staticmethod
    def hash_for(entry: ListingEntry) -> str:
        canonical = json.dumps(entry.model_dump(), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]

    def classify(self, entry: ListingEntry) -> str:
        record = self.data.get(self.key_for(entry))
        if record is None:
            return "new"
        return "seen" if record["hash"] == self.hash_for(entry) else "changed"

    def remember(self, entry: ListingEntry, today: date) -> None:
        key = self.key_for(entry)
        record = self.data.get(key, {"first_seen": today.isoformat()})
        record.update(
            {"hash": self.hash_for(entry), "last_seen": today.isoformat(), "name": entry.name}
        )
        self.data[key] = record

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, indent=1, ensure_ascii=False), encoding="utf-8"
        )
