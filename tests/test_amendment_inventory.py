from copy import deepcopy
import json
import os
from pathlib import Path
import unittest

from jplaw.amendment_inventory import audit, general_date, reconcile
from jplaw.source import json_bytes


DATA = Path("data")
EVIDENCE = Path("evidence/historical-secured-bonds-inventory.json")
REVIEW = Path("research/secured-bonds-replacement.json")
NDL = Path("evidence/historical-ndl-index-gaps.json")


class AmendmentInventoryTests(unittest.TestCase):
    def test_relative_window_uses_calendar_months_and_preserves_scope_status(self):
        rule = "この法律は、公布の日から起算して一年六月を超えない範囲内において政令で定める日から施行する。"
        expected = {"kind": "statutory-deadline", "earliest": "2005-08-31", "latest": "2007-02-28"}
        self.assertEqual(general_date(rule, "2005-08-31"), expected)
        self.assertEqual(general_date(rule + "ただし、第二条は別に定める。", "2005-08-31"), expected)
        self.assertIsNone(general_date("本法施行ノ期日ハ勅令ヲ以テ之ヲ定ム", "1909-04-13"))
        with self.assertRaisesRegex(ValueError, "commencement ordering"):
            general_date("この法律は、平成二十年四月一日から施行する。", "2008-04-02")

    def test_join_retains_xml_only_ndl_only_and_disputed_date(self):
        row = {"promulgated": "1909-04-13", "announcement": "明治42年4月13日法律第29号"}
        only = {"promulgated": "1912-04-08", "announcement": "明治45年4月8日法律第14号"}
        clauses = {"opening_sentences": [{"text": "本法ハ公布ノ日ヨリ之ヲ施行ス"}]}
        supplements = {
            "明治42年法律第29号": {**clauses, "dated_label": "1909-04-12"},
            "平成9年法律第121号": {**clauses, "dated_label": "1997-12-12"},
        }
        records, undated = reconcile({"events": [row, only]}, supplements, "2006-12-15")
        self.assertEqual([r["inventory_status"] for r in records], ["both", "ndl-only", "egov-only"])
        self.assertTrue(records[0]["labels_disagree"])
        self.assertIsNone(records[0]["general_rule"])
        self.assertEqual(undated, [])
        with self.assertRaisesRegex(ValueError, "Duplicate normalized"):
            reconcile({"events": [row, deepcopy(row)]}, supplements, "2006-12-15")

    def test_prepublication_statement_is_an_observation_without_established_effect(self):
        event = {"promulgated": "2008-04-30", "announcement": "平成20年4月30日法律第22号"}
        clause = {"path": "/Law[1]/LawBody[1]/SupplProvision[349]/Article[1]/Paragraph[1]/ParagraphSentence[1]/Sentence[1]",
                  "text": "この法律は、平成二十年四月一日から施行する。"}
        supplements = {"平成20年法律第22号": {"dated_label": "2008-04-30", "opening_sentences": [clause]}}
        records, _ = reconcile({"events": [event]}, supplements, "2017-04-01")
        record, = records
        expected = {"kind": "stated-commencement-precedes-promulgation", "stated_date": "2008-04-01",
                    "promulgated": "2008-04-30", "clause": clause, "legal_effect": "unverified"}
        self.assertEqual(record["commencement_observation"], expected)
        self.assertIsNone(record["general_rule"])


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialAmendmentInventoryTests(unittest.TestCase):
    def test_replays_union_of_both_authoritative_sources(self):
        result = audit(DATA, json.loads(NDL.read_bytes()), json.loads(REVIEW.read_bytes()), offline=True)
        recorded = json.loads(EVIDENCE.read_bytes())
        self.assertEqual(json_bytes(result), json_bytes({k: v for k, v in recorded.items() if k != "inputs"}))
        self.assertEqual(result["counts"], {"both": 38, "ndl-only": 3, "egov-only": 1})
        self.assertEqual([record["law_number"] for record in result["records"] if record["labels_disagree"]],
                         ["明治42年法律第29号"])
        self.assertEqual(result["clause_applicability"], "unverified")
