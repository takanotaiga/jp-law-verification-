from datetime import date
import json
import os
from pathlib import Path
import sqlite3
import unittest

from jplaw.audit import independent
from jplaw.history_crossrefs import evaluate, explicit_pre_cessation
from jplaw.history_lookup import cessation_at, date_candidates
from jplaw.history_target_refresh import verify_source_spans
from jplaw.history_text import read_history_body
from jplaw.source import digest


class HistoryCessationTests(unittest.TestCase):
    def test_pre_repeal_qualifier_binds_only_the_adjacent_title(self):
        sentence = ("第一条の規定による廃止前の農業機械化促進法（昭和二十八年法律第二百五十二号）"
                    "第十六条第一項及び機構法（平成十一年法律第百九十二号）第十四条")
        start = sentence.index("昭和二十八年")
        qualifier = explicit_pre_cessation(sentence, start)
        self.assertEqual(qualifier["law_title"], "農業機械化促進法")
        lower, upper = qualifier["span"]
        self.assertEqual(sentence[lower:upper], qualifier["quote"])
        self.assertEqual(upper, start)
        self.assertIsNone(explicit_pre_cessation(sentence, sentence.index("平成十一年")))

    def test_archived_ordinary_addresses_persist_in_cessation_xml(self):
        source = Path("evidence/history-cessation-boundaries.json")
        contrasts = json.loads(source.read_bytes())["laws_with_repeal_selection_and_current_enforced_label"]
        self.assertEqual(len(contrasts), 4)
        for law in contrasts:
            before, boundary, snapshot = law["observations"]
            with self.subTest(law=law["law"]):
                self.assertEqual(before["cessation_events"], [])
                self.assertTrue(before["response_is_dated_text_candidate"])
                self.assertEqual(boundary["revision"], law["inventory_repeal_revision"])
                self.assertEqual(boundary["labels"]["current_revision_status"], "Repeal")
                self.assertFalse(boundary["response_is_dated_text_candidate"])
                self.assertTrue(boundary["ordinary_article_paths"])
                self.assertTrue(all(row["catalog_labels_agree"] for row in law["observations"]))
                self.assertEqual(boundary["cessation_events"], snapshot["cessation_events"])

    def test_repeal_boundary_and_missing_date_do_not_decide_saved_application(self):
        before = {"law_revision_id": "old", "current_revision_status": "CurrentEnforced",
                  "amendment_enforcement_date": "2025-01-01"}
        repeal = {"law_revision_id": "end", "current_revision_status": "Repeal",
                  "amendment_enforcement_date": "2026-04-01", "repeal_date": "2026-04-01",
                  "repeal_status": "Expire", "remain_in_force": True}
        day = date(2026, 4, 1)
        recorded = [before, repeal]
        text_candidates = date_candidates(recorded, day)["latest_dated_candidates"]
        self.assertEqual(text_candidates, ["old"])
        self.assertEqual(cessation_at(recorded, date(2026, 3, 31), text_candidates), [])
        self.assertIs(cessation_at(recorded, day, text_candidates)[0]["remain_in_force"], True)
        undated = {**repeal, "repeal_date": None}
        self.assertIsNone(cessation_at([before, undated], day, text_candidates)[0]["repeal_date"])
        newer = {**before, "law_revision_id": "new", "amendment_enforcement_date": "2026-04-02"}
        self.assertEqual(cessation_at([before, repeal, newer], date(2026, 4, 2), ["new"]), [])

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned official corpus")
    def test_audit_rebinds_both_pre_repeal_statements(self):
        root = Path("data")
        manifest = Path("evidence/history-source-context-cohort.json")
        stored = json.loads(Path("evidence/history-source-context-audit.json").read_bytes())
        self.assertEqual(digest(manifest), stored["source_manifest_sha256"])
        with sqlite3.connect((root / "law.db").resolve().as_uri() + "?mode=ro", uri=True) as db:
            replay = evaluate(db, root, [manifest])
        self.assertEqual(len(replay["references"]), stored["source_references"])
        findings = [reference for reference in replay["references"]
                    if reference["status"] == "pre-cessation-context-unresolved"]
        self.assertEqual(findings, [claim["reference"] for claim in stored["changed_references"]])
        self.assertEqual(verify_source_spans(root, findings, explicit_addresses=True), stored["independent_source_span_audit"])
        for reference, claim in zip(findings, stored["changed_references"], strict=True):
            _, raw = read_history_body(root, reference["revision"])
            _, _, sentences = independent(raw)
            text = sentences[reference["path"]]
            self.assertEqual(text, claim["source_sentence"])
            qualifier = reference["temporal_qualifier"]
            start, stop = qualifier["span"]
            self.assertEqual(text[start:stop], qualifier["quote"])
            law, = reference["law_candidates"]
            self.assertEqual(digest(root / "api/history" / f"{law}.json"), claim["target_history_sha256"])
