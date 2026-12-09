import json
import os
from pathlib import Path
import unittest

from jplaw.history_national_first_scope_adjudications import check_former_text, one, run
from jplaw.source import json_bytes


REPORT = Path("evidence/history-national-first-scope-adjudications.json")
BASELINE = Path("data/history-national-first-crossrefs.json")


class NationalFirstScopeAdjudicationsTests(unittest.TestCase):
    def setUp(self):
        self.value = json.loads(REPORT.read_bytes())

    def test_join_identities_and_specific_dispositions(self):
        self.assertEqual(self.value["counts"], {"privacy-consultation": 1, "medical-interview": 3,
                                               "former-compensation-exception": 4})
        self.assertEqual(len(self.value["observations"]), 8)
        for row in self.value["observations"]:
            authority = row["source_reference"]
            start, end = authority["span"]
            self.assertEqual(authority["source_text"][start:end], authority["quote"])
            exact = row["exact_target"]["sha256"]
            selected = row["date_selected_target"]["sha256"]
            if row["effective_target"] is None:
                self.assertEqual(exact, selected)
            else:
                self.assertNotEqual(exact, selected)

    def test_failed_legacy_removal_and_unrelated_youth_route_rejected(self):
        rules = self.value["relationship_evidence"]["former-compensation-exception"]
        old = one(rules["former_ordinance"]["provision"])
        new = one(rules["next_day_ordinance"]["provision"])
        check_former_text(old, new)
        with self.assertRaisesRegex(ValueError, "exactly the former institution"):
            check_former_text(old, old)
        with self.assertRaisesRegex(ValueError, "exactly the former institution"):
            check_former_text(old, new.replace("少年法第二十四条", "少年法第二十五条"))

    def test_distinct_mandatory_and_elective_medical_interviews(self):
        group = self.value["relationship_evidence"]["medical-interview"]
        verified_threshold = one(group["mandatory_interview_threshold"]["provision"])
        self.assertIn("四十時間を超えた場合", verified_threshold)
        self.assertIn("一月当たり百時間", verified_threshold)
        row = next(r for r in self.value["observations"] if r["group"] == "medical-interview")
        self.assertIn("行わなければならない", one(row["effective_target"]))
        self.assertIn("の規定による面接指導を除く", row["source_reference"]["source_text"])

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires historical XML and original publications")
    def test_source_replay(self):
        actual = run(Path("data"), BASELINE.read_bytes(), offline=True)
        self.assertEqual(REPORT.read_bytes(), json_bytes(actual))
