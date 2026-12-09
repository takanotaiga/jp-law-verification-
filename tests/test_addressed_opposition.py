from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import unittest

from jplaw.addressed_opposition import anchored, choose, input_identity, prompt_grammar, score, snippets, source_inputs, source_prompt
from jplaw.addressed_opposition_sample import article_key, select
from jplaw.source import json_bytes


SAMPLE = Path("evidence/addressed-opposition-sample.json")
SCREEN = Path("evidence/same-article-opposition.json")
PRIOR = Path("evidence/opposition-probability-review.json")
PROTOCOL = Path("evidence/addressed-opposition-pilot-protocol.json")
ATTEMPTS = Path("evidence/addressed-opposition-pilot-attempts.json")
LABELS = Path("research/opposition-address-heldout-annotations.json")
EVALUATION = Path("evidence/addressed-opposition-pilot-evaluation.json")


def case():
    lines = {"/one": "申込みがあったときは登録をしなければならない。",
             "/two": "前項の場合以外には登録をしてはならない。"}
    return {"revision": "version", "article": "/article", "source_sha256": "source",
            "lines": lines, "rule_cue": "hidden-rule-cue",
            "observations": [{"mode": "obligation", "path": "/one", "text": lines["/one"]},
                             {"mode": "prohibition", "path": "/two", "text": lines["/two"]}],
            "pieces": [{"id": "001", "path": "/one", "span": [0, 5], "quote": "申込みがあ"},
                       {"id": "002", "path": "/two", "span": [0, 8], "quote": "前項の場合以外に"}]}


class AddressedOppositionTests(unittest.TestCase):
    def test_sample_is_reproducible_and_disjoint_by_printed_article(self):
        screen, prior = SCREEN.read_bytes(), PRIOR.read_bytes()
        result = select(screen, prior)
        self.assertEqual(result, json.loads(SAMPLE.read_bytes()))
        old = {article_key(row) for row in [*json.loads(prior)["review"], *json.loads(screen)["reviewed_cases"]]}
        self.assertFalse(old & {article_key(row) for row in result["cases"]})
        self.assertEqual(result["eligible_candidates"], 32)
        self.assertTrue(all(not {"class", "cue", "references", "decision"} & row.keys() for row in result["cases"]))
        self.assertEqual(json.loads(PROTOCOL.read_bytes())["sample_sha256"], sha256(SAMPLE.read_bytes()).hexdigest())

    def test_evidence_ids_reject_other_case_ids_duplicate_ids_and_forged_text(self):
        specimen = case()
        def predict(text):
            return choose(specimen, {"content": text, "truncated": False})
        self.assertEqual(predict("U")["status"], "abstained")
        self.assertEqual(predict("E 002")["evidence"][0]["quote"], "前項の場合以外に")
        self.assertEqual(predict("D 001 001")["status"], "rejected-evidence-id")
        self.assertEqual(predict("E 003")["status"], "rejected-evidence-id")
        self.assertEqual(predict("E 前項の場合")["status"], "rejected-format")
        specimen["pieces"][1]["quote"] = "存在しない語句"
        with self.assertRaisesRegex(ValueError, "independently parsed input slice"):
            predict("E 002")

    def test_model_prompt_contains_source_only_and_grammar_uses_the_case_menu(self):
        specimen = case()
        specimen["reference_class"] = "secret-label"
        body = source_prompt(specimen)
        self.assertNotIn("secret-label", body)
        self.assertNotIn("hidden-rule-cue", body)
        self.assertNotIn("/two", body)
        self.assertIn("002 prohibition 前項の場合以外に", body)
        self.assertTrue(prompt_grammar(specimen).endswith('id ::= "001" | "002"\n'))
        original = "前項（条件、ただし引用）。" + "あ" * 52
        spans = list(snippets(original))
        self.assertEqual(original[slice(*spans[0])], "前項（条件、ただし引用）。")
        self.assertTrue(all(0 <= start < end <= len(original) for start, end in spans))

    def test_scoring_requires_distinct_reviewed_anchors_and_bound_prompts(self):
        specimen = case()
        anchors = [{key: piece[key] for key in ("path", "span", "quote")} for piece in specimen["pieces"]]
        self.assertFalse(anchored([specimen["pieces"][0], specimen["pieces"][0]], anchors, "distinct"))
        self.assertTrue(anchored(specimen["pieces"], anchors, "distinct"))
        labels = {"id": {"class": "distinct-objects", "anchors": anchors}}
        response = {"id": {**input_identity(specimen), "content": "D 001 002", "truncated": False}}
        evaluation = score({"id": specimen}, labels, response)
        self.assertEqual(evaluation["metrics"]["model"]["grounded_positives"], 1)
        self.assertTrue(evaluation["joint_comparison_gate"])
        response["id"]["grammar_sha256"] = "different-menu"
        with self.assertRaisesRegex(ValueError, "different evidence menu"):
            score({"id": specimen}, labels, response)

    def test_a_valid_source_id_can_still_be_a_misleading_classification(self):
        specimen = case()
        labels = {"id": {"class": "implicit-precedence-unresolved", "anchors": []}}
        response = {"id": {**input_identity(specimen), "content": "E 002", "truncated": False}}
        evaluation = score({"id": specimen}, labels, response)
        self.assertEqual(evaluation["model_status"], {"grounded-hypothesis": 1})
        self.assertEqual(evaluation["metrics"]["model"]["misleading_positives"], 1)
        self.assertFalse(evaluation["joint_comparison_gate"])

    def test_sealed_score_records_misleading_proposals_and_the_imbalanced_reference(self):
        report = json.loads(EVALUATION.read_bytes())
        attempts, labels, protocol = (item.read_bytes() for item in (ATTEMPTS, LABELS, PROTOCOL))
        self.assertEqual(report["attempts_sha256"], sha256(attempts).hexdigest())
        self.assertEqual(report["labels_sha256"], sha256(labels).hexdigest())
        self.assertEqual(report["protocol_sha256"], sha256(protocol).hexdigest())
        self.assertEqual(report["model_status"], {"abstained": 9, "grounded-hypothesis": 3})
        self.assertEqual(report["matrices"]["model"], {"express": {"unresolved": 1},
                                                       "unresolved": {"distinct": 3, "unresolved": 8}})
        self.assertEqual(report["metrics"]["model"]["misleading_positives"], 3)
        self.assertFalse(report["joint_comparison_gate"])

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the pinned official corpus")
    def test_source_only_menu_and_grammar_replay_the_sealed_score(self):
        sample, screen = json.loads(SAMPLE.read_bytes()), json.loads(SCREEN.read_bytes())
        protocol = json.loads(PROTOCOL.read_bytes())
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            cases = source_inputs(Path("data"), db, sample, screen)
        self.assertEqual(sha256(json_bytes(cases)).hexdigest(), protocol["source_inputs_sha256"])
        self.assertEqual({key: input_identity(case) for key, case in cases.items()}, protocol["input_ids"])
        attempts, labels = json.loads(ATTEMPTS.read_bytes()), json.loads(LABELS.read_bytes())
        reported = json.loads(EVALUATION.read_bytes())
        result = score(cases, labels["reviews"], attempts["responses"])
        self.assertEqual(result, {key: reported[key] for key in result})


if __name__ == "__main__":
    unittest.main()
