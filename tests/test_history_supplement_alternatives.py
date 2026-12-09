import unittest

from jplaw.history_supplement_alternatives import supplementary_paths


REVISION = "323AC0000000109_20170401_429AC0000000003"
ADDRESS = ("32", "1", "")
BODY = """<Law LawType="Act"><LawNum>昭和二十三年法律第百九号</LawNum><LawBody>
<LawTitle>地方財政法</LawTitle><MainProvision><Article Num="1"/></MainProvision>
<SupplProvision><SupplProvisionLabel>附則</SupplProvisionLabel>
<Article Num="32"><Paragraph Num="1"/></Article></SupplProvision>
<SupplProvision AmendLawNum="令和三年法律第六十六号"><SupplProvisionLabel>附則</SupplProvisionLabel>
<Article Num="32"><Paragraph Num="1"/></Article></SupplProvision>
</LawBody></Law>"""


class SupplementAlternativeTests(unittest.TestCase):
    def test_same_number_in_two_supplements_remains_two_candidates(self):
        main, found = supplementary_paths(BODY.encode(), REVISION, "bulk", {ADDRESS})
        self.assertTrue(main)
        paths = found[ADDRESS]
        self.assertEqual(len(paths), 2)
        self.assertEqual([row["amending_law_number"] for row in paths], [None, "令和三年法律第六十六号"])
        self.assertEqual([row["path"].split("/")[-1] for row in paths], ["Paragraph[1]", "Paragraph[1]"])

    def test_hidden_supplement_and_amendment_quotation_do_not_bind(self):
        raw = BODY.replace("<SupplProvision>", '<SupplProvision Hide="true">', 1).replace(
            '<Article Num="32"><Paragraph Num="1"/></Article></SupplProvision>\n</LawBody>',
            '<AmendProvision><NewProvision><Article Num="32"><Paragraph Num="1"/></Article></NewProvision>'
            '</AmendProvision></SupplProvision>\n</LawBody>')
        _, found = supplementary_paths(raw.encode(), REVISION, "bulk", {ADDRESS})
        self.assertEqual(found[ADDRESS], [])

    def test_a_present_main_address_invalidates_the_missing_main_premise(self):
        raw = BODY.replace('<Article Num="1"/>', '<Article Num="32"><Paragraph Num="1"/></Article>')
        with self.assertRaisesRegex(ValueError, "main address is present"):
            supplementary_paths(raw.encode(), REVISION, "bulk", {ADDRESS})


if __name__ == "__main__":
    unittest.main()
