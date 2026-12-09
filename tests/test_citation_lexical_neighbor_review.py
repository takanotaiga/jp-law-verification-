import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from jplaw.citation_lexical_neighbor_review import bounded_proposal, lexical_reading


class CitationLexicalNeighborTests(unittest.TestCase):
    def setUp(self):
        self.text = "児童扶養手当法第十三条の三の一部支給停止に係る機能を備えること。"
        self.start = len("児童扶養手当法")
        self.numeral_end = self.text.index("部")
        self.options = {"law": "336AC0000000238", "source_scope": "main", "reviewed_paths": ["/target"], "legacy_paths": []}

    def test_only_terminal_lexical_numeral_is_removed_and_genuine_suffix_is_preserved(self):
        review = lexical_reading(self.text, [self.start, self.numeral_end + 1], "部")
        self.assertEqual((review["legacy_article"], review["reviewed_article"]), ("13_3_1", "13_3"))
        self.assertEqual(review["retained_genuine_suffix"], "の三")
        self.assertEqual(self.text[review["remaining_start"]:], "の一部支給停止に係る機能を備えること。")
        self.assertEqual(bounded_proposal(self.text, self.start, self.numeral_end, **self.options),
                         {"address": "13_3", "span": review["reviewed_span"], "quote": "第十三条の三"})

    def test_boundaries_fail_closed_for_quotations_temporal_scope_and_address_ambiguity(self):
        for mutation in ({"law": "322AC0000000067"}, {"source_scope": "supplement"}, {"legacy_paths": ["/also-exists"]},
                         {"reviewed_paths": []}, {"reviewed_paths": ["/ambiguous", "/also-present"]}):
            with self.subTest(mutation=mutation):
                self.assertIsNone(bounded_proposal(self.text, self.start, self.numeral_end, **(self.options | mutation)))
        self.assertIsNone(bounded_proposal("「" + self.text + "」", self.start + 1, self.numeral_end + 1, **self.options))

    def test_a_later_paragraph_or_nonlisted_word_does_not_trigger_a_split(self):
        for fragment in ("第十三条の三第二項", "第十三条の三の一部について", "第十三条の三の一の規定"):
            with self.subTest(fragment=fragment):
                self.assertIsNone(bounded_proposal("児童扶養手当法" + fragment, self.start,
                                                  self.start + len("第十三条の三の一"), **self.options))
        with self.assertRaisesRegex(ValueError, "source neighbor span"):
            lexical_reading(self.text, [self.start, self.numeral_end + 1], "歳")

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned official snapshot and House publication cache")
    def test_all_source_spans_target_contexts_and_boundaries_replay(self):
        evidence = json.loads(Path("evidence/citation-lexical-neighbor-review.json").read_bytes())
        self.assertEqual(evidence["reviewed_occurrences"], 23)
        self.assertEqual(evidence["current_bounded_proposals"], 16)
        self.assertEqual(evidence["genuine_prefix_suffixes_preserved"], 4)
        self.assertEqual(evidence["text_quotations"], 2)
        self.assertEqual(len(evidence["negative_controls"]), 4)
        for row in evidence["cases"]:
            for label in ("legacy", "reviewed", "lexical"):
                lo, hi = row[f"{label}_span"]
                self.assertEqual(row["source_text"][lo:hi], row[f"{label}_quote"])
        subprocess.run([sys.executable, "-m", "jplaw.citation_lexical_neighbor_review", "--verify", "--offline"],
                       check=True, capture_output=True)


if __name__ == "__main__":
    unittest.main()
