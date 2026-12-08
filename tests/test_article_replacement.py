from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.article_replacement import NAMESPACE, audit, generate, indirect_scope, scopes
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/historical-secured-bonds-comparison.json")
REVIEW = Path("research/secured-bonds-replacement.json")
CERTIFICATES = Path("evidence/cases/SecuredBondsReplacementCertificates.lean")
NDL = Path("evidence/historical-ndl-index-gaps.json")
LEGACY = Path("evidence/historical-house-legacy-audit.json")
PREDECESSORS = Path("research/secured-bonds-predecessors.json")


def load(path):
    return json.loads(path.read_bytes())


class ArticleReplacementTests(unittest.TestCase):
    def test_scope_rejects_legacy_article_ranges_and_chapter_replacement(self):
        with self.assertRaisesRegex(ValueError, "may reach Article 2"):
            scopes([("CA001", "第一條乃至第三條ヲ削ル")], 2)
        with self.assertRaisesRegex(ValueError, "Unscoped chapter"):
            scopes([("CA001", "第一章を次のように改める。")], 2)
        self.assertEqual(scopes([("CA001", "第四條乃至第七條ヲ削ル")], 2)["candidate_ranges"], [[4, 7]])

    def test_supplementary_scope_distinguishes_identical_article_numbers(self):
        parent = {"clause": 11, "supplement": True}
        initial = {"body": [("CA01", "第十一条中「旧」を「新」に改める。"),
                            ("CA02", "附則第十二条中「旧」を「新」に改める。")]}
        mechanism = "disjoint-supplementary-articles"
        self.assertEqual(indirect_scope(initial, "parent", parent, mechanism, 2)["candidate_articles"], [12])
        changed = deepcopy(initial)
        changed["body"][1] = ("CA02", "附則第十一条中「旧」を「新」に改める。")
        with self.assertRaisesRegex(ValueError, "may reach Article 11"):
            indirect_scope(changed, "parent", parent, mechanism, 2)

    def test_certificate_replay_rejects_a_citation_date_before_replacement(self):
        source, bindings = generate(load(REPORT))
        self.assertEqual(source, CERTIFICATES.read_bytes())
        valid, log = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        mutations = [("20141201", "20070501"), ('("明治42年法律第29号", .before 19110401), ', ""),
                     (".before 19110401", ".before 20070930")]
        for old, new in mutations:
            altered = source.decode().replace(old, new)
            self.assertNotEqual(altered.encode(), source)
            with self.subTest(old=old), TemporaryDirectory() as tmp:
                changed = Path(tmp) / "SecuredBondsMutated.lean"
                changed.write_text(altered, encoding="utf-8")
                okay, log = check(changed, bindings, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(okay, log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialArticleReplacementTests(unittest.TestCase):
    def test_replays_new_chapter_with_both_commencement_witnesses(self):
        report = audit(Path("data"), load(NDL), load(REVIEW), offline=True, legacy_report=LEGACY.read_bytes(),
                       predecessor_review=load(PREDECESSORS))
        self.assertEqual(json_bytes(report), json_bytes({k: v for k, v in load(REPORT).items() if k != "inputs"}))
        self.assertEqual([report["commencement"][k]["date"] for k in ("earlier", "replacement")],
                         ["2006-05-01", "2007-09-30"])
        self.assertEqual(len(report["comparison"]), 3)
        self.assertEqual(len(report["followups"]), 7)
        self.assertEqual(Counter(r["state"] for r in report["predecessors"]),
                         {"effective-before-replacement": 7, "explicit-article-disjoint": 28,
                          "disjoint-parent-amendment": 1})
        self.assertEqual(report["status"], "article-reconstructed-under-reviewed-inventory")
        self.assertIn("施行日前に旧担保付社債信託法第二条第一項", report["transition"]["units"][1]["text"])
        self.assertEqual(report["legal_applicability"], "unverified")

    def test_recovery_degrades_to_comparison_when_one_gazette_witness_is_missing(self):
        early = load(PREDECESSORS)
        early["reviews"].pop("0000010521")
        report = audit(Path("data"), load(NDL), load(REVIEW), offline=True, legacy_report=LEGACY.read_bytes(),
                       predecessor_review=early)
        self.assertEqual(report["status"], "replacement-compared-pending-predecessor-review")
        self.assertFalse(any(b["kind"] == "recovered-article-from-reconciled-inventory"
                             for b in generate(report)[1].values()))
