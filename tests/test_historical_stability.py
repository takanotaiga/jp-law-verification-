from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.historical_stability import NAMESPACE, audit, generate, scoped
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/historical-company-act-replay.json")
NDL = Path("evidence/historical-ndl-index-gaps.json")
REVIEW = Path("research/company-act-stability.json")
CERTIFICATES = Path("evidence/cases/CompanyActHistoricalCertificates.lean")


def load(path):
    return json.loads(path.read_bytes())


class HistoricalStabilityTests(unittest.TestCase):
    def test_local_changes_are_scoped_by_the_entire_hierarchy(self):
        watched = [[0, 2], [1, 1], [2, 2]]
        with self.assertRaisesRegex(ValueError, "Division amendment may reach"):
            scoped([("CA1", "第二編第一章第二節の節名を次のように改める。")], [30], [watched])
        scope = scoped([("CA1", "第二編第一章第八節の節名を次のように改める。")], [30], [watched])
        self.assertEqual(scope["group_operations"][0]["path"], [[0, 2], [1, 1], [2, 8]])
        with self.assertRaisesRegex(ValueError, "Unclassified division amendment"):
            scoped([("CA1", "第二編　全条を削る。")], [30], [watched])
        with self.assertRaisesRegex(ValueError, "law-wide amendment"):
            scoped([("CA1", "本則（附則を除く。）中「旧」を「新」に改める。")], [30], [watched])

    def test_replay_rejects_missing_source_projection_and_overlapping_path(self):
        report = load(REPORT)
        source, bindings = generate(report)
        self.assertEqual(source, CERTIFICATES.read_bytes())
        valid, log = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        missing = deepcopy(report)
        missing["scoped_reviews"].pop()
        short, shortened_bindings = generate(missing)
        overlapping = source.decode().replace("[(0, 2), (1, 1), (2, 8)]", "[(0, 2), (1, 1), (2, 2)]")
        self.assertNotEqual(overlapping.encode(), source)
        for altered, expected in [(short, shortened_bindings), (overlapping.encode(), bindings)]:
            with TemporaryDirectory() as tmp:
                changed = Path(tmp) / "MutatedScope.lean"
                changed.write_bytes(altered)
                okay, log = check(changed, expected, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(okay, log)
                self.assertIn("type mismatch", log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialHistoricalStabilityTests(unittest.TestCase):
    def test_replay_requires_both_inventories_and_underlying_official_text(self):
        ndl, review = load(NDL), load(REVIEW)
        report = audit(Path("data"), ndl, review, offline=True)
        self.assertEqual(json_bytes(report), json_bytes({k: v for k, v in load(REPORT).items() if k != "inputs"}))
        self.assertEqual(len(report["results"]), 4)
        self.assertEqual(sum(len(a["original"]) for a in report["articles"].values()), 14)
        self.assertEqual(report["inventory"]["counts"], {"both": 18})
        self.assertEqual(sum(row["parent"] is not None for row in report["scoped_reviews"]), 2)
        self.assertEqual(sum(len(row["scope"]["group_operations"]) for row in report["scoped_reviews"]), 12)
        self.assertEqual(report["legal_applicability"], "unverified")
        review["amendments"].pop()
        with self.assertRaisesRegex(ValueError, "do not cover"):
            audit(Path("data"), ndl, review, offline=True)
