from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import unittest

from jplaw.opposition_sample import anchor, draw, evaluate, exact_interval
from jplaw.source import json_bytes


SCREEN = Path("evidence/same-article-opposition.json")
LABELS = Path("research/opposition-probability-annotations.json")
REVIEW = Path("evidence/opposition-probability-review.json")


class OppositionSampleTests(unittest.TestCase):
    def test_fixed_sample_does_not_depend_on_candidate_order_or_automated_cues(self):
        source = json.loads(SCREEN.read_bytes())
        labels = json.loads(LABELS.read_bytes())
        selected = [rank for rank, _ in draw(source, labels["seed"], labels["size"])]
        self.assertEqual(set(selected), labels["reviews"].keys())
        source["candidates"].reverse()
        for candidate in source["candidates"]:
            candidate.pop("cue", None)
            candidate.pop("disposition", None)
        self.assertEqual(selected, [rank for rank, _ in draw(source, labels["seed"], labels["size"])])
        source["candidates"][-1] = source["candidates"][0]
        with self.assertRaisesRegex(ValueError, "complete and unique"):
            draw(source, labels["seed"], labels["size"])

    def test_equal_tail_interval_collapses_for_a_complete_census(self):
        self.assertEqual(exact_interval(46, 46, 7), [7, 7])
        self.assertEqual(exact_interval(46, 12, 7), [15, 37])
        self.assertEqual(exact_interval(46, 12, 0), [0, 10])

    def test_exact_quotes_are_grounded_in_operative_source(self):
        reviewed = json.loads(REVIEW.read_bytes())["review"][0]["anchors"][0]
        path, text, quote = (reviewed[key] for key in ("path", "text", "quote"))
        nodes = {path: ("Sentence", "", 0, 0, 0)}
        self.assertEqual(anchor(nodes, {path: text}, path, quote), reviewed)
        with self.assertRaisesRegex(ValueError, "Missing or ambiguous"):
            anchor(nodes, {path: text + text}, path, quote)
        with self.assertRaisesRegex(ValueError, "differs from the independent XML text"):
            anchor(nodes, {path: text}, path, quote, [0, 1])
        with self.assertRaisesRegex(ValueError, "not operative"):
            anchor({path: ("Sentence", "", 0, 0, 1)}, {path: text}, path, quote)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the pinned e-Gov XML bundle")
    def test_generated_sample_replays_every_original_span(self):
        screen, labels = SCREEN.read_bytes(), LABELS.read_bytes()
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            report = evaluate(Path("data"), db, json.loads(screen), json.loads(labels))
        report["screen_sha256"] = sha256(screen).hexdigest()
        report["annotations_sha256"] = sha256(labels).hexdigest()
        self.assertEqual(json_bytes(report), REVIEW.read_bytes())


if __name__ == "__main__":
    unittest.main()
