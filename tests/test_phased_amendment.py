from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.phased_amendment import NAMESPACE, date_of, evaluate, generate, parse_calendar, parse_edits
from jplaw.prove import check
from jplaw.source import json_bytes


HISTORY = Path("evidence/local-government-history.json")
PREVIOUS = Path("evidence/local-government-linked-commencement.json")
REVIEW = Path("research/local-government-phased-amendment.json")
REPORT = Path("evidence/local-government-phased-amendment.json")
PROOFS = Path("evidence/cases/PhasedAmendmentCertificates.lean")
MANIFEST = Path("evidence/local-government-phased-amendment-certificates.json")


def read(path):
    return json.loads(path.read_bytes())


class PhasedAmendmentTests(unittest.TestCase):
    def test_item_range_relative_addresses_and_quoted_punctuation(self):
        report = read(REPORT)["article_two"]
        edits = parse_edits(report["source"]["text"])
        self.assertEqual(edits[0]["coordinates"], [[2, 3, 4], [2, 3, 5], [2, 3, 6]])
        self.assertEqual(edits[1]["coordinates"], [[2, 3, 8]])
        self.assertEqual(edits[-1]["coordinates"], [[2, 5, 4]])
        self.assertIn("（普通地方公共団体", edits[2]["old"])
        for mutated in (
            report["source"]["text"].replace("第四号から第六号", "第六号から第四号"),
            report["source"]["text"].replace("同項第八号中", "同項第五号中"),
            report["source"]["text"].replace("第二条第三項第四号", "同項第四号", 1),
            report["source"]["text"].removesuffix("る。"),
        ):
            with self.assertRaises(ValueError):
                parse_edits(mutated)

    def test_calendar_separates_application_and_refuses_ambiguous_subject(self):
        recorded = read(REPORT)["schedule"]
        calendar = parse_calendar(recorded["source"], "1963-06-08")
        self.assertEqual([branch["date"] for branch in calendar["branches"]],
                         ["1963-06-08", "1964-01-01", "1964-04-01"])
        self.assertEqual(calendar["application"]["first_fiscal_year"], 1964)
        self.assertIsNone(date_of(calendar, [2, 3, 8], None))
        self.assertIsNone(date_of(calendar, [2, 3, 8], True))
        self.assertEqual(date_of(calendar, [2, 5, 4], False), "1964-04-01")
        source = recorded["source"]["text"].replace("昭和三十九年一月一日", "同年一月一日")
        with self.assertRaisesRegex(ValueError, "antecedent"):
            parse_calendar({"text": source}, "1963-06-08")

    def test_manifest_and_kernel_reject_mutated_article_date_and_fiscal_year(self):
        report = read(REPORT)
        source, bindings = generate(report)
        manifest = read(MANIFEST)
        self.assertEqual(source, PROOFS.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        self.assertEqual(sha256(source).hexdigest(), manifest["lean_sha256"])
        for name, expected in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(name).read_bytes()).hexdigest(), expected)
        accepted, log = check(PROOFS, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(accepted, log)
        for mode in ("item", "phases", "fiscal", "intervening"):
            changed = deepcopy(report)
            if mode == "item":
                changed["article_two"]["edits"][1]["targets"][0]["coordinate"] = [2, 5, 8]
            elif mode == "phases":
                changed["article_two"]["edits"][2]["targets"][0]["date"] = "1964-01-01"
            elif mode == "fiscal":
                changed["finance"]["first_fiscal_year_start"] = "1964-01-01"
            else:
                changed["intervening_amendments"][0]["schedule"]["general"]["latest"] = "1964-04-01"
            lean, names = generate(changed)
            with self.subTest(mode=mode), TemporaryDirectory() as directory:
                path = Path(directory) / "Mutation.lean"
                path.write_bytes(lean)
                passed, trace = check(path, names, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(passed, trace)
                self.assertIn("error:", trace)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires official legislation and Diet proceedings")
class OfficialPhasedAmendmentTests(unittest.TestCase):
    def test_replay_discrepancy_and_seven_item_dates(self):
        actual = evaluate(Path("data"), read(HISTORY), read(PREVIOUS), read(REVIEW), offline=True)
        saved = {k: v for k, v in read(REPORT).items() if k != "inputs"}
        self.assertEqual(json_bytes(actual), json_bytes(saved))
        finding = actual["opening_number_finding"]
        self.assertEqual(finding["printed"]["number"], "昭和22年法律第76号")
        self.assertEqual(finding["intended"]["number"], "昭和22年法律第67号")
        self.assertEqual(finding["signed_original_text"], "unverified")
        edits = {tuple(t["coordinate"]): t["date"] for e in actual["article_two"]["edits"] for t in e["targets"]}
        self.assertEqual(edits.pop((2, 3, 8)), "1963-06-08")
        self.assertEqual(list(edits.values()), ["1964-04-01"] * 6)
        self.assertEqual(actual["finance"]["commencement"], "1964-01-01")
        self.assertEqual(actual["finance"]["first_fiscal_year_start"], "1964-04-01")
        earlier, = actual["intervening_amendments"]
        self.assertEqual([row["coordinate"] for row in earlier["same_addresses"]], [[2, 3, 6], [2, 5, 4]])

    def test_incomplete_inputs_fail_closed(self):
        base = read(REVIEW)
        for mode in ("title-mismatch", "omitted-intervening-event", "altered-testimony"):
            revised = deepcopy(base)
            if mode == "title-mismatch":
                revised["target_law"]["printed_number_catalogue"] = revised["target_law"]["catalogue"]
            elif mode == "omitted-intervening-event":
                revised["intervening_amendments"] = []
            else:
                revised["proceedings"][0]["quote"] += "改変"
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                evaluate(Path("data"), read(HISTORY), read(PREVIOUS), revised, offline=True)
