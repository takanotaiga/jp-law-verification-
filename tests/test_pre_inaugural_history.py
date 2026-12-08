from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.local_government_definition import bound_document
from jplaw.pre_inaugural_history import NAMESPACE, evaluate, forward_reference, generate
from jplaw.prove import check
from jplaw.source import json_bytes


HISTORICAL = Path("evidence/local-government-history.json")
COMMENCEMENT = Path("evidence/local-government-commencement.json")
DEFINITION = Path("evidence/local-government-definition.json")
REVIEW = Path("research/local-government-preinaugural.json")
REPORT = Path("evidence/local-government-preinaugural.json")
CERTIFICATES = Path("evidence/cases/PreInauguralHistoryCertificates.lean")
FORWARD, BUILDING = "0000085725", "0000084316"


def read(path):
    return json.loads(path.read_bytes())


class PreInauguralHistoryTests(unittest.TestCase):
    def test_kernel_rejects_lower_bound_scope_and_priority_set_mutations(self):
        report = read(REPORT)
        self.assertEqual(len(report["screen"]), 200)
        self.assertEqual(len(report["findings"]), 4)
        source, bindings = generate(report)
        self.assertEqual(source, CERTIFICATES.read_bytes())
        valid, log = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        for mutation in ("too-early", "exception-restored", "missing-late-window"):
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                changed = deepcopy(report)
                if mutation == "too-early":
                    changed["findings"][FORWARD]["fixed_floor"] = "2000-03-31"
                elif mutation == "exception-restored":
                    changed["findings"][BUILDING]["new_exception_scope"]["ranges"].append([[11], [12]])
                else:
                    changed["findings"].pop(BUILDING)
                raw, bindings = generate(changed)
                path = Path(directory) / "Mutation.lean"
                path.write_bytes(raw)
                valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, log)
                self.assertIn("error:", log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires official archived enactments")
class OfficialPreInauguralHistoryTests(unittest.TestCase):
    def test_independent_date_census_and_all_four_priority_enactments_replay(self):
        report = read(REPORT)
        actual = evaluate(Path("data"), read(HISTORICAL), read(COMMENCEMENT), read(DEFINITION), read(REVIEW), offline=True)
        self.assertEqual(json_bytes(actual), json_bytes({k: v for k, v in report.items() if k != "inputs"}))
        self.assertEqual(actual["findings"][FORWARD]["resolved_bounds"]["earliest"], "2000-04-01")
        self.assertEqual(actual["findings"][FORWARD]["exact_commencement"], "unverified")

    def test_wrong_numbered_rule_group_is_rejected(self):
        row = next(law for law in read(HISTORICAL)["amendments"] if law["ndl_id"] == FORWARD)
        document, _ = bound_document(Path("data"), row, offline=True)
        review = read(REVIEW)[FORWARD]
        review["commencement"][1] = "DA00119"
        with self.assertRaisesRegex(ValueError, "entire reviewed commencement clause"):
            forward_reference(document, row, review, "2000-04-01")
