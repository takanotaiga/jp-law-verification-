from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.delegated_bond_exception import NAMESPACE, audit, generate, oracle
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/bond-delegation-applicability.json")
REVIEW = Path("research/bond-delegation.json")
CERTIFICATES = Path("evidence/cases/BondDelegationCertificates.lean")


def load(path):
    return json.loads(path.read_bytes())


class DelegatedBondExceptionTests(unittest.TestCase):
    def test_independent_rational_oracle_preserves_strict_boundary(self):
        self.assertIs(oracle((True, True, 149, 3), 50), True)
        self.assertIs(oracle((True, True, 150, 3), 50), False)
        self.assertIs(oracle((True, True, 151, 3), 50), False)
        self.assertIsNone(oracle((True, True, 0, 0), 50))
        self.assertIsNone(oracle((True, True, 2, 3), 50))
        self.assertIsNone(oracle((True, None, 149, 3), 50))
        self.assertIsNone(oracle((None, True, 149, 3), 50))

    def test_lean_rejects_changing_the_strict_cutoff(self):
        source, bindings = generate(load(REPORT))
        self.assertEqual(source, CERTIFICATES.read_bytes())
        okay, log = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(okay, log)
        changed = source.decode().replace("delegatedException e k 50", "delegatedException e k 51", 1)
        self.assertNotEqual(changed.encode(), source)
        with TemporaryDirectory() as folder:
            mutant = Path(folder) / "IncreasedCutoff.lean"
            mutant.write_text(changed, encoding="utf-8")
            valid, log = check(mutant, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, log)
            self.assertIn("type mismatch", log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialDelegatedBondExceptionTests(unittest.TestCase):
    def test_replays_ministry_publication_and_egov_comparator(self):
        spec = load(REVIEW)
        report = audit(Path("data"), spec, offline=True)
        prior = load(REPORT)
        self.assertEqual(json_bytes(report), json_bytes({k: v for k, v in prior.items()
                                                        if k not in {"review_sha256", "evaluation"}}))
        self.assertEqual(report["formula"]["exclusive_limit"], 50)
        self.assertEqual(prior["evaluation"]["worlds"], 162)
        self.assertTrue(report["commencement_evidence"]["omitted_egov_sentences"])
        self.assertEqual(report["commencement_evidence"]["edition_specific_case_applicability"], "unverified")
        altered = deepcopy(spec)
        altered["path"] = altered["path"].replace("Article[1]", "Article[2]")
        with self.assertRaisesRegex(ValueError, "disagree on Article 169"):
            audit(Path("data"), altered, offline=True)
