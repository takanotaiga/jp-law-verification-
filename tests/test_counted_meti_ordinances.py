from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.counted_meti_ordinances import NAMESPACE, generate, parse_publication, project, transcribe
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/counted-meti-ordinances.json")
PROOF = Path("evidence/cases/CountedMETIOrdinanceCertificates.lean")
MANIFEST = Path("evidence/counted-meti-ordinances-certificates.json")


class CountedMETIOrdinanceTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_complete_ordinance_footprint_and_commencement(self):
        publication = parse_publication(self.report["transcript"])
        self.assertEqual(publication, self.report["publication"])
        self.assertEqual(publication["promulgated"], "2015-06-30")
        self.assertEqual(publication["effective"], "2015-07-01")
        change, inserted = publication["directives"]
        self.assertEqual((change["article"], change["paragraph"]), (16, 2))
        self.assertEqual(change["after"], "参画する")
        self.assertEqual(change["inserted"], "（貿易管理部の所掌に属するものを除く。）")
        self.assertEqual((inserted["after_article"], inserted["article"], inserted["suffix"]), (30, 30, 2))
        self.assertTrue(inserted["new_article"].endswith("３ロボット政策室に、室長を置く。"))
        inventory = self.report["inventory"]
        self.assertEqual(len(inventory["candidates"]), 7)
        unresolved = {row["source_id"] for row in inventory["candidates"]} - {inventory["verified_source_id"]}
        self.assertEqual(unresolved, set(inventory["unreviewed_source_ids"]))
        self.assertEqual(len(unresolved), 6)

    def test_rejects_an_incomplete_reordered_or_extended_region(self):
        transcript = self.report["transcript"]
        variants = (
            transcript.removesuffix("規則〇公正取引委員会規則第七号"),
            transcript.replace("第三十条の二", "第三十一条の二"),
            transcript.replace("附則", "第三百十四条第三号を削る。附則"),
            transcript + "他の省令",
        )
        for mutation in variants:
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                parse_publication(mutation)

    def test_rejects_a_modified_pdf_before_extraction(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "gazette.pdf"
            path.write_bytes(b"%PDF-1.4\n")
            with self.assertRaisesRegex(ValueError, "PDF hash"):
                transcribe(path)

    def test_certificate_rejects_a_touch_to_article_314(self):
        source, certificates = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(source, PROOF.read_bytes())
        self.assertEqual(certificates, manifest["bindings"])
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        self.assertEqual(sha256(source).hexdigest(), manifest["lean_sha256"])
        valid, output = check(PROOF, certificates, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Mutated.lean"
            self.report["directive_article_base_numbers"].append(314)
            source, certificates = generate(self.report)
            path.write_bytes(source)
            valid, output = check(path, certificates, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires archived publications")
    def test_original_gazette_and_ndl_replay(self):
        self.assertEqual(json_bytes(project(Path("data"), offline=True)), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
