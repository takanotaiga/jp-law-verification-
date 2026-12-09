import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.history_okinawa_freight_reference import BEFORE, CHANGE, GAZETTE_PAGE, printed_order, run
from jplaw.source import json_bytes


REPORT = Path("evidence/history-okinawa-freight-reference.json")
GAZETTE = Path("evidence/archive/official-gazette") / GAZETTE_PAGE


class OkinawaFreightReferenceTests(unittest.TestCase):
    def test_day_before_and_after_source_target_change(self):
        report = json.loads(REPORT.read_bytes())
        observations = report["observations"]
        self.assertEqual(len(observations), 8)
        self.assertEqual([row["asof"] for row in observations[-2:]], [BEFORE, CHANGE])
        for row in observations[:-1]:
            self.assertEqual(row["disposition"], "historical-literal-address-absent")
            self.assertEqual(row["exact_target"]["definition_address"], ["7", "11", "4"])
            self.assertEqual(row["exact_target"]["literal_address_evidence"]["main_live_paths"], [])
        end = observations[-1]
        self.assertEqual(end["disposition"], "literal-resolves-to-subject")
        self.assertEqual(end["exact_target"]["definition_address"], ["7", "10", "4"])
        self.assertEqual(len(end["exact_target"]["literal_address_evidence"]["main_live_paths"]), 1)
        self.assertIn("第七条第九項第四号", report["promulgated_order"]["as_printed_before"])
        self.assertIn("第七条第十項第四号", report["promulgated_order"]["as_printed_after"])

    def test_original_gazette_mutation_rejected_before_extraction(self):
        with TemporaryDirectory() as directory:
            altered = Path(directory) / GAZETTE_PAGE
            altered.write_bytes(GAZETTE.read_bytes() + b"modified")
            with self.assertRaisesRegex(ValueError, "PDF hash differs"):
                printed_order(altered)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires dated XML and published documents")
    def test_source_replay(self):
        result = run(Path("data"), GAZETTE, offline=True)
        self.assertEqual(REPORT.read_bytes(), json_bytes(result))
