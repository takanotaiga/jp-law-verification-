import json
import os
from pathlib import Path
import unittest

from jplaw.history_source_absence_audit import DEFAULT_CROSSREFS, ancestry, evaluate, projection, sha, unique_address
from jplaw.source import json_bytes


EVIDENCE = Path("evidence/history-source-absences.json")
REPORT_OVERRIDE = os.environ.get("JPLAW_HISTORY_SOURCE_CROSSREF_REPORT")


class HistorySourceAbsenceAuditTests(unittest.TestCase):
    def test_date_responses_preserve_original_target_when_address_is_renumbered(self):
        result = json.loads(EVIDENCE.read_bytes())["missing_address"]
        before, commencement, after = result["target_asof"]
        self.assertEqual([row["asof"] for row in (before, commencement, after)],
                         ["2024-03-31", "2024-04-01", "2024-04-02"])
        self.assertEqual([before["witness"]["address"], commencement["witness"]["address"]],
                         [["243_2", "2", ""], ["243_2_7", "2", ""]])
        self.assertEqual([s["text"] for s in before["witness"]["direct_sentences"]],
                         [s["text"] for s in commencement["witness"]["direct_sentences"]])
        self.assertEqual(commencement["revision"], after["revision"])
        self.assertEqual(sum(c["candidate_retains_pre_renumbering_address"] for c in result["same_day_candidates"]), 4)

    def test_tax_empty_xml_candidates_and_date_selected_witnesses_are_distinct(self):
        result = json.loads(EVIDENCE.read_bytes())["empty_main_revisions"]
        self.assertEqual(len(result["empty_main_candidates"]), 7)
        self.assertTrue(all(c["metadata"]["main_provision"]["direct_children"] == []
                            for c in result["empty_main_candidates"]))
        self.assertGreater(result["date_selected_body"]["metadata"]["main_provision"]["structural_units"], 0)
        self.assertEqual(sum(item["candidate_pairs"] for item in result["address_counts"]), 35)
        self.assertEqual(len({tuple(case["date_selected_witness"]["address"]) for case in result["references"]}), 4)

    def test_rejects_altered_evidence_and_wrong_effective_ancestry(self):
        original = "<?xml version='1.0'?><result><Law/><result/>".encode()
        with self.assertRaisesRegex(ValueError, "XML differs"):
            projection(original + b" ", "322AC0000000067_20240401_505AC0000000019", expected=sha(original))
        path = "/Law[1]/LawBody[1]/MainProvision[1]/Article[1]"
        hidden = {path: ("Article", "243_2_7", 0, 1, 0)}
        with self.assertRaisesRegex(ValueError, "Non-operative or quoted"):
            ancestry(hidden, path)
        with self.assertRaises(ValueError):
            unique_address((hidden, {}), ["243_2_7", "", ""])

    @unittest.skipUnless(REPORT_OVERRIDE or os.environ.get("JPLAW_CORPUS_INTEGRATION") == "1",
                         "requires the original 809-source cross-reference receipt")
    def test_full_absence_queue_replays_official_xml_dates_and_publication(self):
        report = Path(REPORT_OVERRIDE) if REPORT_OVERRIDE else DEFAULT_CROSSREFS
        result = evaluate(Path("data"), report.read_bytes(), offline=True)
        self.assertEqual(json_bytes(result), EVIDENCE.read_bytes())


if __name__ == "__main__":
    unittest.main()
