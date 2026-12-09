from hashlib import sha256
import json
import os
from pathlib import Path
import unittest

from jplaw.history_source_empty_main import DEFAULT_FAILURE, DEFAULT_SCAN, GRANT, TAX, empty_shape, evaluate, rejected_observation
from jplaw.history_source_absence_audit import exact_body
from jplaw.source import json_bytes


REPORT = Path("evidence/history-source-empty-main-audit.json")
CLASS = "empty-exact-xml-official-same-date-address-present"


class HistorySourceEmptyMainTest(unittest.TestCase):
    def setUp(self):
        self.raw = REPORT.read_bytes()
        self.report = json.loads(self.raw)

    def test_empty_exact_xml_and_same_date_population_have_separate_counts(self):
        report = self.report
        self.assertEqual((report["source_occurrences"], report["candidate_pairs"], report["distinct_empty_exact_bodies"],
                          report["distinct_populated_exact_bodies"]), (9, 57, 8, 2))
        self.assertEqual(report["citation_dispositions"], {CLASS: 9})
        self.assertEqual(report["candidate_pair_dispositions"], {CLASS: 57})
        bodies = [row for row in report["exact_xmls"]
                  if row["physical_shape"]["status"] == "empty-main-and-supplement-xml"]
        self.assertEqual(len(bodies), 8)
        for row in bodies:
            self.assertEqual([row["physical_shape"][key] for key in ("main_children", "supplement_children", "xml_sentences")],
                             [0, 0, 0])
            self.assertEqual(row["metadata"]["main_provision"]["xml_article_elements"], 0)
        self.assertEqual({(body["law"], body["asof"]) for body in report["same_date_xml_observations"]},
                         {(TAX, "2017-04-01"), (TAX, "2017-05-17"), (GRANT, "2017-06-02")})
        grant, = [row for row in report["references"] if row["law"] == GRANT]
        self.assertEqual(grant["populated_exact_candidate"]["witness"]["address"], ["14", "", ""])
        self.assertEqual(grant["citation"]["ancestry"][-3]["number"], "10")
        self.assertTrue(all(row["legal_applicability"] == "unverified" for row in report["references"]))

    def test_recorded_html_failure_is_distinct_from_recovered_xml(self):
        failed = self.report["earlier_same_date_rejected_response"]
        rejection = DEFAULT_FAILURE.read_bytes()
        self.assertEqual(failed["receipt_sha256"], sha256(rejection).hexdigest())
        self.assertEqual(rejected_observation(rejection)["status"], "same-date-api-response-not-xml")
        self.assertEqual(len(failed["attempts"]), 4)
        selected = failed["subsequent_same_date_xml_response"]
        self.assertEqual(selected["status"], "official-asof-populated-candidate")
        self.assertTrue(failed["no_intervening_catalogued_enforcement_date"])
        self.assertEqual({body["sha256"] for body in failed["neighboring_date_responses"]}, {selected["sha256"]})
        modified = json.loads(rejection)
        modified["attempts"][0]["media_type"] = "application/xml"
        with self.assertRaisesRegex(ValueError, "expected HTTP 200 HTML"):
            rejected_observation(json_bytes(modified))

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires archived exact and official date XML")
    def test_all_57_pairs_replay_and_nonempty_body_cannot_pass_as_empty(self):
        root = Path("data")
        observation = evaluate(root, DEFAULT_SCAN.read_bytes(), DEFAULT_FAILURE.read_bytes(), Path("evidence"), offline=True)
        self.assertEqual(json_bytes(observation), self.raw)
        source = next(row for row in observation["exact_xmls"] if row["physical_shape"]["status"] == "populated-exact-revision-xml")
        document, view = exact_body(root, source["revision"], source["sha256"], offline=True)
        with self.assertRaisesRegex(ValueError, "not the positively observed empty XML shape"):
            empty_shape(root, document, view)


if __name__ == "__main__":
    unittest.main()
