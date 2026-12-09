from datetime import date
import json
from pathlib import Path
import unittest

from jplaw.history_lookup import cessation_at, date_candidates


class HistoryCessationTests(unittest.TestCase):
    def test_archived_ordinary_addresses_persist_in_cessation_xml(self):
        source = Path("evidence/history-cessation-boundaries.json")
        contrasts = json.loads(source.read_bytes())["laws_with_repeal_selection_and_current_enforced_label"]
        self.assertEqual(len(contrasts), 4)
        for law in contrasts:
            before, boundary, snapshot = law["observations"]
            with self.subTest(law=law["law"]):
                self.assertEqual(before["cessation_events"], [])
                self.assertTrue(before["response_is_dated_text_candidate"])
                self.assertEqual(boundary["revision"], law["inventory_repeal_revision"])
                self.assertEqual(boundary["labels"]["current_revision_status"], "Repeal")
                self.assertFalse(boundary["response_is_dated_text_candidate"])
                self.assertTrue(boundary["ordinary_article_paths"])
                self.assertTrue(all(row["catalog_labels_agree"] for row in law["observations"]))
                self.assertEqual(boundary["cessation_events"], snapshot["cessation_events"])

    def test_repeal_boundary_and_missing_date_do_not_decide_saved_application(self):
        before = {"law_revision_id": "old", "current_revision_status": "CurrentEnforced",
                  "amendment_enforcement_date": "2025-01-01"}
        repeal = {"law_revision_id": "end", "current_revision_status": "Repeal",
                  "amendment_enforcement_date": "2026-04-01", "repeal_date": "2026-04-01",
                  "repeal_status": "Expire", "remain_in_force": True}
        day = date(2026, 4, 1)
        recorded = [before, repeal]
        text_candidates = date_candidates(recorded, day)["latest_dated_candidates"]
        self.assertEqual(text_candidates, ["old"])
        self.assertEqual(cessation_at(recorded, date(2026, 3, 31), text_candidates), [])
        self.assertIs(cessation_at(recorded, day, text_candidates)[0]["remain_in_force"], True)
        undated = {**repeal, "repeal_date": None}
        self.assertIsNone(cessation_at([before, undated], day, text_candidates)[0]["repeal_date"])
        newer = {**before, "law_revision_id": "new", "amendment_enforcement_date": "2026-04-02"}
        self.assertEqual(cessation_at([before, repeal, newer], date(2026, 4, 2), ["new"]), [])
