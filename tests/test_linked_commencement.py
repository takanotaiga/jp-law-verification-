from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.linked_commencement import NAMESPACE, evaluate, generate, linked_clause, select
from jplaw.prove import check
from jplaw.source import json_bytes


HISTORY = Path("evidence/local-government-history.json")
EARLIER = Path("evidence/local-government-early-commencement.json")
PREVIOUS = Path("evidence/local-government-amendment-calendar.json")
REVIEW = Path("research/local-government-linked-commencement.json")
REPORT = Path("evidence/local-government-linked-commencement.json")
PROOFS = Path("evidence/cases/LinkedCommencementCertificates.lean")
MANIFEST = Path("evidence/local-government-linked-commencement-certificates.json")
DISASTER = "0000053883"
URBAN = "0000059988"


def read(path):
    return json.loads(path.read_bytes())


class LinkedCommencementTests(unittest.TestCase):
    def test_qualified_reference_and_partial_selector(self):
        records = read(REPORT)["cases"]
        case = records[DISASTER]
        exception, = linked_clause(case["schedule"], case["parent"], case["source"]["promulgated"], case["alias"])
        self.assertTrue(exception["partial"])
        self.assertEqual(exception["separate_application"], "昭和三十七年度分の国庫負担金から適用する。")
        day = case["parent_calendar"]["window"]
        self.assertIsNone(select(day, ("main", "条", 3), [exception]))
        self.assertEqual(select(day, ("supplement", "条", 3), [exception]), day)
        self.assertEqual(select(day, ("main", "項", 3), [exception]), day)
        with self.assertRaisesRegex(ValueError, "does not establish"):
            linked_clause(case["schedule"], {**case["parent"], "law_number": "昭和36年法律第224号"},
                          case["source"]["promulgated"], case["alias"])

    def test_manifest_and_kernel_reject_mutated_dates_scope_and_eligibility(self):
        report = read(REPORT)
        data, names = generate(report)
        manifest = read(MANIFEST)
        self.assertEqual(data, PROOFS.read_bytes())
        self.assertEqual(names, manifest["bindings"])
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        self.assertEqual(sha256(data).hexdigest(), manifest["lean_sha256"])
        for name, fingerprint in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(name).read_bytes()).hexdigest(), fingerprint)
        accepted, log = check(PROOFS, names, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(accepted, log)
        for mutation in ("exception-scope", "before-order-publication", "outside-statutory-window", "article-two"):
            changed = deepcopy(report)
            urban = changed["cases"][URBAN]
            if mutation == "exception-scope":
                urban["exceptions"][0]["coordinate"][-1] = 6
            elif mutation == "before-order-publication":
                urban["parent_calendar"]["order"]["promulgated"] = "1969-06-15"
            elif mutation == "outside-statutory-window":
                urban["parent_calendar"]["statutory_window"]["latest"] = "1969-06-13"
            else:
                urban["target"]["articles"].append([2])
            bad, bindings = generate(changed)
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                path = Path(directory) / "Mutation.lean"
                path.write_bytes(bad)
                accepted, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(accepted, log)
                self.assertIn("error:", log)
        changed = data.decode().replace("none = Regime.unresolved", "none = Regime.amended")
        self.assertNotEqual(data.decode(), changed)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Unresolved.lean"
            path.write_text(changed)
            accepted, log = check(path, names, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(accepted, log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialLinkedCommencementTests(unittest.TestCase):
    def test_reproduce_dates_and_precommencement_edges(self):
        computed = evaluate(Path("data"), read(HISTORY), read(EARLIER), read(PREVIOUS), read(REVIEW), offline=True)
        saved = {k: v for k, v in read(REPORT).items() if k != "inputs"}
        self.assertEqual(json_bytes(computed), json_bytes(saved))
        cases = computed["cases"]
        self.assertEqual([row["resolved_window"]["earliest"] for row in cases.values()],
                         ["1950-06-01", "1952-08-01", "1962-07-10", "1969-06-14"])
        self.assertEqual(computed["counts"]["pre_commencement_amendment_pairs"], 10)
        self.assertEqual(len(computed["priority_remaining"]), 22)
        self.assertEqual([row["window"]["earliest"] for row in cases[URBAN]["followup_amendments"] if "window" in row],
                         ["1969-06-14", "1969-06-03"])
        self.assertEqual(cases[URBAN]["parent_calendar"]["bridge_exception"]["window"]["earliest"], "1968-06-15")
        self.assertEqual(cases[URBAN]["savings_clause"]["fact_specific_application"], "unverified")
        self.assertEqual(len(cases[URBAN]["savings_clause"]["statutes"]), 9)
        for identifier in (DISASTER, URBAN):
            self.assertFalse(cases[identifier]["parent_calendar"]["order"]["manifest"]["image_content_checked"])

    def test_missing_review_and_wrong_authority_fail(self):
        original = read(REVIEW)
        for kind in ("missing-catalogue-edge", "different-reviewed-span", "different-archive-manifest"):
            review = deepcopy(original)
            case = review["cases"][-1]
            if kind == "missing-catalogue-edge":
                case["amendments"].pop()
            elif kind == "different-reviewed-span":
                case["amendments"][-1]["sha256"] = "0" * 64
            else:
                case["order"]["manifest_sha256"] = "0" * 64
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                evaluate(Path("data"), read(HISTORY), read(EARLIER), read(PREVIOUS), review, offline=True)
