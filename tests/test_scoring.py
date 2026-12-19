"""Unit tests for the deterministic scorer + seen-store (no model calls)."""

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scoutminion.schema import ListingEntry
from scoutminion.scoring import DEFAULT_CRITERIA, SeenStore, score_entry

TODAY = date(2026, 11, 30)


def entry(**overrides) -> ListingEntry:
    base = dict(
        name="Example Hackathon",
        platform="DoraHacks",
        deadline_iso="2026-12-19",
        prize_usd=1150.0,
        entry_fee_usd=0.0,
        format="online",
        solo_allowed="yes",
        live_presentation_required=False,
        judging_notes="working functionality and demo",
    )
    base.update(overrides)
    return ListingEntry(**base)


class ScoringTests(unittest.TestCase):
    def test_clean_entry_scores_high_build(self):
        result = score_entry(entry(), DEFAULT_CRITERIA, TODAY)
        self.assertEqual(result["verdict"], "build")
        self.assertGreaterEqual(result["score"], 90)
        self.assertEqual(result["days_left"], 19)

    def test_paid_entry_is_a_hard_skip(self):
        result = score_entry(entry(entry_fee_usd=10), DEFAULT_CRITERIA, TODAY)
        self.assertEqual(result["verdict"], "skip")

    def test_live_presentation_penalty(self):
        plain = score_entry(entry(), DEFAULT_CRITERIA, TODAY)
        live = score_entry(entry(live_presentation_required=True), DEFAULT_CRITERIA, TODAY)
        self.assertEqual(plain["score"] - live["score"], 25)

    def test_traction_judging_penalty(self):
        result = score_entry(
            entry(judging_notes="judged 80% on traction and adoption"),
            DEFAULT_CRITERIA,
            TODAY,
        )
        self.assertTrue(any("traction" in r for r in result["reasons"]))

    def test_too_close_deadline_is_a_hard_skip(self):
        result = score_entry(entry(deadline_iso="2026-12-01"), DEFAULT_CRITERIA, TODAY)
        self.assertEqual(result["verdict"], "skip")

    def test_past_deadline_is_a_hard_skip(self):
        result = score_entry(entry(deadline_iso="2026-11-01"), DEFAULT_CRITERIA, TODAY)
        self.assertEqual(result["verdict"], "skip")


class SeenStoreTests(unittest.TestCase):
    def test_new_changed_seen_cycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "seen.json"
            store = SeenStore(path)
            first = entry()
            self.assertEqual(store.classify(first), "new")
            store.remember(first, TODAY)
            store.save()

            reloaded = SeenStore(path)
            self.assertEqual(reloaded.classify(first), "seen")
            changed = entry(prize_usd=2000.0)
            self.assertEqual(reloaded.classify(changed), "changed")


if __name__ == "__main__":
    unittest.main()
