from copy import deepcopy
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.civil_execution_registration_history import NAMESPACE, evaluate, generate
from jplaw.prove import check
from jplaw.source import json_bytes


EVIDENCE = Path("evidence")
REPORT = EVIDENCE / "historical-civil-execution-registration-stability.json"
MANIFEST = EVIDENCE / "historical-civil-execution-registration-certificates.json"
PROOF = EVIDENCE / "cases/CivilExecutionRegistrationHistoryCertificates.lean"
REVIEW = Path("research/civil-execution-registration-history.json")
NDL = EVIDENCE / "historical-ndl-index-gaps.json"
CAPTURES = EVIDENCE / "legacy-citation-comparison.json"
DEPOSIT = EVIDENCE / "historical-civil-execution-deposit-replay.json"


def read(path):
    return json.loads(path.read_bytes())


class CivilExecutionRegistrationHistoryTests(unittest.TestCase):
    def test_full_article_and_delegation_outcomes(self):
        report = read(REPORT)
        self.assertEqual(report["citation"]["asof"], "2011-06-30")
        self.assertEqual([x["address"] for x in report["comparison"]["units"]],
                         [[1, 0], [1, 1], [1, 2], [1, 3], [2, 0], [3, 0], [4, 0]])
        self.assertEqual([report["displays"][x]["day_jst"] for x in ("before", "after")],
                         ["2009-02-19", "2011-11-27"])
        self.assertEqual(report["amendments"]["criminal_procedure"]["date"], "2011-07-14")
        self.assertEqual(report["amendments"]["non_contentious"]["date_witness"]["date"], "2013-01-01")
        self.assertEqual(report["digital_replay"]["day"], "2005-03-07")
        self.assertEqual(report["digital_replay"]["stale_display"], {"day": "2005-04-10", "paragraphs": [2, 3]})
        self.assertEqual(report["court_rules"]["article"], "58_2")
        self.assertEqual(report["assessment"]["legal_conflict"], "unverified")
        self.assertEqual(report["legal_applicability"], "unverified")

    def test_kernel_rejects_scope_date_text_and_paper_trigger_mutations(self):
        report = read(REPORT)
        code, names = generate(report)
        manifest = read(MANIFEST)
        self.assertEqual(names, manifest["bindings"])
        self.assertEqual(code, PROOF.read_bytes())
        self.assertEqual(sha256(code).hexdigest(), manifest["lean_sha256"])
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        for path, expected in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(path).read_bytes()).hexdigest(), expected)
        ok, output = check(PROOF, names, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(ok, output)
        for mutation in ("indirect reach", "linked date", "stale text", "article 18 excluded", "missing paper trigger"):
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                modified = deepcopy(report)
                if mutation == "indirect reach":
                    modified["amendments"]["criminal_procedure"]["chain"]["direct_clause"] = 144
                elif mutation == "linked date":
                    modified["amendments"]["non_contentious"]["date_witness"]["date"] = "2011-06-20"
                elif mutation == "stale text":
                    change = modified["digital_replay"]["changes"][1]
                    change["stale"] = change["after"]
                elif mutation == "article 18 excluded":
                    modified["registration"]["excluded_article_numbers"].append(18)
                else:
                    modified["court_rules"]["paragraphs"][3] = "被指定者は、その旨を書面で届け出なければならない。"
                mutated_code, names = generate(modified)
                proof = Path(directory) / "Mutation.lean"
                proof.write_bytes(mutated_code)
                ok, output = check(proof, names, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(ok, output)
                self.assertIn("mismatch", output.lower())

    def test_exhaustive_channel_model_against_independent_record_oracle(self):
        namespace = "JPVerify.RegistrationCommissionOracle"
        declarations, names = [], []
        for channel, bits in product(("paper", "electronic"), product((False, True), repeat=7)):
            facts = dict(zip(("information", "valid-paper", "valid-electronic", "received-paper", "submitted-paper",
                              "designation-document", "written-notice"), bits, strict=True))
            required = {"information", "valid-" + channel}
            for trigger, condition in (("received-paper", "designation-document"), ("submitted-paper", "written-notice")):
                if facts[trigger]:
                    required.add(condition)
            expected = required <= {fact for fact, present in facts.items() if present}
            args = " ".join(("." + channel, *(str(bit).lower() for bit in bits)))
            key = sha256(args.encode()).hexdigest()
            declarations.append(f"theorem cert_{key} : compatible ⟨{args.replace(' ', ', ')}⟩ = "
                                f"{str(expected).lower()} := rfl\n#print axioms cert_{key}")
            names.append(key)
        with TemporaryDirectory() as directory:
            proof = Path(directory) / "Oracle.lean"
            proof.write_text(f"import JPVerify.RegistrationCommission\nnamespace {namespace}\nopen RegistrationCommission\n"
                             + "\n".join(declarations) + f"\nend {namespace}\n")
            ok, output = check(proof, names, axiom_free=True, namespace=namespace)
            self.assertTrue(ok, output)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires cached official XML, PDF and archival files")
class CivilExecutionRegistrationSourcesTests(unittest.TestCase):
    def test_recompute_from_official_sources(self):
        files = {"ndl_report": NDL, "captures": CAPTURES, "deposit_replay": DEPOSIT, "review": REVIEW}
        report = evaluate(Path("data"), *(read(path) for path in files.values()), offline=True)
        report["inputs"] = {name: sha256(path.read_bytes()).hexdigest() for name, path in files.items()}
        self.assertEqual(json_bytes(report), REPORT.read_bytes())

    def test_rejects_wrong_indirect_amendment_or_evidence(self):
        for mutation, error in (("indirect-scope", "region differs"), ("court-pdf", "selected official instrument"),
                                ("order-sha", "XML hash differs")):
            with self.subTest(mutation=mutation):
                review = read(REVIEW)
                if mutation == "indirect-scope":
                    review["criminal_procedure"]["indirect"]["end"] = "DA00379"
                elif mutation == "court-pdf":
                    review["court_pdf"]["url"] = "https://www.courts.go.jp/assets/20260527minjisikkoukisoku.pdf"
                else:
                    review["registration_order_xml"]["sha256"] = "0" * 64
                with self.assertRaisesRegex(ValueError, error):
                    evaluate(Path("data"), read(NDL), read(CAPTURES), read(DEPOSIT), review, offline=True)
