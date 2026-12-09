import json
from pathlib import Path
import unittest

from jplaw.history_expanded_nonpresent_review import citation_location, evaluate


class ExpandedReviewTests(unittest.TestCase):
    def test_reconstructed_span_requires_a_unique_quotation(self):
        cite = {"source": {"revision": "rev"}, "path": "/Sentence[1]",
                "source_text": "地方財政法第三十二条。", "quote": "第三十二条"}
        self.assertEqual(citation_location(cite), ("rev", "/Sentence[1]", (5, 10)))
        with self.assertRaisesRegex(ValueError, "unique location"):
            citation_location({**cite, "source_text": "第三十二条、第三十二条。"})

    def test_exact_review_binding_rejects_a_changed_target_digest(self):
        scan = Path("data/history-source-new-revisions-fourth-priority-review/scan.json")
        if not scan.is_file():
            self.skipTest("Requires the expanded historical scan")
        original = json.loads(scan.read_bytes())
        self.assertEqual(evaluate(original, Path("evidence"))["reviewed_pairs"], 87)
        target = next(target for ref in original["references"] for target in ref["targets"]
                      if target["status"] == "address-absent")
        target["source_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "exact citation and candidate observation"):
            evaluate(original, Path("evidence"))


if __name__ == "__main__":
    unittest.main()
