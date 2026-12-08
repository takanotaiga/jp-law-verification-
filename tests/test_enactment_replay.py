from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.enactment_replay import NAMESPACE, audit, generate, parse_printed_article, replay, substitutions
from jplaw.enactments import EnactedLaw, inventory
from jplaw.house_legacy_audit import expanded_inventory, occurrences, predecessor_inventory
from jplaw.prove import check


def load(path):
    return json.loads(Path(path).read_bytes())


class EnactmentReplayTests(unittest.TestCase):
    def test_house_legacy_layout_keeps_document_anchors_and_title_offsets(self):
        source = (
            '<p align="justify">サイト案内</p><div id="mainlayout">'
            '<a name="CA01"></a><p class="hj1pj">第一条　擔保附社債信託法</p>'
            '<div><p class="hj4pj">２　本文</p></div>'
            '<a name="CA02"></a><p align="justify">第二条　本文</p>'
            '</div><p align="justify">著作権情報</p>'
        ).encode("cp932")
        self.assertEqual(EnactedLaw(source).paragraphs, [])
        document = EnactedLaw(source, expanded_layout=True)
        self.assertEqual(document.paragraphs, [
            ("CA01", "第一条　擔保附社債信託法"), (None, "２　本文"), ("CA02", "第二条　本文"),
        ])
        hit, = occurrences(document, r"[担擔]保[付附]社債信託法")
        start, stop = hit["span"]
        self.assertEqual(hit["text"][start:stop], "擔保附社債信託法")
        self.assertEqual((hit["paragraph"], hit["anchor"]), (1, "CA01"))

    def test_substitutions_distinguish_same_paragraph_items(self):
        instruction = "第二条第七項第一号中「九十センチメートル」を「七十三センチメートル」に改め、同項第三号中「千円」を「八百円」に改める。"
        rules = substitutions(instruction)
        self.assertEqual([rule[0] for rule in rules], [(2, 7, 1), (2, 7, 3)])
        units = {(2, 7, 1): {"text": "九十センチメートル"}, (2, 7, 3): {"text": "千円"},
                 (2, 7, 2): {"text": "千円"}}
        recovered, _ = replay(units, {"amendment": rules})
        self.assertEqual(recovered, {(2, 7, 1): "七十三センチメートル", (2, 7, 2): "千円", (2, 7, 3): "八百円"})
        with self.assertRaisesRegex(ValueError, "must occur once"):
            replay({**units, (2, 7, 3): {"text": "千円又は千円"}}, {"amendment": rules})
        with self.assertRaisesRegex(ValueError, "Unsupported amendment"):
            substitutions(instruction.replace("同項", "前項"))

    def test_house_anchor_and_printed_number_inventory_rejects_ambiguity(self):
        document = EnactedLaw(
            '<a name="first"></a><p class="hj3pj">第二条　本文</p>'
            '<a name="second"></a><p class="hj3pj">３　本文</p>'
            '<a name="stop"></a><p class="hj3pj">（次の見出し）</p>'.encode("cp932"))
        with self.assertRaisesRegex(ValueError, "Discontinuous printed paragraph"):
            parse_printed_article(document.section("first", "stop"), 2)
        with self.assertRaisesRegex(ValueError, "reversed House section"):
            document.section("stop", "first")
        document.paragraphs.append(("first", "重複"))
        with self.assertRaisesRegex(ValueError, "ambiguous House legal"):
            document.at("first")

    def test_replay_proofs_and_changed_substitution_mutation(self):
        source, bindings = generate(load("evidence/historical-postal-replay.json"))
        published = Path("evidence/cases/EnactmentReplayCertificates.lean")
        manifest = load("evidence/historical-postal-certificates.json")
        self.assertEqual(source, published.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(sha256(source).hexdigest(), manifest["certificate_sha256"])
        ok, log = check(published, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(ok, log)
        changed = source.decode().replace('"七十三センチメートル"', '"七十二センチメートル"', 1)
        self.assertNotEqual(changed.encode(), source)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Changed.lean"
            path.write_text(changed, encoding="utf-8")
            ok, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(ok, log)
            self.assertIn("type mismatch", log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialEnactmentReplayTests(unittest.TestCase):
    def test_expanded_layout_and_predecessor_sources_replay(self):
        root = Path("data")
        evidence = load("evidence/historical-house-legacy-audit.json")
        old = Path("evidence/historical-enactment-inventory.json").read_bytes()
        ndl = load("evidence/historical-ndl-index-gaps.json")
        self.assertEqual(expanded_inventory(root, old, offline=True), evidence["rechecked"])
        self.assertEqual(predecessor_inventory(root, ndl, evidence["law"], evidence["before"],
                                               evidence["title_pattern"], offline=True), evidence["predecessor_events"])
        self.assertEqual(len(evidence["rechecked"]), 19)
        self.assertTrue(all(row["anchored_paragraphs"] > 0 for row in evidence["rechecked"]))
        self.assertEqual(len(evidence["predecessor_events"]), 35)
        self.assertTrue(all(row["house"] or row["gazette"] for row in evidence["predecessor_events"]))
        corporate_security, = [record["house"][0] for record in evidence["predecessor_events"]
                               if record["event"]["related_ndl_id"] == "0000050328"]
        self.assertTrue(any("担保附社債信託法" in hit["text"] and "改正する" in hit["text"]
                            for hit in corporate_security["title_occurrences"]))

    def test_complete_inventory_and_postal_replay(self):
        ndl = load("evidence/historical-ndl-index-gaps.json")
        root = Path("data")
        recorded = load("evidence/historical-enactment-inventory.json")
        self.assertEqual(inventory(root, ndl, offline=True),
                         {key: value for key, value in recorded.items() if key != "ndl_report_sha256"})
        review = load("research/postal-enactment-replay.json")
        recorded = load("evidence/historical-postal-replay.json")
        replayed = audit(root, review, ndl, offline=True)
        self.assertEqual(json.loads(json.dumps(replayed)),
                         {key: value for key, value in recorded.items() if not key.endswith("_sha256")})
        self.assertEqual(sum(row["changed"] for row in replayed["comparison_units"]), 3)
        self.assertEqual(len(replayed["results"]), 4)
        altered = deepcopy(review)
        altered["amendments"]["0000136286"]["patch"] = []
        with self.assertRaisesRegex(ValueError, "differs from the independent e-Gov XML"):
            audit(root, altered, ndl, offline=True)
        altered = deepcopy(ndl)
        for entry in altered["entries"]:
            if entry["law_number"] == "平成14年法律第99号":
                entry["references"][0]["source"]["asof"] = "2012-10-02"
        with self.assertRaisesRegex(ValueError, "Citation date differs"):
            audit(root, review, altered, offline=True)
