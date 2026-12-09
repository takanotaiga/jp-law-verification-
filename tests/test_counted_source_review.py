from hashlib import sha256
import json
import os
from pathlib import Path
import unittest

from jplaw.counted_source_review import NAMESPACE, generate, review
from jplaw.prove import check
from jplaw.source import json_bytes


INDEX = Path("evidence/counted-reference-index.json")
REPORT = Path("evidence/counted-reference-source-review.json")
PROOF = Path("evidence/cases/CountedSourceReviewCertificates.lean")
MANIFEST = Path("evidence/counted-reference-source-review-certificates.json")


class CountedSourceReviewTests(unittest.TestCase):
    def setUp(self):
        self.result = json.loads(REPORT.read_bytes())

    def test_publication_distinguishes_removal_and_projection(self):
        postwar = self.result["postwar"]
        self.assertEqual(postwar["original_target_numbers"], [1, 2])
        self.assertEqual([r["number"] for r in postwar["consolidated_articles"]], [3, 4])
        self.assertEqual(postwar["house_article_3_body"], postwar["xml_article_3_body"])
        amami = self.result["amami"]
        self.assertEqual([r["number"] for r in amami["consolidated_articles"]], [5, 6])
        self.assertEqual(amami["status"], "original-text-required-for-omitted-prefix")
        meti = self.result["meti"]
        self.assertEqual(meti["removed_item"]["address"], ["1", "3"])
        self.assertEqual(meti["old_reference_item"]["text"], meti["new_reference_item"]["text"])
        self.assertEqual(meti["old_reference_item"]["address"], ["1", "6"])
        self.assertEqual(meti["new_reference_item"]["address"], ["1", "5"])
        relocated = meti["identical_text_in_article_307_item_15"]
        self.assertEqual(relocated["latest_xml"]["address"], ["1", "15"])
        self.assertEqual(relocated["latest_xml"]["text"], meti["removed_item"]["text"])
        self.assertEqual(relocated["later_display"]["text"], meti["removed_item"]["text"])

    def test_published_source_review_propositions_replay_without_axioms(self):
        lean, bindings = generate(self.result)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(PROOF.read_bytes(), lean)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(lean).hexdigest())
        self.assertEqual(manifest["lean_toolchain_sha256"], sha256(Path("lean-toolchain").read_bytes()).hexdigest())
        self.assertEqual(len(bindings), 3)
        valid, output = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)

    def test_shortage_queue_retains_the_supported_amendment_and_exact_span(self):
        report = json.loads(INDEX.read_bytes())
        covered = [self.result[name]["reference"] for name in ("postwar", "amami", "subsidies", "meti")]
        covered.extend(self.result["unreviewed_shortages"])
        self.assertCountEqual(covered, report["shortage_candidates"])
        self.assertEqual(len(covered), report["status_counts"]["counted-relative-insufficient-siblings"])
        subsidies = self.result["subsidies"]
        self.assertEqual(subsidies["reference"]["span"], [610, 613])
        self.assertEqual(subsidies["reference"]["quote"], "前二項")
        self.assertEqual(len(subsidies["preceding_local_paragraphs"]), 1)
        self.assertEqual(subsidies["status"], "verbatim-reference-retained-after-deletion-and-renumbering")
        linkage = subsidies["prior_witness"]
        manifest = Path(linkage["manifest"]).read_bytes()
        self.assertEqual(sha256(manifest).hexdigest(), linkage["manifest_sha256"])
        self.assertEqual(sha256(Path(linkage["path"]).read_bytes()).hexdigest(), linkage["sha256"])
        bound = json.loads(manifest)["bindings"]
        self.assertEqual(len(linkage["certificates"]), 2)
        self.assertTrue(all(bound[cert]["revision"] == subsidies["reference"]["revision"]
                            for cert in linkage["certificates"]))

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires archived publications")
    def test_original_publication_replay(self):
        indexed = INDEX.read_bytes()
        audited = review(Path("data"), json.loads(indexed), offline=True)
        audited["index_report_sha256"] = sha256(indexed).hexdigest()
        self.assertEqual(json_bytes(audited), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
