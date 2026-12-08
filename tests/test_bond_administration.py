from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.bond_administration import NAMESPACE, assessment, audit, generate, matrix, oracle
from jplaw.prove import check


REPORT = Path("evidence/bond-administration-applicability.json")
CERTIFICATES = Path("evidence/cases/BondAdministrationCertificates.lean")


def load(path):
    return json.loads(Path(path).read_bytes())


class BondAdministrationTests(unittest.TestCase):
    def test_oracle_preserves_unresolved_facts_and_applies_known_exclusion(self):
        p = {"first_day": "2007-09-30", "last_day": "2015-05-01", "minimum_exempt_amount_yen": 100_000_000}
        facts = {"day": p["last_day"], "legacy": False, "issues": True, "secured_trust_case": False,
                 "delegated_exception": False, "minimum_bond_yen": 99_999_999}
        self.assertEqual(oracle(p, facts), [True, False])
        self.assertEqual(oracle(p, {**facts, "minimum_bond_yen": 100_000_000}), [False, False])
        self.assertEqual(oracle(p, {**facts, "delegated_exception": None}), [None, False])
        self.assertEqual(oracle(p, {**facts, "legacy": None}), [None, None])
        self.assertEqual(oracle(p, {**facts, "secured_trust_case": True, "delegated_exception": None,
                                    "minimum_bond_yen": None}), [False, True])
        self.assertEqual(oracle(p, {**facts, "day": "2015-05-02"}), [None, None])
        self.assertEqual(sum(len(rows) for rows in matrix(p).values()), 1296)

    def test_lean_rejects_moving_the_minimum_individual_bond_amount(self):
        report = load(REPORT)
        source, bindings = generate(report)
        self.assertEqual(source, CERTIFICATES.read_bytes())
        okay, log = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(okay, log)
        altered = source.decode().replace("20150501, 100000000⟩", "20150501, 100000001⟩", 1)
        self.assertNotEqual(altered.encode(), source)
        with TemporaryDirectory() as folder:
            file = Path(folder) / "ShiftedBondAmount.lean"
            file.write_text(altered, encoding="utf-8")
            valid, log = check(file, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, log)
            self.assertIn("type mismatch", log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialBondAdministrationTests(unittest.TestCase):
    def test_required_source_scope_and_original_transition_are_source_bound(self):
        company = load("evidence/historical-company-act-replay.json")
        secured = load("evidence/historical-secured-bonds-comparison.json")
        form = audit(Path("data"), company, secured, offline=True)
        result = load(REPORT)
        self.assertEqual(form, {k: v for k, v in result.items() if k not in {"inputs", "assessment"}})
        self.assertEqual(assessment(form), result["assessment"])
        self.assertEqual(form["parameters"]["minimum_exempt_amount_yen"], 100_000_000)
        self.assertEqual(form["sources"]["legacy_transition"]["anchor"], "CA00284")
        changed = deepcopy(secured)
        changed["comparison"][1]["text"] = changed["comparison"][1]["text"].replace("信託会社", "会社")
        with self.assertRaisesRegex(ValueError, "differs from the independent XML"):
            audit(Path("data"), company, changed, offline=True)
