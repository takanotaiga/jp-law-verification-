import unittest

from jplaw.audit import independent
from jplaw.crossref_asof_audit import main_unit_paths
from jplaw.history_scan_proof import independent_address


class HistoricalScanProofTests(unittest.TestCase):
    def test_active_main_number_is_distinguished_from_quoted_and_supplementary_numbers(self):
        xml = b"""<Law><LawBody><MainProvision><Chapter>
        <Article Num="7"><Paragraph Num="1"><Item Num="2"/></Paragraph></Article>
        <Article Num="8"><Paragraph Num="1"><AmendProvision><NewProvision>
          <Article Num="7"><Paragraph Num="1"><Item Num="2"/></Paragraph></Article>
        </NewProvision></AmendProvision></Paragraph></Article>
        </Chapter></MainProvision><SupplProvision>
          <Article Num="7"><Paragraph Num="1"><Item Num="2"/></Paragraph></Article>
        </SupplProvision></LawBody></Law>"""
        nodes = independent(xml)[1]
        path = "/Law[1]/LawBody[1]/MainProvision[1]/Chapter[1]/Article[1]/Paragraph[1]/Item[1]"
        address = ("7", "1", "2")
        self.assertEqual(independent_address(nodes, bool(main_unit_paths(nodes)), address), ("address-present", [path]))
        hidden = independent(xml.replace(b'<Article Num="7">', b'<Article Num="7" Hide="true">', 1))[1]
        self.assertEqual(independent_address(hidden, bool(main_unit_paths(hidden)), address), ("address-deleted-or-hidden", []))
        removed = independent(xml.replace(b'<Article Num="7">', b'<Article Num="6">', 1))[1]
        self.assertEqual(independent_address(removed, bool(main_unit_paths(removed)), address), ("address-absent", []))

    def test_empty_main_is_distinct_from_missing_or_ambiguous_address(self):
        empty = independent(b'<Law><LawBody><MainProvision/></LawBody></Law>')[1]
        repeated = independent(b'''<Law><LawBody><MainProvision>
          <Article Num="1"/><Article Num="1"/>
        </MainProvision></LawBody></Law>''')[1]
        address = ("1", "", "")
        self.assertEqual(independent_address(empty, bool(main_unit_paths(empty)), address), ("main-provision-unavailable", []))
        self.assertEqual(independent_address(repeated, bool(main_unit_paths(repeated)), address),
                         ("address-ambiguous", sorted(main_unit_paths(repeated))))

    def test_target_only_projection_retains_the_same_nodes_and_tags(self):
        xml = """<Law><LawBody><MainProvision><Article Num="2"><Paragraph Num="1">
        <ParagraphSentence><Sentence>漢<Ruby>字<Rt>じ</Rt></Ruby>。</Sentence></ParagraphSentence>
        </Paragraph></Article></MainProvision></LawBody></Law>""".encode()
        tags, nodes, sentences = independent(xml)
        self.assertEqual(list(sentences.values()), ["漢字。"])
        self.assertEqual(independent(xml, collect_sentences=False), (tags, nodes, {}))
