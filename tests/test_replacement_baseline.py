from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.replacement_baseline import NAMESPACE, audit, catalogue_clauses, commencement_bound, generate, projection
from jplaw.prove import check


REPORT = Path("evidence/historical-civil-rehabilitation-replay.json")
REVIEW = Path("research/civil-rehabilitation-insertion.json")
NDL = Path("evidence/historical-ndl-index-gaps.json")
CERTIFICATES = Path("evidence/cases/CivilRehabilitationCertificates.lean")
EDIT = ("CA00472", "第二百三十九条第五項第二号中「十年」を「七年」に改め、"
                   "同号ハ中「第三百六十六条ノ十一」を「第二百五十二条第一項」に、「免責」を「免責許可」に改める。")


def load(path):
    return json.loads(path.read_bytes())


class ReplacementBaselineTests(unittest.TestCase):
    def test_several_catalogue_clauses_carry_the_same_supplement_qualifier(self):
        self.assertEqual(catalogue_clauses({"note": "〔法律附則三二・三五条による改正〕"}),
                         [(True, 32), (True, 35)])
        with self.assertRaisesRegex(ValueError, "Unparsed"):
            catalogue_clauses({"note": "〔法律第三十二条による改正〕〔別規定も改正〕"})

    def test_commencement_bound_rejects_unreviewed_exception(self):
        clause = "第一条　この法律は、公布の日から起算して六月を超えない範囲内において政令で定める日から施行する。"
        self.assertEqual(commencement_bound("2000-11-29", clause), "2001-05-29")
        with self.assertRaisesRegex(ValueError, "unreviewed exception"):
            commencement_bound("2000-11-29", clause + "ただし、第一条は公布の日から施行する。")

    def test_paragraph_qualification_and_whole_article_watch(self):
        scope = {"paragraph_edit": EDIT[0]}
        self.assertEqual(projection([EDIT], (239, 1), scope)["paragraph_edits"][0]["address"], [239, 5, 2])
        for watch in [(239, 0), (239, 5)]:
            with self.subTest(watch=watch), self.assertRaisesRegex(ValueError, "may affect"):
                projection([EDIT], watch, scope)
        with self.assertRaisesRegex(ValueError, "Unsupported paragraph-local"):
            projection([(EDIT[0], EDIT[1] + "第一項を削る。")], (239, 1), scope)
        with self.assertRaisesRegex(ValueError, "may affect"):
            projection([("another", "第二百三十八条から第二百四十条までを削る。")], (239, 1), {})

    def test_lean_checks_the_record_and_rejects_impact_on_watched_paragraph(self):
        source, bindings = generate(load(REPORT))
        self.assertEqual(source, CERTIFICATES.read_bytes())
        valid, log = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        for mutation in ["(239, some 1)", "(239, none)"]:
            altered = source.decode().replace("(239, some 5)", mutation, 1)
            self.assertNotEqual(altered.encode(), source)
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                path = Path(directory) / "OverlappingParagraph.lean"
                path.write_text(altered, encoding="utf-8")
                ok, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(ok, log)
                self.assertIn("type mismatch", log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialReplacementBaselineTests(unittest.TestCase):
    def test_reconstruction_and_substantive_change_control(self):
        result = audit(Path("data"), load(REVIEW), load(NDL), offline=True)
        expected = load(REPORT)
        self.assertEqual(json.loads(json.dumps(result)), {k: v for k, v in expected.items() if k != "inputs"})
        self.assertEqual(len(result["publications"]), 23)
        self.assertEqual(Counter(r["target_ndl_id"] for r in result["scope_checks"]),
                         {"0000086310": 20, "0000098353": 2, "0000093675": 1,
                          "0000102829": 2, "0000106761": 1})
        self.assertIn("十年以内", result["control"]["before"])
        self.assertIn("七年以内", result["control"]["after"])
        self.assertEqual(result["citation"]["asof"], "2014-12-01")

    def test_missing_catalogue_clause_and_truncated_other_law_scope_are_rejected(self):
        review = load(REVIEW)
        removed = deepcopy(review)
        removed["regions"] = [r for r in removed["regions"] if r["start"] != "CA12888"]
        with self.assertRaisesRegex(ValueError, "every NDL amendment clause"):
            audit(Path("data"), removed, load(NDL), offline=True)
        reviewed = next(r for r in review["regions"] if r["start"] == "CA12888")
        reviewed["other_law_spans"].pop()
        with self.assertRaisesRegex(ValueError, "may affect"):
            audit(Path("data"), review, load(NDL), offline=True)
