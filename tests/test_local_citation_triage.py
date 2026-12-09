import json
from collections import Counter
from pathlib import Path
import unittest

from jplaw.local_citation_triage import choose_rows, observations, score


SAMPLE = Path("evidence/citation-probability-sample.json")
GOLD = Path("evidence/citation-probability-annotations.json")
BASELINE = Path("evidence/citation-probability-evaluation.json")


def reply(quotes, finish="stop"):
    return {"content": json.dumps({"quotes": quotes}, ensure_ascii=False), "finish_reason": finish}


class LocalCitationTriageTests(unittest.TestCase):
    def test_model_guesses_and_ambiguous_occurrences_are_not_grounded(self):
        sample = json.loads(SAMPLE.read_bytes())
        text = sample["rows"]["absolute:01"]["text"]
        grounded, rejected = observations(text, reply(["第九十七条第一項第一号", "第五号", "第一条", "", 123,
                                                       "第五号"]))
        self.assertEqual([text[start:end] for start, end, _ in grounded], ["第九十七条第一項第一号", "第五号"])
        self.assertEqual([row["reason"] for row in rejected],
                         ["quote-absent", "invalid-quote", "invalid-quote", "duplicate-quote"])
        repeated = "同条の規定により、同条に定める。"
        self.assertEqual(observations(repeated, reply(["同条"])),
                         ([], [{"reason": "ambiguous-quote", "value": "同条"}]))

    def test_retryable_inference_and_incomplete_generation_do_not_create_findings(self):
        self.assertEqual(observations("第三条を適用する。", reply(["第三条"], finish="length")),
                         ([], [{"reason": "incomplete-generation"}]))
        self.assertEqual(observations("第三条を適用する。", {"finish_reason": "stop", "content": "["}),
                         ([], [{"reason": "invalid-json"}]))

    def test_pilot_selection_is_balanced_and_does_not_depend_on_input_order(self):
        sample = json.loads(SAMPLE.read_bytes())
        chosen = choose_rows(sample, 3)
        self.assertEqual(Counter(row["stratum"] for row in chosen.values()),
                         {stratum: 3 for stratum in sample["sample_size"]})
        sample["rows"] = dict(reversed(list(sample["rows"].items())))
        self.assertEqual(choose_rows(sample, 3), chosen)

    def test_prior_gold_and_production_baseline_are_scored_without_editing_either(self):
        identifier = "absolute:01"
        source = json.loads(SAMPLE.read_bytes())["rows"][identifier]
        sample = {"rows": {identifier: source}, "population": {source["stratum"]: 1}}
        labels = json.loads(GOLD.read_bytes())[identifier]
        baseline = json.loads(BASELINE.read_bytes())["rows"][identifier]
        result = score(sample, {identifier: labels}, {identifier: baseline},
                       {identifier: reply(["第九十七条第一項第一号", "法令"])})
        self.assertEqual(result["model_suggestions"],
                         {"matched": 1, "extra": 0, "missing": 1, "missed_by_baseline_found_by_model": 0})
        self.assertEqual(result["status"], "unverified-citation-suggestions")
        with self.assertRaisesRegex(ValueError, "completed model attempt"):
            score(sample, {identifier: labels}, {identifier: baseline}, {})


if __name__ == "__main__":
    unittest.main()
