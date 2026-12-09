from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.history_public_work_guarantee_number import (
    NAMESPACE, ORDER_1, ORDER_2, REPORT, candidate_correction, evaluate, generate,
)
from jplaw.prove import check
from jplaw.source import json_bytes


PROOF = Path("evidence/cases/PublicWorkGuaranteeNumberCertificates.lean")
MANIFEST = Path("evidence/history-public-work-guarantee-number-certificates.json")


class PublicWorkGuaranteeNumberTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_original_law_identities_and_dated_source_change(self):
        report = self.report
        literal, intended = report["original_acts"]
        self.assertEqual(literal["title"], "夏時刻法を廃止する法律")
        self.assertEqual(intended["title"], "公共工事の前払金保証事業に関する法律")
        self.assertEqual([row["address"] for row in report["target"]["definitions"]], [["2"], ["4"]])
        first, previous, boundary = report["source"]["asof"]
        self.assertEqual(first["printed_number"], previous["printed_number"])
        self.assertEqual(previous["date"], "2017-07-31")
        self.assertEqual(boundary["date"], "2017-08-01")
        self.assertEqual(boundary["printed_number"], "昭和二十七年法律第百八十四号")
        self.assertEqual(len(report["source"]["boundary_candidates"]), 2)
        self.assertEqual(report["gazette_access"]["printed_2017_source_directives"], "unverified")

    def test_first_order_own_august_projection_has_the_change(self):
        source = self.report["source"]
        first, august_first, august_second, _ = source["exact_editions"]
        schedules = [row["consolidated_supplementary_schedules"] for row in (first, august_first, august_second)]
        self.assertEqual(schedules[0][ORDER_1]["items"], schedules[1][ORDER_1]["items"])
        self.assertEqual(schedules[1][ORDER_1]["items"][1][1], "第百二十条の改正規定及び次条の規定")
        self.assertNotIn(ORDER_2, schedules[1])
        self.assertIn(ORDER_2, schedules[2])
        self.assertEqual(source["order_1_phase_comparison"]["changed_legal_addresses"], [["53", "1", "9"]])

    def test_rejects_changed_term_or_number_in_the_source(self):
        first, *later = self.report["source"]["exact_editions"]
        text = first["item"]["text"]
        self.assertEqual(candidate_correction(text), later[0]["item"]["text"])
        for mutation in (text.replace("保証事業会社", "登録事業会社"),
                         text.replace("第二条第四項", "第二条第三項"),
                         later[0]["item"]["text"]):
            with self.assertRaises(ValueError):
                candidate_correction(mutation)

    def test_lean_rejects_a_second_change_to_the_corrected_excerpt(self):
        lean, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(PROOF.read_bytes(), lean)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        valid, output = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        later = self.report["source"]["exact_editions"][2]
        later["item"]["text"] = later["item"]["text"].replace("第二条第四項", "第二条第三項")
        mutant, bindings = generate(self.report)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Mutant.lean"
            path.write_bytes(mutant)
            valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires official legal bodies and archive receipts")
    def test_all_pinned_sources_replay(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), offline=True)), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
