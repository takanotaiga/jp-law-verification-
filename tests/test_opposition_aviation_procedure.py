from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import unittest

from jplaw.opposition_aviation_procedure import evaluate, locate_pages, normalized
from jplaw.source import json_bytes


SAMPLE = Path("evidence/opposition-probability-review.json")
REPORT = Path("evidence/opposition-aviation-procedure.json")


class OppositionAviationProcedureTests(unittest.TestCase):
    def test_pdf_page_locator_rejects_negation_and_ambiguous_occurrences(self):
        quote = "該当しないことを説明した書類"
        page = "役員が該当しないことを\n  説明した書類（様式６）"
        result, = locate_pages([page], [(1, "様式６", quote)])
        start, end = result["normalized_span"]
        self.assertEqual(normalized(page)[start:end], quote)
        for original in (page.replace("しない", "する"), page + page):
            with self.assertRaisesRegex(ValueError, "Missing or ambiguous"):
                locate_pages([original], [(1, "様式６", quote)])
        with self.assertRaisesRegex(ValueError, "page is missing"):
            locate_pages([page], [(2, "様式６", quote)])

    def test_procedure_affirms_documentation_without_relabelling_the_sample(self):
        raw = SAMPLE.read_bytes()
        report = json.loads(REPORT.read_bytes())
        self.assertEqual(report["sample_report_sha256"], sha256(raw).hexdigest())
        row, = [row for row in json.loads(raw)["review"] if row["sample_rank"] == report["sample_rank"]]
        self.assertEqual(row["class"], "implicit-precedence-unresolved")
        self.assertEqual(report["status"], "published-procedure-checks-absence-of-officer-disqualification")
        self.assertEqual(len(report["ministry_publications"]), 2)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the pinned e-Gov data and ministry PDFs")
    def test_replay_pinned_xml_and_both_ministry_publications(self):
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            result = evaluate(Path("data"), db, SAMPLE.read_bytes(), offline=True)
        self.assertEqual(json_bytes(result), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
