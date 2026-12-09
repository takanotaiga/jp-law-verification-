import json
import os
from pathlib import Path
import unittest

from jplaw.april_2016_citation_observations import BUDGET_ORDER, SHIP_RULE, SPECS, observations
from jplaw.dated_enactment import xml_record
from jplaw.december_2014_historical_cohort import select_units
from jplaw.legacy_egov import captures
from jplaw.legacy_location import project
from jplaw.may_2015_historical_cohort import compared
from jplaw.numbered_article import archive_article, xml_article
from jplaw.source import json_bytes


AUTHORITY = {"title": "船舶安全法施行規則", "announcement": "昭和38年9月25日運輸省令第41号",
             "promulgated": "1963-09-25"}
ADDRESS = ("2", "2", "")
REPORT = Path("evidence/historical-april-2016-citation-observations.json")


def frame(article, paragraph, item=0):
    marker = "1000000000000000000000000000000000000000000000"
    return f"{marker}{article:04}00000000{paragraph:03}000000{item:03}000000000"


def sample(body):
    markup = f"""<html><body><b>船舶安全法施行規則<br>（昭和三十八年九月二十五日運輸省令第四十一号）</b>
<div>最終改正：平成二七年一二月二二日国土交通省令第八五号</div>
<div class="item"><b>第二条</b><a name="{frame(2, 1)}"></a>第一項本文</div>
<div class="item"><b>２</b><a name="{frame(2, 2)}"></a>第二項本文
<div class="number"><b>一</b><a name="{frame(2, 2, 1)}"></a>{body}</div>
</div></body></html>"""
    return markup.encode("cp932")


class NumberedLegacySubitemsTests(unittest.TestCase):
    def test_visual_ancestors_are_rebuilt_from_both_layouts(self):
        lines = "列挙本文<br>イ　親<br>（１）　第一枝<br>（２）　第二枝<br>（一）　小枝<br>ロ　第二親"
        divs = ('列挙本文<div class="para1"><b>イ</b>親</div><div class="para2"><b>（１）</b>第一枝</div>'
                '<div class="para2"><b>（２）</b>第二枝</div><div class="para3"><b>（一）</b>小枝</div>'
                '<div class="para1"><b>ロ</b>第二親</div>')
        parsed = [archive_article(project(sample(mode), AUTHORITY, ADDRESS, inline_subitems=True), "2")
                  for mode in (lines, divs)]
        self.assertEqual(compared(*parsed), [])
        self.assertEqual(parsed[0][-2]["address"], ["2", "1", "1", "2", "1"])
        self.assertEqual(parsed[0][-1]["address"], ["2", "1", "2"])
        previous = project(sample(lines), AUTHORITY, ADDRESS)
        self.assertEqual(previous["units"][0]["children"][0]["children"], [])

    def test_line_break_cannot_manufacture_a_parent(self):
        with self.assertRaisesRegex(ValueError, "no preceding parent"):
            archive_article(project(sample("列挙本文<br>イ　親<br>（一）　小枝"), AUTHORITY, ADDRESS,
                                    inline_subitems=True), "2")
        with self.assertRaisesRegex(ValueError, "unsupported enumerator"):
            project(sample("列挙本文<br>イ　親<br>字下げだけの行"), AUTHORITY, ADDRESS, inline_subitems=True)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned legislative source files")
    def test_2016_ship_rule_matches_later_xml_except_one_new_item(self):
        root = Path("data")
        spec = SPECS[SHIP_RULE]
        window = {"from": "20160301", "through": "20160426", "captures": spec["captures"]}
        views = [archive_article(project(raw, AUTHORITY, ADDRESS, inline_subitems=True), "2")
                 for raw, _ in captures(root, spec["path"], window, offline=False)]
        self.assertEqual([len(view) for view in views], [27, 27])
        self.assertEqual(compared(*views), [])
        raw, _ = xml_record(root, spec["comparison"], offline=False)
        later = select_units(xml_article(raw, "2"), {"address": ADDRESS})
        diffs = compared(views[0], later)
        self.assertEqual([(d["address"], d["left"]) for d in diffs], [(("2", "7"), None)])
        self.assertEqual(len(later), 28)

    def test_dated_observations_keep_amendment_excerpt_and_display_distinct(self):
        report = json.loads(REPORT.read_bytes())
        law, = [row for row in report["laws"] if row["law"] == BUDGET_ORDER]
        self.assertEqual(len(law["citations"]), 2)
        self.assertEqual(law["comparison"]["differences"], [])
        self.assertEqual([len(law[side]["display"]["printed_uncommenced"]) for side in ("before", "after")], [1, 2])
        self.assertFalse(report["budget_amendment_excerpt"]["amending_article_present_in_excerpt"])
        self.assertEqual(report["budget_amendment_excerpt"]["catalogue_amending_article"], "4")
        self.assertEqual(report["citation_date_text"], "unverified")
        self.assertEqual(report["legal_applicability"], "unverified")

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned legislative source files")
    def test_four_april_observations_replay_from_originals(self):
        index = json.loads(Path("evidence/historical-ndl-index-gaps.json").read_bytes())
        checked = observations(Path("data"), index, offline=False)
        original = json.loads(REPORT.read_bytes())
        self.assertEqual(json_bytes(checked), json_bytes({k: v for k, v in original.items() if k != "ndl_report_sha256"}))


if __name__ == "__main__":
    unittest.main()
