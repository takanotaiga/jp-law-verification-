from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import unittest

from jplaw.local_opposition_triage import frozen_rules, message, score, source_cases, validate_prediction
from jplaw.opposition_sample import candidate_key
from jplaw.source import digest, json_bytes


SAMPLE = Path("evidence/opposition-probability-review.json")
SCREEN = Path("evidence/same-article-opposition.json")
CACHE = Path("evidence/local-opposition-pilot-attempts.json")
RESULT = Path("evidence/local-opposition-pilot-evaluation.json")


class LocalOppositionTriageTests(unittest.TestCase):
    def test_exact_source_line_is_required(self):
        case = {"lines": [{"path": "/first", "text": "ただし第一項の場合には、この限りでない。"},
                          {"path": "/second", "text": "禁止されない。禁止されない。"}]}
        def candidate(value):
            return validate_prediction(case, {"finish_reason": "stop", "content": json.dumps(value, ensure_ascii=False)})
        exact = candidate({"decision": "express", "line": 1, "quote": "第一項の場合には"})
        self.assertEqual(exact["evidence"], {"line": 1, "path": "/first", "span": [3, 11], "quote": "第一項の場合には"})
        self.assertEqual(candidate({"decision": "distinct", "line": 2, "quote": "第一項の場合には"})["status"],
                         "quote-absent-from-cited-line")
        self.assertEqual(candidate({"decision": "express", "line": 2, "quote": "禁止されない"})["status"], "ambiguous-quote")
        self.assertEqual(candidate({"decision": "unresolved", "line": 0, "quote": ""})["status"], "abstained")
        duplicate = '{"decision":"unresolved","decision":"express","line":0,"quote":""}'
        self.assertEqual(validate_prediction(case, {"finish_reason": "stop", "content": duplicate})["status"], "invalid-json")

    def test_only_line_text_and_candidate_indexes_reach_the_model(self):
        protected = {"reference_class": "answer", "actor": "answer", "reasoning_ja": "answer", "sha256": "secret"}
        case = {**protected, "focus_lines": [1], "lines": [{"path": "/first", "text": "本文", **protected}]}
        self.assertEqual(json.loads(message(case)), {"候補の行": [1], "原文": [[1, "本文"]]})

    def test_recorded_audit_has_every_frozen_case_and_immutable_inputs(self):
        sample = json.loads(SAMPLE.read_bytes())
        cache = json.loads(CACHE.read_bytes())
        report = json.loads(RESULT.read_bytes())
        self.assertEqual(report["inference_cache_sha256"], digest(CACHE))
        self.assertEqual(report["sample_sha256"], digest(SAMPLE))
        self.assertEqual(report["screen_sha256"], digest(SCREEN))
        self.assertEqual(set(report["outcomes"]), {row["sample_rank"] for row in sample["review"]})
        self.assertEqual(set(cache["responses"]), set(report["outcomes"]))
        self.assertEqual(sum(report["status_counts"].values()), 12)
        self.assertEqual(report["existing_rule_comparison"]["agreement"], {"matched": 8, "total": 12})
        self.assertEqual(report["always_unresolved_agreement"], {"matched": 7, "total": 12})

    def test_frozen_rule_baseline_rejects_changed_screen_and_witness(self):
        sample = json.loads(SAMPLE.read_bytes())
        raw_screen = SCREEN.read_bytes()
        rules = frozen_rules(sample, raw_screen)
        self.assertEqual(sum(rule["decision"] == "express" for rule in rules.values()), 1)
        with self.assertRaisesRegex(ValueError, "original frozen screen"):
            frozen_rules(sample, raw_screen + b"\n")
        screen = json.loads(raw_screen)
        identity = candidate_key(sample["review"][0])
        candidate, = [row for row in screen["candidates"] if candidate_key(row) == identity]
        candidate["witnesses"][0]["span"][0] += 1
        mutated_screen = json_bytes(screen)
        sample["screen_sha256"] = sha256(mutated_screen).hexdigest()
        with self.assertRaisesRegex(ValueError, "reviewed source spans differ"):
            frozen_rules(sample, mutated_screen)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires complete official corpus")
    def test_rescore_from_original_xml_without_rerunning_the_model(self):
        sample = json.loads(SAMPLE.read_bytes())
        cached = json.loads(CACHE.read_bytes())
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            cases = source_cases(Path("data"), db, sample)
        self.assertEqual(sha256(json_bytes(cases)).hexdigest(), cached["configuration"]["source_inputs_sha256"])
        rules = frozen_rules(sample, SCREEN.read_bytes())
        observed = score(cases, {row["sample_rank"]: row for row in sample["review"]}, cached["responses"], rules)
        self.assertEqual(RESULT.read_bytes(), json_bytes({**observed, "inference_cache_sha256": digest(CACHE),
                                                        "sample_sha256": digest(SAMPLE), "screen_sha256": digest(SCREEN)}))
