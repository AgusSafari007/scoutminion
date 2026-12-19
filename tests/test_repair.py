"""Unit tests for the structured-output repair layer (no model calls)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scoutminion.repair import repair_entry

FENCED = """scout: **Extracted listing**

```json
{
  "title": "Gnome Tavern Hackathon",
  "platform": "DoraHacks",
  "deadline_iso": null,
  "deadline_text": "December 18, 2026",
  "prize_usd": "$20,000",
  "entry_fee_usd": "Free",
  "format": "Fully online / virtual",
  "solo_allowed": true,
  "live_presentation_required": "false"
}
```
"""


class RepairTests(unittest.TestCase):
    def test_fenced_prefixed_reply_is_repaired(self):
        entry = repair_entry(FENCED)
        self.assertIsNotNone(entry)
        self.assertEqual(entry.name, "Gnome Tavern Hackathon")
        self.assertEqual(entry.deadline_iso, "")  # null dropped -> default
        self.assertEqual(entry.prize_usd, 20000.0)
        self.assertEqual(entry.entry_fee_usd, 0.0)
        self.assertEqual(entry.format, "online")
        self.assertEqual(entry.solo_allowed, "yes")
        self.assertFalse(entry.live_presentation_required)

    def test_garbage_is_rejected(self):
        self.assertIsNone(repair_entry("no json here at all"))
        self.assertIsNone(repair_entry('{"unrelated": 1}'))


if __name__ == "__main__":
    unittest.main()
