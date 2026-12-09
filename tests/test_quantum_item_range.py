from copy import deepcopy
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree

from jplaw.audit import independent
from jplaw.prove import check
from jplaw.quantum_item_range import BASELINE, EVIDENCE, START, STOP, range_projection, review
from jplaw.quantum_item_range_proof import MANIFEST, MODULE_PATH, NAMESPACE, generate
from jplaw.source import api_law, json_bytes


DATA = Path("data")
CACHE = DATA / "api/quantum-item-range"


class QuantumItemRangeTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(EVIDENCE.read_bytes())

    def test_published_paragraph_addition_preserves_complete_range(self):
        self.assertEqual(len(self.report["dated_responses"]), 13)
        self.assertEqual(len(self.report["targets"]), 4)
        self.assertEqual(self.report["status_counts"]["unique-single-paragraph-item-range"], 38)
        self.assertEqual(self.report["status_counts"]["unique-multi-paragraph-item-range"], 1)
        self.assertEqual(self.report["status_counts"]["outside-exact-reviewed-range-cohort"], 2058)
        for row in self.report["references"]:
            first, last = row["span"]
            self.assertEqual(row["sentence"][first:last], row["quote"])
            self.assertEqual(row["inferred_address_range"], ["16", "1", "2", "7"])
        change = self.report["published_paragraph_addition"]
        self.assertEqual(change["stated_effective_date"], "2024-04-01")
        self.assertIn("第十六条第一項", change["paragraphs"]["DA00034"])
        control = self.report["negative_control"]
        self.assertEqual(control["matching_paragraphs"], ["8", "10"])
        self.assertEqual(control["status"], "multiple-paragraphs-contain-range")

    @unittest.skipUnless(CACHE.exists(), "requires original date-selected XML")
    def test_real_xml_mutation_duplicate_interval_keeps_result_unresolved(self):
        row = self.report["dated_responses"][-1]
        document = ElementTree.fromstring((DATA / row["archive"]).read_bytes())
        article = document.find(".//MainProvision//Article[@Num='16']")
        first, second = article.findall("Paragraph")
        for item in first.findall("Item"):
            second.append(deepcopy(item))
        raw = ElementTree.tostring(document, encoding="utf-8")
        law = api_law(raw, row["revision"])
        _, nodes, _ = independent(raw)
        result = range_projection(law, nodes, "16", START, STOP)
        self.assertEqual(result["status"], "multiple-paragraphs-contain-range")
        self.assertEqual(result["matching_paragraphs"], ["1", "2"])
        self.assertNotIn("selected", result)

    @unittest.skipUnless(CACHE.exists() and BASELINE.exists(), "requires pinned baseline and original date-selected XML")
    def test_offline_original_replay_is_byte_identical(self):
        self.assertEqual(json_bytes(review(DATA, BASELINE.read_bytes(), offline=True)), EVIDENCE.read_bytes())

    @unittest.skipUnless(shutil.which("lean"), "requires Lean")
    def test_lean_rejects_treating_genuine_ambiguous_range_as_unique(self):
        lean, bindings = generate(self.report)
        self.assertEqual(lean, MODULE_PATH.read_bytes())
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(set(bindings), set(manifest["bindings"]))
        self.assertEqual(len(bindings), 5)
        self.assertEqual(sum(len(binding["source_spans"]) for binding in bindings.values()), 39)
        ok, output = check(MODULE_PATH, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(ok, output)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Mutated.lean"
            path.write_bytes(lean.replace(b"= [8, 10] := by decide", b"= [8] := by decide", 1))
            ok, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertFalse(ok)
        self.assertIn("tactic 'decide' proved that the proposition", output)
