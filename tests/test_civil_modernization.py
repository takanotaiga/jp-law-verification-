from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.civil_mortgage_priority import NAMESPACE as MORTGAGE_NAMESPACE
from jplaw.civil_mortgage_priority import audit as audit_mortgage, generate as generate_mortgage, oracle, worlds
from jplaw.prove import check
from jplaw.source import json_bytes
from jplaw.whole_article_replacement import NAMESPACE, audit, generate


REVIEW = Path("research/civil-modernization-history.json")
NDL = Path("evidence/historical-ndl-index-gaps.json")
REPLAY = Path("evidence/historical-civil-modernization-replay.json")
CERTIFICATES = Path("evidence/cases/CivilModernizationHistoricalCertificates.lean")
MORTGAGE = Path("evidence/civil-mortgage-priority.json")
MORTGAGE_CERTIFICATES = Path("evidence/cases/CivilMortgagePriorityCertificates.lean")


def read(path):
    return json.loads(path.read_bytes())


class CivilModernizationTests(unittest.TestCase):
    def test_kernel_rejects_stale_predecessor_and_incomplete_article(self):
        report = read(REPLAY)
        source, bindings = generate(report)
        self.assertEqual(source, CERTIFICATES.read_bytes())
        valid, trace = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, trace)

        after = deepcopy(report)
        default_event, = [r for r in after["reviews"] if r["basis"] == "general-statutory-default"]
        default_event["latest"] = report["baseline"]["date"]
        missing = deepcopy(report)
        missing["reviews"].pop()
        truncated = deepcopy(report)
        truncated["baseline"]["articles"]["374"]["comparison"].pop()
        for alteration in (after, missing, truncated):
            altered, mutation_bindings = generate(alteration)
            with TemporaryDirectory() as directory:
                path = Path(directory) / "Altered.lean"
                path.write_bytes(altered)
                valid, trace = check(path, mutation_bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, trace)
            self.assertIn("type mismatch", trace)

    def test_oracle_preserves_registration_consent_and_unresolved_applicability(self):
        self.assertEqual(len(worlds()), 243)
        self.assertFalse(oracle(True, True, True, True, False))
        self.assertFalse(oracle(True, True, True, False, True))
        self.assertTrue(oracle(True, True, False, None, True))
        self.assertIsNone(oracle(True, True, None, False, True))
        self.assertIsNone(oracle(None, True, True, True, True))

    def test_kernel_rejects_bypassing_the_registration_comparison(self):
        source, bindings = generate_mortgage(read(MORTGAGE))
        self.assertEqual(source, MORTGAGE_CERTIFICATES.read_bytes())
        valid, trace = check(MORTGAGE_CERTIFICATES, bindings, axiom_free=True, namespace=MORTGAGE_NAMESPACE)
        self.assertTrue(valid, trace)
        mutated = source.replace(b"effective facts == expected", b"effective {facts with priorityChangeRegistered := .yes} == expected")
        self.assertNotEqual(source, mutated)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "ChangedMortgage.lean"
            path.write_bytes(mutated)
            valid, trace = check(path, bindings, axiom_free=True, namespace=MORTGAGE_NAMESPACE)
        self.assertFalse(valid, trace)
        self.assertIn("type mismatch", trace)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialCivilModernizationTests(unittest.TestCase):
    def test_all_replacement_units_and_the_historical_reference_shift_are_bound(self):
        recipe, ndl = read(REVIEW), read(NDL)
        report = audit(Path("data"), recipe, ndl, offline=True)
        self.assertEqual(json_bytes(report), json_bytes({k: v for k, v in read(REPLAY).items() if k != "inputs"}))
        self.assertEqual(report["inventory"]["counts"], {"both": 48, "ndl-only": 7, "egov-only": 2})
        self.assertEqual(len(report["reviews"]), 56)
        self.assertEqual(sum(len(a["units"]) for a in report["baseline"]["articles"].values()), 5)
        reference = report["baseline"]["renumbered_reference"]
        self.assertEqual((reference["referencing_article"], reference["old_article"], reference["new_article"]), (50, 374, 375))
        self.assertEqual(len(report["baseline"]["commencement"]["attestations"]), 2)

        altered = deepcopy(recipe)
        altered["reviews"]["平成16年法律第124号"]["blocks"].pop()
        with self.assertRaisesRegex(ValueError, "clauses differ from the NDL index"):
            audit(Path("data"), altered, ndl, offline=True)

    def test_mortgage_priority_binds_agreement_consent_registration_and_transition(self):
        report = audit_mortgage(Path("data"), read(REPLAY), offline=True)
        self.assertEqual(json_bytes(report), json_bytes({k: v for k, v in read(MORTGAGE).items()
                                                        if k not in {"historical_sha256", "evaluation"}}))
        self.assertEqual(len(report["egov"]["paragraphs"]), 2)
        self.assertEqual(report["house"]["transition"]["anchor"], "DA02656")
