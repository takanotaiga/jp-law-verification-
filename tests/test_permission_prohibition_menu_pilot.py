from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from jplaw.permission_prohibition_menu_pilot import grammar, prediction, prior_comparison, prompt, supports


EVIDENCE = Path("evidence")
ARTIFACT = "permission-prohibition-menu-pilot"


class PermissionProhibitionMenuPilotTests(unittest.TestCase):
    def setUp(self):
        self.case = {
            "witnesses": {"permission": {"path": "permit"}, "prohibition": {"path": "ban"}},
            "lines": {"permit": "申請者は閲覧できる。許可条件は別表に定める。", "ban": "営業時間外の閲覧を禁止する。"},
            "pieces": [
                {"id": "P001", "side": "permission", "path": "permit", "span": [0, 12], "quote": "申請者は閲覧できる。許可"},
                {"id": "P002", "side": "permission", "path": "permit", "span": [10, 14], "quote": "許可条件"},
                {"id": "B001", "side": "prohibition", "path": "ban", "span": [0, 6], "quote": "営業時間外の"},
            ],
        }

    def result(self, content, arm="side-bound", truncated=False):
        return prediction(self.case, {"content": content, "truncated": truncated}, arm)

    def test_both_arms_show_the_same_source_and_only_the_grammar_changes(self):
        source = prompt(self.case)
        self.assertIn("許可側\nP001 申請者は閲覧できる。許可\nP002 許可条件", source)
        self.assertIn("禁止側\nB001 営業時間外の", source)
        shared = grammar(self.case, "shared")
        self.assertIn('anyid ::= "P001" | "P002" | "B001"', shared)
        self.assertIn('" " permitid " " banid', grammar(self.case, "side-bound"))
        self.assertIn('banid ::= "B001"', grammar(self.case, "side-bound"))

    def test_exact_but_same_side_and_swapped_source_windows_are_rejected(self):
        valid = self.result("E P002 B001")
        self.assertTrue(valid["addresses_valid"] and valid["sides_valid"])
        self.assertEqual(valid["status"], "accepted")
        for line in ("D P001 P002", "E B001 P002"):
            with self.subTest(line=line):
                shared = self.result(line, "shared")
                self.assertTrue(shared["addresses_valid"])
                self.assertFalse(shared["sides_valid"])
                self.assertEqual(shared["status"], "accepted")
                self.assertEqual(self.result(line)["status"], "wrong-side")

    def test_unknown_or_duplicate_ids_and_incomplete_output_are_rejected(self):
        for line in ("E P001 B999", "E P001 P001"):
            self.assertEqual(self.result(line)["status"], "unknown-or-duplicate-id")
        self.assertEqual(self.result("E P001 B001", truncated=True)["status"], "incomplete")
        self.assertEqual(self.result("D P001 B001\n説明")["status"], "invalid-output")
        self.assertEqual(self.result("U")["status"], "abstained")
        self.assertFalse(self.result("U")["addresses_valid"])

    def test_original_quotation_offsets_path_and_side_are_checked_independently(self):
        original = deepcopy(self.case)
        for field, mutated in (("quote", "假可条件"), ("span", [9, 13]), ("path", "ban"), ("side", "prohibition")):
            with self.subTest(field=field):
                self.case = deepcopy(original)
                self.case["pieces"][1][field] = mutated
                with self.assertRaisesRegex(ValueError, "differs from its original source and side"):
                    self.result("E P002 B001")

    def test_scope_proxy_requires_both_qualifiers_and_at_least_one_relationship(self):
        chosen = self.result("E P002 B001")["evidence"]
        reviewed = {"permission": {"anchors": [{"path": "permit", "span": [4, 10]}, {"path": "permit", "span": [10, 14]}]},
                    "prohibition": {"anchors": [{"path": "ban", "span": [6, 14]}, {"path": "ban", "span": [0, 5]}]},
                    "relationship_anchors": [{"path": "permit", "span": [10, 14]}]}
        self.assertTrue(supports(chosen, reviewed))
        self.assertFalse(supports(self.result("E P001 B001")["evidence"], reviewed))
        reviewed["relationship_anchors"] = [{"path": "context", "span": [0, 10]}]
        self.assertFalse(supports(chosen, reviewed))

    def test_earlier_distinct_proposals_all_fail_the_ordered_side_replay(self):
        sample = json.loads((EVIDENCE / "addressed-opposition-sample.json").read_bytes())
        earlier = json.loads((EVIDENCE / "addressed-opposition-pilot-evaluation.json").read_bytes())
        result = prior_comparison(sample, earlier)
        self.assertEqual(result["earlier_distinct_proposals"], 3)
        self.assertEqual(result["rejected_by_ordered_witness_sides"], 3)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the pinned corpus archive")
    def test_committed_score_replays_and_confirms_attempt_hash(self):
        attempts = (EVIDENCE / f"{ARTIFACT}-attempts.json").read_bytes()
        report = json.loads((EVIDENCE / f"{ARTIFACT}-report.json").read_bytes())
        self.assertEqual(report["attempts_sha256"], sha256(attempts).hexdigest())
        subprocess.run([sys.executable, "-m", "jplaw.permission_prohibition_menu_pilot", "score", "--verify", "--annotations",
                        "research/permission-prohibition-diagnostic-annotations.json"], check=True, capture_output=True)


if __name__ == "__main__":
    unittest.main()
