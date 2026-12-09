import json
import os
from pathlib import Path
from subprocess import run
import sys
import unittest
from xml.etree.ElementTree import fromstring

from jplaw.supplement_window_crosscheck import house_rows, opening, printed_address, resolve_path


REPORT = Path("evidence/supplement-window-crosscheck.json")


class SupplementWindowCrosscheckTests(unittest.TestCase):
    def test_separate_printed_and_visible_addresses_for_three_complete_windows(self):
        report = json.loads(REPORT.read_bytes())
        self.assertEqual(report["counts"], {"short": 7, "same": 2, "shifted": 3})
        shifted = {row["amendment"]: (row["xml_window"], row["publication_window"])
                   for row in report["observations"] if row["comparison"] == "shifted"}
        self.assertEqual(shifted, {
            "令和8年法律第46号": ([1, 2, 4], [2, 3, 4]),
            "平成16年法律第146号": ([1, 2, 3], [2, 3, 4]),
            "昭和51年法律第54号": ([3, 4, 5], [4, 5, 6]),
        })

    def test_printed_source_reader_rejects_inserted_or_repeated_heading(self):
        original = json.loads(REPORT.read_bytes())["publications"]["昭和39年法律第169号"]
        supplemental = original["heading_anchor"]
        openings = original["numbered_openings"]
        spec = {"supplement_anchor": supplemental, "paragraph_anchors": [row["anchor"] for row in openings]}
        heading = f'<a name="{supplemental}"></a><p>　附　則　</p>'
        nodes = [f'<a name="{row["anchor"]}"></a><p>{row["number"]}　{row["body"]}</p>' for row in openings]
        self.assertEqual(house_rows((heading + "".join(nodes)).encode("cp932"), spec, "Paragraph"), openings)
        with self.assertRaisesRegex(ValueError, "unique explicitly anchored"):
            house_rows((heading + "".join(nodes) + nodes[-1]).encode("cp932"), spec, "Paragraph")
        with self.assertRaisesRegex(ValueError, "number sequence differs"):
            house_rows((heading + "".join(nodes).replace("<p>3　", "<p>4　")).encode("cp932"), spec, "Paragraph")

    def test_raw_xml_direct_prose_rejects_hidden_separate_sentences(self):
        path = "/Law[1]/LawBody[1]/SupplProvision[1]/Paragraph[1]"
        xml = '<Law><LawBody><SupplProvision><Paragraph Num="2"><ParagraphNum>２</ParagraphNum>'
        xml += '<ParagraphSentence><Sentence>前<ruby>二<Rt>に</Rt></ruby>項</Sentence></ParagraphSentence>'
        xml += '</Paragraph></SupplProvision></LawBody></Law>'
        root = fromstring(xml)
        self.assertEqual(printed_address(resolve_path(root, path), "Paragraph"), (2, "２"))
        self.assertEqual(opening(root, path, "Paragraph"), "前二項")
        with self.assertRaisesRegex(ValueError, "Non-operative XML path"):
            opening(fromstring(xml.replace("<Sentence>", '<Sentence Hide="true">')), path, "Paragraph")
        with self.assertRaisesRegex(ValueError, "Visible heading differs"):
            incorrect = resolve_path(fromstring(xml.replace('Num="2"', 'Num="1"')), path)
            printed_address(incorrect, "Paragraph")

    @unittest.skipUnless(os.environ.get("JPLAW_CORPUS_INTEGRATION") == "1", "requires the pinned publication receipts")
    def test_source_replay_agrees_with_expanded_production_cohorts(self):
        run([sys.executable, "-m", "jplaw.supplement_window_crosscheck", "--offline", "--verify", "--compare"], check=True)


if __name__ == "__main__":
    unittest.main()
