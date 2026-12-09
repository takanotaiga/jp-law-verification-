from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.history_nonpresent_coverage import (
    ABSENCES, AGRICULTURAL, BASELINE, DELTA, EMPLOYMENT, EVIDENCE, coverage,
)
from jplaw.source import json_bytes


DATA = Path("data")


class HistoryNonpresentCoverageTests(unittest.TestCase):
    def test_all_pairs_have_exactly_one_evidence_assignment(self):
        report = json.loads(EVIDENCE.read_bytes())
        pairs = report["pairs"]
        self.assertEqual(len(pairs), 90)
        self.assertEqual(len({(row["source"]["revision"], row["source"]["path"], *row["source"]["span"],
                               row["target"]["revision"], row["target"]["status"]) for row in pairs}), 90)
        self.assertEqual(Counter(row["target"]["status"] for row in pairs), report["counts_by_status"])
        by_alternative = Counter((row["date_selected_target"] or {}).get("status") for row in pairs)
        self.assertEqual(by_alternative, {"address-present": 83, "address-absent": 3, None: 4})
        self.assertEqual(report["third_priority_raw_law_title"], "地方交付税法")

    @unittest.skipUnless(BASELINE.exists() and DELTA.exists(), "requires the pinned fixed study")
    def test_replay_and_reject_changed_or_duplicate_evidence_locator(self):
        baseline, delta = BASELINE.read_bytes(), DELTA.read_bytes()
        evidence = EVIDENCE.parent
        self.assertEqual(json_bytes(coverage(DATA, baseline, delta, evidence)), EVIDENCE.read_bytes())
        with TemporaryDirectory() as folder:
            scratch = Path(folder)
            (scratch / ABSENCES).symlink_to((evidence / ABSENCES).resolve())
            (scratch / AGRICULTURAL).symlink_to((evidence / AGRICULTURAL).resolve())
            source = json.loads((evidence / EMPLOYMENT).read_bytes())
            duplicate = source["reviewed_references"][0]
            source["reviewed_references"].append(duplicate)
            (scratch / EMPLOYMENT).write_bytes(json_bytes(source))
            with self.assertRaisesRegex(ValueError, "duplicate review assignment"):
                coverage(DATA, baseline, delta, scratch)
            source["reviewed_references"].pop()
            source["reviewed_references"][0]["span"] = [0, 1]
            (scratch / EMPLOYMENT).write_bytes(json_bytes(source))
            with self.assertRaisesRegex(ValueError, "Unsupported or duplicate"):
                coverage(DATA, baseline, delta, scratch)
