from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.factory_jurisdiction_history import NAMESPACE, RECONSTRUCTED, evaluate, generate
from jplaw.factory_jurisdiction_model import bind, factory_worlds
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/historical-factory-jurisdiction-stability.json")
PROOF = Path("evidence/cases/FactoryJurisdictionHistoryCertificates.lean")
MANIFEST = Path("evidence/historical-factory-jurisdiction-certificates.json")
INPUTS = [Path("evidence/historical-ndl-index-gaps.json"), Path("evidence/legacy-citation-comparison.json"),
          Path("research/civil-execution-registration-history.json"), Path("research/factory-jurisdiction-history.json")]


class FactoryJurisdictionTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_earlier_numbered_citations_and_indirect_remapping(self):
        r = self.report
        self.assertEqual(r["status"], RECONSTRUCTED)
        self.assertEqual(r["citation"]["address"], ["10", "2", ""])
        self.assertEqual(r["citation_audit"], {"revisions": 1, "spans": 3})
        self.assertEqual(r["civil"]["neighbor"]["new"], [10, 2])
        self.assertEqual(r["criminal"]["calendar"]["date"], "2011-07-14")
        self.assertEqual(r["criminal"]["trade"]["scope"]["main"]["articles"], [[92]])
        new = r["criminal"]["companies"]["rewrite"]
        self.assertEqual((new["old"], new["new"]), ("第三百条第一項", "第二百七十八条第一項"))
        self.assertEqual(r["criminal"]["companies"]["scope"]["main"]["articles"], [[76]])
        self.assertEqual(r["legal_applicability"], "unverified")

    def test_incorporation_and_unknown_law_scope(self):
        v = self.report["model"]
        self.assertEqual(v["imported_paragraphs"], [2, 3])
        self.assertEqual(v["direct_nonappeal_predecessors"], [1, 2])
        self.assertEqual({row[-1] for row in factory_worlds() if row[0] is None}, {None})
        edited = deepcopy(v["factory_source"])
        edited[1]["text"] = edited[1]["text"].replace("及第三項", "及第四項")
        with self.assertRaisesRegex(ValueError, "expected two paragraphs"):
            bind(edited, self.report["comparison"]["article"])

    def test_lean_closes_only_the_numbered_reviewed_scope(self):
        lean, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(lean, PROOF.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        for path, digest in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(path).read_bytes()).hexdigest(), digest)
        ok, log = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(ok, log)
        for field in ("neighbor", "parent", "relay", "paragraph"):
            altered = deepcopy(self.report)
            if field == "neighbor":
                altered["civil"]["neighbor"]["new"] = [10]
            elif field == "parent":
                altered["criminal"]["trade"]["predecessor_scope"]["supplement"]["articles"].append([12])
            elif field == "relay":
                altered["criminal"]["companies"]["rewrite"]["new"] = "第二百七十九条第一項"
            else:
                altered["model"]["imported_paragraphs"] = [1, 3]
            src, props = generate(altered)
            with self.subTest(field=field), TemporaryDirectory() as tmp:
                path = Path(tmp) / "Bad.lean"
                path.write_bytes(src)
                valid, _ = check(path, props, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires archived original enactments")
    def test_offline_sources_reproduce_report(self):
        actual = evaluate(Path("data"), *(json.loads(path.read_bytes()) for path in INPUTS), offline=True)
        final = {k: v for k, v in self.report.items() if k != "inputs"}
        self.assertEqual(sha256(json_bytes(actual)).digest(), sha256(json_bytes(final)).digest())
