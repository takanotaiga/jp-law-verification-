from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.prove import check
from jplaw.source import api_law, json_bytes
from jplaw.water_meter_history import NAMESPACE, evaluate, generate, table_projection


REPORT = Path("evidence/water-meter-history.json")
PROOF = Path("evidence/cases/WaterMeterHistoryCertificates.lean")
MANIFEST = Path("evidence/water-meter-history-certificates.json")


class WaterMeterHistoryTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_preceding_paragraphs_and_raw_layout_variants_are_kept_distinct(self):
        report = self.report
        self.assertEqual(report["revision_count"], 23)
        self.assertEqual((report["first_date"], report["last_date"]), ("2016-08-01", "2026-03-24"))
        self.assertTrue(all(row["preceding_paragraphs"] == [] for row in report["editions"]))
        self.assertEqual({entry["header_rows"] for row in report["editions"] for entry in row["table_layout"]}, {1, 2})
        self.assertEqual({entry["data_rows"] for row in report["editions"] for entry in row["table_layout"]}, {15})

    def test_kernel_refuses_altered_text_or_a_sufficient_predecessor_count(self):
        lean, bindings = generate(self.report)
        self.assertEqual(PROOF.read_bytes(), lean)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        valid, output = check(PROOF, bindings, namespace=NAMESPACE, axiom_free=True)
        self.assertTrue(valid, output)
        for field, value in (
            ("preceding_paragraphs", ["first", "second"]),
            ("citation", {**self.report["editions"][0]["citation"], "text": "前二号の規定。"}),
        ):
            with self.subTest(field=field), TemporaryDirectory() as tmp:
                report = deepcopy(self.report)
                report["editions"][0][field] = value
                lean, bindings = generate(report)
                path = Path(tmp, "Certificates.lean")
                path.write_bytes(lean)
                valid, output = check(path, bindings, namespace=NAMESPACE, axiom_free=True)
                self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the official revision XML files")
    def test_replay_all_editions_and_reject_a_changed_table_shape(self):
        root = Path("data")
        self.assertEqual(json_bytes(evaluate(root, offline=True)), REPORT.read_bytes())
        old, later = self.report["editions"][:2]
        def law(entry):
            return api_law((root / entry["archive"]).read_bytes(), entry["revision"])

        self.assertEqual(table_projection(law(old))[0], table_projection(law(later))[0])
        newer_law = law(later)
        cell = newer_law.find("./LawBody/SupplProvision[1]/Chapter[@Num='7']/Article[@Num='31']/"
                              "Paragraph/Item[@Num='2']/TableStruct/Table/TableRow[2]/TableColumn")
        cell.set("colspan", "1")
        with self.assertRaisesRegex(ValueError, "diameter-label layout"):
            table_projection(newer_law)


if __name__ == "__main__":
    unittest.main()
