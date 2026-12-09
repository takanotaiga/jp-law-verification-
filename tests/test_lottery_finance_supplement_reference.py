import copy
from datetime import date
import json
import os
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

from jplaw.asof_probe import read_asof_body
from jplaw.history_source_absence_audit import projection
from jplaw.lottery_finance_supplement_reference import (
    EVENT, TARGET, check_amendments, numbered_supplement, run,
)
from jplaw.source import json_bytes


REPORT = Path("evidence/lottery-finance-supplement-reference.json")
SCAN = Path("data/history-source-new-revisions-fourth-priority-review/nonpresent.json")
DATA = Path("data")


class LotteryFinanceSupplementReferenceTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_duplicate_current_number_keeps_its_distinct_amending_scope(self):
        history = self.report["asof_pairs"]
        event, = [row for row in history if row["target"]["date"] == EVENT]
        current = history[-1]["numbered_original_supplement"]
        original = event["numbered_original_supplement"]
        alternative, = current["other_number_matches"]
        self.assertEqual(original["other_number_matches"], [])
        self.assertEqual(current["path"], original["path"])
        self.assertNotEqual(current["path"], alternative["path"])
        self.assertIn("法律第六六号", alternative["amending_instrument"])

    def test_source_transition_rejects_claim_that_2017_has_the_2020_wording(self):
        first, *_, changed, _ = self.report["asof_pairs"]
        prior, later = (item["source_article_12"]["text"] for item in (first, changed))
        sources = self.report["publications"]
        check_amendments(sources, prior, later)
        with self.assertRaisesRegex(ValueError, "must be visible"):
            check_amendments(sources, prior, prior)
        amended = copy.deepcopy(sources)
        text = amended["2017-finance-amendment"]["passages"]
        text["CA00049"] = text["CA00049"].replace("第三十三条の五の二", "第三十二条")
        with self.assertRaisesRegex(ValueError, "surrounding amendments differ"):
            check_amendments(amended, prior, later)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the retained e-Gov XML")
    def test_original_supplement_deletion_hidden_scope_and_mislabel_are_rejected(self):
        raw, revision, _ = read_asof_body(DATA, TARGET, date.fromisoformat("2026-12-08"), offline=True)
        for variant in ("deleted", "hidden", "amendment", "absent"):
            root = ET.fromstring(raw)
            original = root.find("law_full_text/Law/LawBody/SupplProvision")
            article, = [a for a in original.findall("Article") if a.get("Num") == "32"]
            if variant == "absent":
                original.remove(article)
            elif variant == "amendment":
                original.set("AmendLawNum", "令和八年六月三日法律第二七号")
            else:
                article.set("Hide" if variant == "hidden" else "Delete", "true")
            changed = ET.tostring(root, encoding="utf-8")
            _, nodes, texts = projection(changed, revision)
            with self.assertRaises(ValueError):
                numbered_supplement(changed, (nodes, texts))

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires date-selected XML and original publications")
    def test_offline_originals_recreate_report(self):
        self.assertEqual(REPORT.read_bytes(), json_bytes(run(DATA, SCAN.read_bytes(), offline=True)))
