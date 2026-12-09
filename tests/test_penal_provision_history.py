from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

from jplaw.historical_stability import groups_in
from jplaw.penal_provision_history import NAMESPACE, direct_residue, evaluate, generate
from jplaw.prove import check
from jplaw.source import json_bytes
from jplaw.treaty_commencement import PDF_RECORD, find_register_row


EVIDENCE = Path("evidence")
NAME = "historical-penal-provision-replay"
PROOFS = EVIDENCE / "cases/PenalProvisionHistoryCertificates.lean"


def report():
    return json.loads((EVIDENCE / f"{NAME}.json").read_bytes())


class PenalProvisionHistoryTests(unittest.TestCase):
    def test_bounded_article_recovery_and_source_disagreement(self):
        result = report()
        self.assertEqual(result["citation"]["asof"], "2007-09-02")
        self.assertEqual(result["citation"]["address"], ["4_2", "", ""])
        self.assertEqual(len(result["amendments"]), 14)
        self.assertEqual([r["commencement"]["date"] for r in result["amendments"] if r["change"]],
                         ["1987-07-08", "1995-06-01", "2003-08-07"])
        self.assertEqual([r["commencement"]["date"] for r in result["savings"]["rewrites"]],
                         ["1995-06-01", "2004-07-08"])
        self.assertEqual(result["savings"]["text"].count("ジュネーヴ条約"), 4)
        self.assertEqual(result["treaty_commencement"]["register_alternative"], "1987-06-08")
        self.assertEqual(result["treaty_commencement"]["disagreements"], 1)
        self.assertEqual(result["text"], result["comparison"]["text"])
        self.assertEqual(result["legal_applicability"], "unverified")

    def test_lean_certificates_and_adversarial_mutations(self):
        result = report()
        lean, bindings = generate(result)
        manifest = json.loads((EVIDENCE / "historical-penal-provision-certificates.json").read_bytes())
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["lean_sha256"], sha256(PROOFS.read_bytes()).hexdigest())
        self.assertEqual(manifest["report_sha256"], sha256((EVIDENCE / f"{NAME}.json").read_bytes()).hexdigest())
        self.assertEqual(lean, PROOFS.read_bytes())
        valid, output = check(PROOFS, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        for kind in ("dropped-rewrite", "reversed-dates", "bad-capture", "backdated-treaty", "unexpected-scope"):
            with self.subTest(kind=kind), TemporaryDirectory() as directory:
                changed = deepcopy(result)
                if kind == "dropped-rewrite":
                    changed["savings"]["rewrites"][1]["edits"].clear()
                elif kind == "reversed-dates":
                    dated = next(r["commencement"] for r in changed["amendments"] if r["law_number"] == "平成15年法律第122号")
                    dated["date"] = "2008-01-01"
                elif kind == "bad-capture":
                    changed["before"]["text"] += "異文"
                elif kind == "backdated-treaty":
                    changed["treaty_commencement"]["witnesses"][1]["series"]["effect"] = "1987-06-01"
                else:
                    changed["amendments"][-1]["residual"]["scope"]["ranges"].append([[4], [5]])
                source, names = generate(changed)
                path = Path(directory) / "Variant.lean"
                path.write_bytes(source)
                valid, output = check(path, names, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, output)
                self.assertIn("mismatch", output.lower())

    def test_whole_division_context_and_new_suffix(self):
        real = report()
        modern = next(row for row in real["amendments"] if row["law_number"] == "平成7年法律第91号")
        scope = modern["residual"]
        range_ = next(g for g in scope["divisions"] if g["anchor"] == "CA00358")
        self.assertEqual(range_["last_peer"], [1, 11])
        self.assertTrue(range_["inclusive_peer_range"])
        wrong = [(range_["anchor"], range_["operation"].replace("第十一章", "第一章"))]
        with self.assertRaisesRegex(ValueError, "sibling division scope"):
            groups_in(wrong, whole_replacements=True)
        row = next(r for r in real["amendments"] if r["law_number"] == "平成15年法律第122号")
        insertion, = row["residual"]["single_insertions"]
        self.assertEqual(insertion["article"], [3, 2])
        with self.assertRaisesRegex(ValueError, "containing chapter"):
            direct_residue([{"anchor": "A", "paragraph": 1, "text": "第一編第一章を次のように改める。"}])


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires acquired original documents")
class PenalOfficialSourcesTests(unittest.TestCase):
    def test_official_replay_and_reject_incomplete_inventory(self):
        actual = report()
        ndl = json.loads((EVIDENCE / "historical-ndl-index-gaps.json").read_bytes())
        legacy = json.loads((EVIDENCE / "legacy-citation-comparison.json").read_bytes())
        recipe = json.loads(Path("research/penal-provision-history.json").read_bytes())
        generated = evaluate(Path("data"), ndl, legacy, recipe, offline=True)
        self.assertEqual(json_bytes(generated), json_bytes({key: val for key, val in actual.items() if key != "inputs"}))
        recipe["amendments"].pop(4)
        with self.assertRaisesRegex(ValueError, "complete indexed amendment interval"):
            evaluate(Path("data"), ndl, legacy, recipe, offline=True)

    def test_register_action_and_column_provenance(self):
        treaty = report()["treaty_commencement"]["witnesses"][0]
        source = treaty["register"]
        raw = (Path("data") / source["archive"]).read_bytes()
        self.assertEqual(find_register_row(raw, source["title"], "Accession"), source["row"])
        bad = raw.replace(b"Date of Effect</th>", b"Date of Deposit</th>")
        self.assertNotEqual(bad, raw)
        with self.assertRaises(ValueError):
            find_register_row(bad, source["title"], "Accession")
        with self.assertRaisesRegex(ValueError, "register title"):
            find_register_row(raw, "International Convention against the Taking of Hostages", "Accession")
        strings = treaty["series"]["excerpt"]
        pdf = Path("data") / treaty["series"]["archive"]
        pdf_candidate = run(["pdftotext", "-layout", "-f", "1", "-l", "1", str(pdf), "-"],
                            check=True, capture_output=True, timeout=30).stdout.decode("utf-8")
        self.assertIsNotNone(PDF_RECORD.search(pdf_candidate))
        self.assertTrue(any("With effect from 8 July 1987" in s for s in strings))
        altered = pdf_candidate.replace("JAPON", "FRANCE")
        self.assertNotEqual(altered, pdf_candidate)
        self.assertIsNone(PDF_RECORD.search(altered))
