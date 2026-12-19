"""Unit tests for deterministic fact anchors (no model calls)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scoutminion.anchors import apply_anchors, find_deadline_iso, find_prize_usd
from scoutminion.schema import ListingEntry

PAGE = (
    "Big Hackathon. Submission deadline: Saturday, December 19, 2026, 15:59 WITA. "
    "Prize pool: $1,150 total (1st $500, 2nd $300)."
)


class AnchorTests(unittest.TestCase):
    def test_find_deadline(self):
        self.assertEqual(find_deadline_iso(PAGE), "2026-12-19")

    def test_find_prize_takes_pool_not_split(self):
        self.assertEqual(find_prize_usd(PAGE), 1150.0)

    def test_apply_fills_only_empty_fields(self):
        entry = ListingEntry(name="Big Hackathon", platform="DoraHacks")
        patched = apply_anchors(entry, PAGE)
        self.assertEqual(entry.deadline_iso, "2026-12-19")
        self.assertEqual(entry.prize_usd, 1150.0)
        self.assertEqual(sorted(patched), ["deadline_iso", "prize_usd"])

    def test_apply_never_overwrites_model_values(self):
        entry = ListingEntry(
            name="Big Hackathon",
            platform="DoraHacks",
            deadline_iso="2026-12-20",
            prize_usd=42.0,
        )
        patched = apply_anchors(entry, PAGE)
        self.assertEqual(patched, [])
        self.assertEqual(entry.deadline_iso, "2026-12-20")

    def test_placeholder_inside_deadline_iso_is_replaced(self):
        entry = ListingEntry(
            name="Big Hackathon",
            platform="DoraHacks",
            deadline_iso="<DATE_TIME>, 15:59 UTC",
            prize_usd=1150.0,
        )
        patched = apply_anchors(entry, PAGE)
        self.assertIn("deadline_iso", patched)
        self.assertEqual(entry.deadline_iso, "2026-12-19")

    def test_tainted_deadline_text_triggers_anchor(self):
        entry = ListingEntry(
            name="Big Hackathon",
            platform="DoraHacks",
            deadline_iso="2026-12-19",
            deadline_text="<DATE_TIME>, 15:59 <PERSON>",
            prize_usd=1150.0,
        )
        apply_anchors(entry, PAGE)
        self.assertEqual(entry.deadline_iso, "2026-12-19")


if __name__ == "__main__":
    unittest.main()
