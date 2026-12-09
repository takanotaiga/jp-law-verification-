import copy
import json
import os
from pathlib import Path
import unittest

from jplaw.medical_reorg_tax_temporal_addresses import (
    check_publication, day_addresses, effective_tax_paragraph, run,
)
from jplaw.source import json_bytes


REPORT = Path("evidence/medical-reorg-tax-temporal-addresses.json")
SCAN = Path("data/history-source-new-revisions-fifth-priority-review/nonpresent.json")


class MedicalReorganizationTaxAddressTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_recognition_and_change_addresses_on_each_boundary(self):
        self.assertEqual(day_addresses("2021-05-27"), ())
        for day in ("2021-05-28", "2021-08-20", "2021-09-30"):
            self.assertEqual(day_addresses(day), (("11_2", "1", ""), ("11_6", "1", "")))
        self.assertEqual(day_addresses("2021-10-01"), (("12_2", "1", ""), ("12_6", "1", "")))

    def test_both_exact_occurrences_resolve_and_no_source_span_changes(self):
        rows = self.report["observations"]
        self.assertEqual(len(rows), 2)
        for row in rows:
            cite = row["source_reference"]
            start, end = cite["span"]
            self.assertEqual(cite["source_text"][start:end], cite["quote"])
            self.assertEqual(row["effective_address"], ["11_2", "1", ""])
            self.assertEqual(row["disposition"], "resolved-by-express-temporary-substitution")
            prior = effective_tax_paragraph(cite["source_text"], row["asof"])
            self.assertEqual(prior.count("第十一条の二第一項"), 2)
            self.assertEqual(prior.count("第十一条の六第一項"), 1)
            self.assertEqual(effective_tax_paragraph(cite["source_text"], "2021-10-01"), cite["source_text"])
            with self.assertRaisesRegex(ValueError, "exact recognition"):
                effective_tax_paragraph(cite["source_text"].replace("第十二条の六第一項", "第十二条の七第一項"),
                                        row["asof"])

    def test_rejects_an_extended_or_retargeted_temporary_clause(self):
        publication = self.report["publications"]
        check_publication(publication)
        for before, after in (("に定める日の前日まで", "に定める日まで"), ("第十一条の六第一項", "第十一条の七第一項")):
            mutated = copy.deepcopy(publication)
            anchors = mutated["tax-act-11"]["passages"]
            anchors["DA01598"] = anchors["DA01598"].replace(before, after, 1)
            with self.assertRaisesRegex(ValueError, "exact deeming scope"):
                check_publication(mutated)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires original XML and House/NDL publications")
    def test_exact_source_replay(self):
        fresh = run(Path("data"), SCAN.read_bytes(), offline=True)
        self.assertEqual(REPORT.read_bytes(), json_bytes(fresh))
