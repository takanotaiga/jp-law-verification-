from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.local_government_history import LAW, apply_edits, evaluate as history, scan
from jplaw.municipal_designation import NAMESPACE, conjunction_oracle, evaluate, generate, model_worlds, oracle
from jplaw.prove import check
from jplaw.source import json_bytes


HISTORY = Path("evidence/local-government-history.json")
MODEL = Path("evidence/municipal-designation.json")
CERTIFICATES = Path("evidence/cases/MunicipalDesignationCertificates.lean")
NDL = Path("evidence/historical-ndl-index-gaps.json")
BRIDGES = Path("evidence/historical-earliest-edition-bridges.json")


def read(path):
    return json.loads(path.read_bytes())


class MunicipalTests(unittest.TestCase):
    def test_scope_candidates_do_not_resolve_unqualified_or_quoted_references(self):
        source = [
            ("h", "（地方自治法の一部改正）"),
            ("open", "第四条　地方自治法の一部を次のように改正する。"),
            ("inside", "第二百四十条から第二百六十条までの規定を削る。"),
            ("inside2", "第三十条中「第二百五十二条の十九」を「第二条」に改める。"),
            ("next", "第五条　別の法律の一部を次のように改正する。"),
            ("outside", "第二百五十二条の十九第一項を改める。"),
        ]
        result = scan(source, "改正", "事例")
        self.assertEqual(result["effect_on_watched_provisions"], "unverified")
        self.assertEqual(result["blocks"][0]["qualification"], "unqualified-title-and-heading")
        self.assertEqual([marker["anchor"] for marker in result["blocks"][0]["markers"]], ["inside", "inside2"])
        self.assertEqual(result["blocks"][0]["markers"][0]["ranges"], ["第二百四十条から第二百六十条まで"])
        self.assertEqual(scan(source[1:], "改正", "事例")["routing"], "unclassified")
        wrong_identity = [("o", "第四条　地方自治法（昭和二十二年法律第二号）の一部を次のように改正する。")]
        self.assertEqual(scan(wrong_identity, "改正", "事例")["routing"], "unclassified")

    def test_literal_replay_requires_all_recorded_occurrences(self):
        proof = read(HISTORY)["text_evidence"]
        edits = proof["reform"]["leader_edits"]
        self.assertEqual(apply_edits(proof["original"]["leader"], edits), proof["reform"]["replayed_leader"])
        with self.assertRaisesRegex(ValueError, "occurrence count"):
            apply_edits(proof["original"]["leader"].replace(edits[-1]["old"], "処理する", 1), edits)

    def test_oracle_coverage_threshold_designation_and_delegated_function(self):
        self.assertEqual(sum(1 for _ in model_worlds(500000)), 972)
        all_true = (True, True, True, True, True)
        self.assertTrue(oracle(500000, 500000, all_true))
        self.assertFalse(oracle(500000, 499999, all_true))
        self.assertIsNone(oracle(500000, None, all_true))
        self.assertFalse(oracle(500000, 622890, (True, False, True, True, True)))
        self.assertIsNone(oracle(500000, 622890, (True, True, True, True, None)))
        self.assertIsNone(conjunction_oracle((True, True, True, None)))
        self.assertFalse(conjunction_oracle((None, True, True, False)))

    def test_kernel_rejects_earlier_citation_and_inclusive_boundary_bypass(self):
        report = read(MODEL)
        source, bindings = generate(report)
        self.assertEqual(source, CERTIFICATES.read_bytes())
        valid, trace = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, trace)
        # Both edits preserve parseable Lean, but violate a checked source or model boundary.
        altered = deepcopy(report)
        altered["order"]["query_dates_with_same_order_edition"][0] = "2015-03-31"
        boundary = source.replace(b"authority 500000 facts == expected", b"authority 500001 facts == expected")
        self.assertNotEqual(boundary, source)
        for content, manifest in ((boundary, bindings), generate(altered)):
            with TemporaryDirectory() as directory:
                path = Path(directory) / "Mutation.lean"
                path.write_bytes(content)
                valid, trace = check(path, manifest, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, trace)
            self.assertRegex(trace, r"type mismatch|tactic 'decide' proved that the proposition")

    def test_published_evidence_distinguishes_date_specific_exception_from_general_date(self):
        evidence = read(HISTORY)
        items = {change["item"]: change for change in evidence["dated_item_changes"]}
        self.assertEqual(items["6"]["clause_date"], "2014-10-01")
        self.assertEqual(items["6"]["general_date"], "2015-04-01")
        self.assertEqual(items["8_2"]["clause_date"], "2015-04-01")
        self.assertEqual(items["9_2"]["clause_date"], "2015-04-01")
        self.assertEqual(len(evidence["citations"]), 3)
        self.assertEqual(evidence["citation_date_text_recovery"], "unverified")
        for item in evidence["prepublication_observations"]:
            self.assertLess(item["stated_general_date"], item["promulgated"])
            self.assertEqual(item["clause_legal_effect"], "unverified")


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived House, e-Gov and e-Stat sources")
class OfficialMunicipalTests(unittest.TestCase):
    def test_archive_and_independent_census_rows_replay(self):
        archived = read(HISTORY)
        expected_hashes = {row["record"]["law_number"]: row["house"]["sha256"] for row in archived["amendments"]}
        result = history(Path("data"), read(NDL), read(BRIDGES)["laws"][LAW], offline=True, pinned=expected_hashes)
        self.assertEqual(json_bytes(result), json_bytes({k: v for k, v in archived.items() if k != "inputs"}))
        self.assertEqual(result["counts"]["inventory"], {"both": 451, "ndl-only": 17, "egov-only": 7})
        observed = evaluate(Path("data"), archived, offline=True)
        self.assertEqual(json_bytes(observed), json_bytes({k: v for k, v in read(MODEL).items()
                                                          if k not in {"historical_sha256", "model_evaluation"}}))
        self.assertEqual(len(observed["order"]["names"]), 20)
        self.assertEqual([len(data["cities"]) for data in observed["censuses"]], [786, 790])
        self.assertEqual([len(data["observed_at_threshold_without_order_designation"])
                          for data in observed["censuses"]], [8, 8])
