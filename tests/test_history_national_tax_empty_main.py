import json
import os
from pathlib import Path
import unittest

from jplaw.history_national_tax_empty_main import (
    AUTONOMY, AUTONOMY_ORDER, DISBURSEMENT, REPORT, SCAN, evaluate, selection, source_scope,
)
from jplaw.source import json_bytes


class NationalTaxEmptyMainTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_keeps_seventy_pairs_ten_spans_and_three_provisions_distinct(self):
        report = self.report
        self.assertEqual((report["candidate_pairs"], report["source_revision_spans"], report["distinct_source_scopes"]),
                         (70, 10, 3))
        self.assertEqual(report["pairs_by_source_law"], {AUTONOMY: 7, AUTONOMY_ORDER: 56, DISBURSEMENT: 7})
        self.assertEqual(report["prior_source_audit_overlap"]["reused_empty_exact_bodies"], 7)
        self.assertEqual(report["prior_source_audit_overlap"]["shared_source_occurrences"], 0)
        selected = report["official_same_date_target_selections"]
        self.assertEqual([row["asof"] for row in selected], ["2017-04-01", "2017-04-10", "2017-06-01"])
        self.assertEqual(len({row["sha256"] for row in selected}), 1)
        self.assertEqual(report["source_scopes"][DISBURSEMENT]["title"], "支出官事務規程")

    def test_order_counterfactual_and_source_date_selection(self):
        report = self.report
        matching = [row for row in report["official_same_date_source_selections"] if row["law"] == AUTONOMY_ORDER]
        april, = [row for row in matching if row["asof"] == "2017-04-01"]
        self.assertEqual(len(april["sampled_exact_editions"]), 6)
        self.assertTrue(april["revision"].endswith("429CO0000000119"))
        order = next(row for row in report["references"] if row["source_law"] == AUTONOMY_ORDER)
        scope = report["source_scopes"][AUTONOMY_ORDER]
        target = report["target_scope_projections"][AUTONOMY_ORDER]
        self.assertEqual([row["address"] for row in target["units"]], [["1"], ["2"]])
        self.assertIn("これらの日の翌日をその期限とみなす", target["units"][1]["text"])
        citation = {**order["citation"], "source_text": scope["source_text"]}
        self.assertEqual(source_scope(AUTONOMY_ORDER, citation)["citation_role"], "counterfactual-disregard-of-deadline-rule")
        citation["source_text"] = citation["source_text"].replace("適用がないものとしたとき", "適用があるとき")
        with self.assertRaises(ValueError):
            source_scope(AUTONOMY_ORDER, citation)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned scan and official historical XML")
    def test_authoritative_replay_and_dropped_pair_rejection(self):
        scan = SCAN.read_bytes()
        self.assertEqual(json_bytes(evaluate(Path("data"), scan, offline=True)), REPORT.read_bytes())
        modified = json.loads(scan)
        first = selection(modified)[0]
        first["targets"].pop(0)
        with self.assertRaises(ValueError):
            selection(modified)


if __name__ == "__main__":
    unittest.main()
