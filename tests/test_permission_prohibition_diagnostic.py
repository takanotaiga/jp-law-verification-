from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import unittest

from jplaw.permission_prohibition_diagnostic import corroborate, evaluate, family_sample, lexical_occurrences
from jplaw.source import json_bytes


REPORT = Path("evidence/permission-prohibition-diagnostic.json")
SAMPLE = Path("evidence/permission-prohibition-diagnostic-sample.json")
SCREEN = Path("evidence/same-article-opposition.json")
PRIOR = Path("evidence/opposition-probability-review.json")
ADDRESSED = Path("evidence/addressed-opposition-sample.json")


class PermissionProhibitionDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_lexical_modal_phrase_inside_a_condition_is_not_a_permission(self):
        excluded, = [row for row in self.report["cases"] if row["exclusion"]]
        embedded, = [witness for witness in excluded["witnesses"] if witness["mode"] == "permission"]
        direct, = [witness for witness in excluded["witnesses"] if witness["mode"] == "prohibition"]
        self.assertEqual(excluded["exclusion"], "embedded-modal-phrase-without-sentence-final-pair")
        self.assertIn("認可を受けなければならない", embedded["text"])
        self.assertFalse(embedded["sentence_final"])
        self.assertTrue(direct["sentence_final"])
        for witness in (direct, embedded):
            self.assertEqual(lexical_occurrences(witness["text"]).__next__()[1]["marker_span"], witness["marker_span"])

    def test_family_sampling_preserves_the_real_cohort_shortfall(self):
        sample = json.loads(SAMPLE.read_bytes())
        families, members = family_sample(self.report["cases"])
        self.assertEqual(families, self.report["families"])
        self.assertEqual(sorted(len(family["members"]) for family in families), [1, 1, 1, 1, 2, 2])
        self.assertEqual({row["case_id"] for row in sample["cases"]}, members)
        self.assertEqual(sample["shortfall"], 2)
        self.assertEqual(sample["diagnostic_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertTrue(all(not {"printed_topics", "action_fragment", "exclusion", "class"} & row.keys()
                            for row in sample["cases"]))

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the pinned complete official corpus")
    def test_full_corpus_and_sample_replay_original_xml(self):
        inputs = [path.read_bytes() for path in (SCREEN, PRIOR, ADDRESSED)]
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            report, sample = evaluate(Path("data"), db, *inputs)
            self.assertEqual(json_bytes(report), REPORT.read_bytes())
            self.assertEqual(json_bytes(sample), SAMPLE.read_bytes())
            case = report["cases"][0]
            case["witnesses"][0]["marker_span"][0] += 1
            with self.assertRaisesRegex(ValueError, "original XML span"):
                corroborate(Path("data"), db, [case])


if __name__ == "__main__":
    unittest.main()
