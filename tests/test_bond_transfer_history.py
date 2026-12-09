from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.bond_transfer_history import FOUND, NAMESPACE, derive, evaluate, generate, rewrite
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/historical-bond-transfer-replay.json")
CERTIFICATES = Path("evidence/cases/BondTransferHistoryCertificates.lean")
MANIFEST = Path("evidence/historical-bond-transfer-certificates.json")
INPUTS = [Path(path) for path in ("evidence/historical-ndl-index-gaps.json", "evidence/legacy-citation-comparison.json",
                                "research/bond-transfer-history.json")]


class BondTransferHistoryTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_article_move_and_delayed_paragraph_edit(self):
        r = self.report
        self.assertEqual(r["status"], FOUND)
        self.assertEqual(r["legal_applicability"], "unverified")
        self.assertEqual((r["citation"]["asof"], r["citation"]["address"]), ("2009-01-05", ["278", "1", ""]))
        self.assertEqual(r["edits"]["renumber"], [129, 300, 278])
        self.assertEqual(r["citation_source"]["audit"], {"revisions": 1, "spans": 1})
        self.assertEqual(len(r["catalogue"]["events"]), 10)
        self.assertEqual(sum(len(blocks) for blocks in r["review"].values()), 21)
        self.assertEqual(r["timing"]["late_trust"]["date"], "2010-07-01")
        self.assertIn("第一号から第十一号まで", r["asof"]["text"])
        self.assertEqual(rewrite(r["asof"]["text"], r["edits"]["late_edits"]), r["comparison"]["unit"]["text"])

    def test_stale_display_is_retained_as_observation(self):
        x = self.report
        before = x["legacy"]["earliest"]["unit"]["text"]
        stale = x["legacy"]["post-commencement-stale-text"]
        self.assertGreater(stale["day"], x["timing"]["company"]["date"])
        self.assertEqual(stale["unit"]["text"], before)
        updated = rewrite(before, x["history"][0]["edits"])
        self.assertNotEqual(updated, stale["unit"]["text"])
        self.assertEqual(rewrite(updated, x["edits"]["trust_edits"]), rewrite(updated, [x["edits"]["nested_range_edit"]]))
        with self.assertRaisesRegex(ValueError, "number of amendment operands"):
            rewrite(rewrite(updated, x["edits"]["trust_edits"]), [x["edits"]["nested_range_edit"]])

    def test_wrong_nested_replacement_is_rejected_at_translation(self):
        operations = {name: region["selected_directives"] for block in deepcopy(self.report["review"]).values()
                      for name, region in block.items()}
        changes = operations["company-relay"][0]
        changes["text"] = changes["text"].replace("第百二十条、第百二十一条、第百二十二条", "第百二十条、第百二十二条")
        with self.assertRaisesRegex(ValueError, "range expansion disagree"):
            derive(operations)

    def test_kernel_rechecks_timing_text_and_address(self):
        raw, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(raw, CERTIFICATES.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(sha256(raw).hexdigest(), manifest["lean_sha256"])
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        for name, pinned in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(name).read_bytes()).hexdigest(), pinned)
        valid, log = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        for field, kind in (("address", "before-renumbering-and-day-of-citation"),
                            ("effective", "later-xml-accounts-for-the-delayed-change"),
                            ("multiplicity", "before-renumbering-and-day-of-citation"),
                            ("archive", "citation-day-and-post-commencement-archive")):
            changed = deepcopy(self.report)
            if field == "address":
                changed["history"][2]["to"] = 279
            elif field == "effective":
                changed["history"][3]["effective"] = "2009-01-05"
            elif field == "multiplicity":
                changed["history"][1]["edits"][0]["count"] = 1
            else:
                changed["legacy"]["after"]["unit"]["text"] = changed["comparison"]["unit"]["text"]
            generated, mutated = generate(changed)
            with self.subTest(field=field), TemporaryDirectory() as tmp:
                name, = [key for key, binding in mutated.items() if binding["kind"] == kind]
                header = generated.split(b"\ntheorem ", 1)[0]
                certificate = generated.split(f"theorem cert_{name}".encode())[1].split(b"\n\n", 1)[0]
                code = Path(tmp) / "Corrupted.lean"
                code.write_bytes(header + f"\ntheorem cert_{name}".encode() + certificate + f"\nend {NAMESPACE}\n".encode())
                accepted, _ = check(code, {name: mutated[name]}, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(accepted)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned authoritative source files")
    def test_independent_inputs_rebuild_evidence(self):
        report = evaluate(Path("data"), *(json.loads(path.read_bytes()) for path in INPUTS), offline=True)
        stored = {k: v for k, v in self.report.items() if k != "inputs"}
        self.assertEqual(json_bytes(report), json_bytes(stored))


if __name__ == "__main__":
    unittest.main()
