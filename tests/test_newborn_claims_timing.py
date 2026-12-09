import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.newborn_claims_timing import NAMESPACE, generate, guidance_dates, run
from jplaw.prove import check
from jplaw.source import digest, json_bytes


REPORT = Path("evidence/newborn-claims-timing.json")
LEAN = Path("evidence/cases/NewbornClaimsTimingCertificates.lean")
MANIFEST = Path("evidence/newborn-claims-timing-certificates.json")


class NewbornClaimsTimingTests(unittest.TestCase):
    def setUp(self):
        self.source = json.loads(REPORT.read_bytes())

    def test_two_date_boundaries_and_accrual_months(self):
        days = self.source["example_calendar"]
        self.assertEqual(days["birth_notice_cutoff"], "2026-03-11")
        self.assertEqual(days["15_day_allowance_cutoff"], "2026-03-13")
        self.assertEqual(days["timely_special_first_accrual_month"], "2026-03-01")
        self.assertEqual(days["late_default_first_accrual_month"], "2026-04-01")
        self.assertFalse(any(row["national_holiday"] for row in days["ordinary_days"]))

    def test_sources_reject_changed_start_and_shared_deadline(self):
        guidance = self.source["official_guidance"]
        allowance = " ".join(guidance["allowance"]["wording"].values())
        birth = " ".join(guidance["birth_notification"]["wording"].values())
        self.assertEqual(guidance_dates(allowance, birth), self.source["validated_windows"])
        with self.assertRaisesRegex(ValueError, "birth_timing"):
            guidance_dates(allowance.replace("出生の日の翌日から15日以内", "出生の日から15日以内"), birth)
        with self.assertRaisesRegex(ValueError, "domestic_timing"):
            guidance_dates(allowance, birth.replace("生まれた日を含め14日以内", "生まれた日の翌日から15日以内"))

    def test_kernel_rejects_conflated_cutoffs_or_wrong_ordinary_month(self):
        lean, ids = generate(self.source)
        self.assertEqual(LEAN.read_bytes(), lean)
        record = json.loads(MANIFEST.read_bytes())
        self.assertEqual(record["report_sha256"], digest(REPORT))
        self.assertEqual(record["bindings"], ids)
        valid, output = check(LEAN, ids, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            name = Path(directory) / "WrongDate.lean"
            for before, after in (("notification ≤ birth + 13", "notification ≤ birth + 15"),
                                  ("application ≤ birth + 15", "application ≤ birth + 13"),
                                  ("else applicationMonth + 1", "else birthMonth + 1")):
                mutated = lean.replace(before.encode(), after.encode())
                self.assertNotEqual(lean, mutated)
                name.write_bytes(mutated)
                outcome, output = check(name, ids, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(outcome, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires official date-selected and guidance materials")
    def test_original_source_replay(self):
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            actual = run(Path("data"), db, offline=True)
        self.assertEqual(REPORT.read_bytes(), json_bytes(actual))
