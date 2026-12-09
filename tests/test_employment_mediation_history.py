import json
from pathlib import Path
import unittest
from xml.etree import ElementTree

from jplaw.employment_mediation_history import (
    EVIDENCE, SAME_DAY, TARGET, commencement, evaluate, inspect_target, read_http_reply,
)
from jplaw.source import json_bytes


DATA = Path("data")
CACHE = DATA / "api/employment-mediation"


class EmploymentMediationHistoryTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(EVIDENCE.read_bytes())

    def test_checks_all_five_source_revision_references(self):
        rows = self.report["reviewed_references"]
        self.assertEqual(len(rows), 5)
        self.assertEqual(len({row["source"]["revision"] for row in rows}), 5)
        self.assertEqual(len({row["source_text"] for row in rows}), 1)
        for row in rows:
            items = {entry["kind"]: entry["number"] for entry in row["ancestry"]}
            self.assertEqual([items[k] for k in ("Article", "Paragraph", "Item")], ["2", "1", "1_4"])
            start, stop = row["span"]
            self.assertEqual(row["source_text"][start:stop], row["quote"])
        self.assertEqual([row["disposition"] for row in rows],
                         ["date-api-unavailable-candidates-disagree"] * 4 + ["target-present-in-date-selected-body"])
        self.assertEqual(self.report["positive_legal_defects"], 0)

    def test_differential_replies_and_continued_numbered_target(self):
        missing, other, selected = self.report["same_day_bodies"]
        self.assertEqual((missing["paths"], missing["article_occurrences"]), ([], []))
        self.assertNotEqual(other["sha256"], selected["sha256"])
        self.assertEqual(other["target_witness"], selected["target_witness"])
        unavailable, first, dated, next_day, after = self.report["asof_responses"]
        self.assertEqual((unavailable["http_status"], unavailable["code"]), (400, "400044"))
        self.assertEqual((first["sha256"], dated["sha256"]), (selected["sha256"], selected["sha256"]))
        self.assertEqual([r["target_witness"] for r in (first, dated, next_day, after)],
                         [selected["target_witness"]] * 4)
        self.assertEqual(self.report["published_commencement"]["stated_commencement"], "2016-04-01")

    def test_mutated_date_or_unrelated_transitional_article_cannot_replace_commencement(self):
        original = self.report["publications"][0]["paragraphs"]
        for anchor, before, after in (
            ("DA00089", "平成二十八年四月一日", "平成三十年四月一日"),
            ("DA00089", "附則第三条、第六条及び第八条の規定", "附則第三条及び第八条の規定"),
            ("DA00099", "第六条", "第三条"),
            ("CA00056", "次の一章", "次の二章"),
        ):
            with self.subTest(anchor=anchor, before=before):
                mutated = {**original, anchor: original[anchor].replace(before, after)}
                self.assertNotEqual(mutated, original)
                with self.assertRaisesRegex(ValueError, "commencement"):
                    commencement(mutated)

    @unittest.skipUnless(CACHE.exists(), "requires cached official replies")
    def test_offline_replay_and_rejects_hidden_target(self):
        self.assertEqual(json_bytes(evaluate(DATA, offline=True)), EVIDENCE.read_bytes())
        suffix, checksum = SAME_DAY[1]
        revision = f"{TARGET}_{suffix}"
        path = CACHE / f"{revision}.xml"
        raw = read_http_reply(path, "https://example.invalid", checksum, 200, offline=True)
        reply = ElementTree.fromstring(raw)
        article = reply.find(".//MainProvision//Article[@Num='74_7']")
        article.set("Hide", "true")
        with self.assertRaisesRegex(ValueError, "nonoperative"):
            inspect_target(ElementTree.tostring(reply, encoding="utf-8"), revision)
        with self.assertRaisesRegex(ValueError, "response differs"):
            read_http_reply(path, "https://example.invalid", "0" * 64, 200, offline=True)
