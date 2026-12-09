import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from jplaw.permission_prohibition_menu_reach import connected_children, enumeration_cue, source_menu


class PermissionProhibitionMenuReachTests(unittest.TestCase):
    def setUp(self):
        self.article = "/Law[1]/LawBody[1]/MainProvision[1]/Article[1]"
        self.parent = self.article + "/Paragraph[1]"
        self.ban = self.parent + "/ParagraphSentence[1]/Sentence[1]"
        self.permit = self.article + "/Paragraph[2]/ParagraphSentence[1]/Sentence[1]"
        self.first = self.parent + "/Item[1]/ItemSentence[1]/Sentence[1]"
        self.second = self.parent + "/Item[2]/ItemSentence[1]/Sentence[1]"
        self.nested = self.parent + "/Item[1]/Subitem1[1]/Subitem1Sentence[1]/Sentence[1]"
        self.sibling = self.article + "/Paragraph[2]/Item[1]/ItemSentence[1]/Sentence[1]"
        text = "次の各号のいずれかに該当する場合には、許可してはならない。"
        self.lines = {self.ban: text, self.first: "書類が不足する場合", self.second: "申請期間を過ぎたとき",
                      self.nested: "別の対象に関する場合", self.permit: "補正を受け付けることができる。",
                      self.sibling: "他の申請に係る場合"}
        self.witness = {"path": self.ban, "marker_span": [text.index("しては"), len(text) - 1]}

    def test_connects_only_direct_condition_items_to_the_exact_parent_witness(self):
        attachment = connected_children(self.witness, self.lines)
        self.assertEqual(attachment["parent"], self.parent)
        self.assertEqual(attachment["witness_path"], self.ban)
        self.assertEqual(attachment["cue"]["quote"], "次の各号のいずれかに該当する場合")
        self.assertEqual([entry["sentences"] for entry in attachment["items"]], [[self.first], [self.second]])

    def test_ambiguous_quoted_or_post_modal_cues_do_not_attach(self):
        cue = "次の各号に掲げる場合"
        for text in ("「" + cue + "」を説明する。", "（" + cue, cue + "及び" + cue):
            with self.subTest(text=text):
                self.assertIsNone(enumeration_cue(text, len(text)))
        text = "禁止する。" + cue
        self.assertIsNone(enumeration_cue(text, len("禁止する")))
        self.assertEqual(enumeration_cue("主体が" + cue + "には", 3 + len(cue)), {"span": [3, 3 + len(cue)], "quote": cue})

    def test_incomplete_or_nonconditional_item_group_fails_closed(self):
        fewer = self.lines.copy()
        del fewer[self.second]
        self.assertIsNone(connected_children(self.witness, fewer))
        unrelated = self.lines | {self.second: "関係書類を保存しなければならない。"}
        self.assertIsNone(connected_children(self.witness, unrelated))

    def test_added_ids_bind_to_exact_addresses_and_inherit_only_the_enumerating_side(self):
        original = [{"id": "B001", "side": "prohibition", "path": self.ban, "span": [0, 3], "quote": "次の各"}]
        case = {"witnesses": {"permission": {"path": self.permit, "marker_span": [0, 1]}, "prohibition": self.witness},
                "lines": self.lines, "pieces": original, "source": None, "article": self.article, "edition": "fixture"}
        result = source_menu(case)
        self.assertEqual(result["original"], original)
        self.assertEqual(result["relationship_ids"], ["B001", "B002", "B003"])
        self.assertEqual(set(result["attachments"]), {"prohibition"})
        for piece, path in zip(result["added"], (self.first, self.second), strict=True):
            self.assertEqual((piece["side"], piece["path"]), ("prohibition", path))
            start, end = piece["span"]
            self.assertEqual(self.lines[path][start:end], piece["quote"])

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the pinned corpus archive")
    def test_retained_source_and_score_replay_without_model(self):
        prefix = "evidence/permission-prohibition-menu-reach-"
        menu = json.loads(Path(prefix + "source.json").read_bytes())
        report = json.loads(Path(prefix + "report.json").read_bytes())
        self.assertEqual(sum(len(case["attachments"]) for case in menu["menus"].values()), 1)
        self.assertEqual(sum(case["connected_items"] for case in report["outcomes"].values()), 2)
        self.assertEqual(report["reachable_cases"], {"original_two_slots": 3, "separate_relation_slot": 5,
                                                    "relation_and_connected_children": 6})
        subprocess.run([sys.executable, "-m", "jplaw.permission_prohibition_menu_reach", "score", "--verify",
                        "--annotations", "research/permission-prohibition-diagnostic-annotations.json"],
                       check=True, capture_output=True)


if __name__ == "__main__":
    unittest.main()
