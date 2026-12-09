from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.history_national_empty_main import NAMESPACE, REPORT, RURAL, SCAN, evaluate, generate, selection
from jplaw.prove import check
from jplaw.source import json_bytes


PROOF = Path("evidence/cases/NationalEmptyMainCertificates.lean")
MANIFEST = Path("evidence/history-national-first-spread-empty-main-certificates.json")


class NationalEmptyMainTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_pair_counts_keep_the_bodies_and_scope_distinct(self):
        result = self.report
        self.assertEqual((result["candidate_pairs"], result["source_occurrences"]), (40, 10))
        self.assertEqual(result["distinct_empty_exact_bodies"], 9)
        self.assertEqual(result["distinct_populated_exact_bodies"], 3)
        self.assertEqual(result["prior_specialized_overlap"]["exact_empty_bodies_reused"], 8)
        self.assertEqual(result["prior_specialized_overlap"]["source_occurrences_repeated"], 0)
        self.assertEqual(result["candidate_pair_dispositions"], {
            "direct-date-xml-address-present": 36,
            "direct-date-json-address-present": 3,
            "pre-api-floor-enacted-address-present-in-populated-candidate": 1,
        })
        empty = [r["physical_shape"] for r in result["exact_xmls"]
                 if r["physical_shape"]["status"] == "empty-main-and-supplement-xml"]
        self.assertTrue(all([row[key] for key in ("main_children", "supplement_children", "xml_sentences")] == [0, 0, 0]
                            for row in empty))

    def test_retains_primary_rural_authority_and_distinct_transition(self):
        early = self.report["pre_floor_rural"]
        self.assertEqual(early["rejected_selector"]["body"]["code"], "400044")
        text = early["primary_evidence"]
        self.assertEqual(text["commencement"], "2016-04-01")
        self.assertEqual(text["later_enactment"]["transition"][0][0], "DA01184")
        self.assertEqual([row["address"] for row in text["matched_rural_addresses"]],
                         [["8", "4", ""], ["8", "5", ""], ["8", "7", ""]])
        older, = [r for r in self.report["references"] if r["asof"] == "2016-04-20"]
        self.assertEqual(older["law"], RURAL)
        self.assertEqual(older["citation"]["address"], ["8", "4", ""])
        self.assertIn("及び第五項", older["citation"]["source_text"])
        self.assertTrue(older["disposition"].startswith("pre-api-floor"))

    def test_certificate_rejects_a_wrong_observed_address(self):
        lean, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(PROOF.read_bytes(), lean)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        valid, output = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        self.report["references"][0]["populated_exact_candidate"]["witness"]["address"] = ["11", "", ""]
        mutant, bindings = generate(self.report)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Mutant.lean"
            path.write_bytes(mutant)
            valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires original scan and dated legal sources")
    def test_independent_replay_and_drop_detection(self):
        scan = SCAN.read_bytes()
        self.assertEqual(json_bytes(evaluate(Path("data"), scan, offline=True)), REPORT.read_bytes())
        mutated = json.loads(scan)
        source = selection(mutated)[0]
        source["targets"].pop(0)
        with self.assertRaises(ValueError):
            selection(mutated)


if __name__ == "__main__":
    unittest.main()
