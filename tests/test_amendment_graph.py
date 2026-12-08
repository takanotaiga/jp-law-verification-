from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.amendment_graph import numbered_footprint
from jplaw.dated_enactment import NAMESPACE, audit, generate
from jplaw.prove import check


REPORT = Path("evidence/historical-real-property-replay.json")
REVIEW = Path("research/real-property-enactment-replay.json")
CERTIFICATES = Path("evidence/cases/RealPropertyAmendmentCertificates.lean")


def load(path):
    return json.loads(Path(path).read_bytes())


class AmendmentGraphTests(unittest.TestCase):
    def test_numbers_inside_ranges_are_checked_even_without_an_explicit_mention(self):
        source = [("CA001", "第五十八条から第六十条までを一条ずつ繰り下げる。")]
        footprint = numbered_footprint(source, [])
        self.assertEqual(footprint.articles, (58, 60))
        self.assertEqual(footprint.ranges, ((58, 60),))
        self.assertTrue(footprint.reaches(59))
        self.assertFalse(footprint.reaches(83))

    def test_only_the_exact_reviewed_quotation_occurrence_is_excluded(self):
        source = [("CA001", "第五十九条中「、第五十九条、」を削る。")]
        reviewed = [("CA001", 59, "、第五十九条、", "quotation")]
        self.assertTrue(numbered_footprint(source, reviewed).reaches(59))
        source = [("CA001", "第五十八条中「、第五十九条、」を削る。")]
        self.assertFalse(numbered_footprint(source, reviewed).reaches(59))
        with self.assertRaisesRegex(ValueError, "cannot be excluded"):
            numbered_footprint([("CA001", "第五十九条を削る。")],
                               [("CA001", 59, "第五十九条", "quotation")])

    def test_lean_rejects_a_range_extended_over_a_protected_article(self):
        source, bindings = generate(load(REPORT))
        self.assertEqual(source, CERTIFICATES.read_bytes())
        ok, log = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(ok, log)
        altered = source.decode().replace("[(126, 129)]", "[(58, 129)]", 1)
        self.assertNotEqual(altered.encode(), source)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "OverlappingRange.lean"
            path.write_text(altered, encoding="utf-8")
            ok, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(ok, log)
            self.assertIn("type mismatch", log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialAmendmentGraphTests(unittest.TestCase):
    def test_reviewed_chain_and_official_comparison(self):
        ndl = load("evidence/historical-ndl-index-gaps.json")
        review = load(REVIEW)
        result = audit(Path("data"), review, ndl, offline=True)
        published = load(REPORT)
        self.assertEqual(json.loads(json.dumps(result)), {k: v for k, v in published.items() if k != "inputs"})
        law, = result["laws"]
        self.assertEqual(law["commencement_witness"]["reported_date"], "2005-03-07")
        self.assertEqual(law["commenced_by"], "2005-06-18")
        self.assertEqual(len(law["results"]), 2)
        self.assertEqual(len(law["catalog_amendments"]), 15)
        self.assertEqual(Counter(row["target_ndl_id"] for row in law["catalog_amendments"]),
                         {"0000098412": 10, "0000110602": 4, "0000109677": 1})
        self.assertEqual(sum(len(row["comparison"]) for row in law["articles"]), 16)

        truncated = deepcopy(review)
        truncated["laws"][0]["events"][0]["stop"] = "DA03105"
        with self.assertRaisesRegex(ValueError, "ends inside an instruction"):
            audit(Path("data"), truncated, ndl, offline=True)
        wrong_target = deepcopy(review)
        event = next(row for row in wrong_target["laws"][0]["events"] if row["ndl_id"] == "0000126256")
        event["target_ndl_id"] = "0000109677"
        with self.assertRaisesRegex(ValueError, "Amendment target or scope differs"):
            audit(Path("data"), wrong_target, ndl, offline=True)
