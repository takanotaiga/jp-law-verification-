from copy import deepcopy
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.civil_execution_deposit_history import ACT, NAMESPACE, evaluate, generate
from jplaw.prove import check
from jplaw.source import json_bytes


EVIDENCE = Path("evidence")
REPORT = EVIDENCE / "historical-civil-execution-deposit-replay.json"
MANIFEST = EVIDENCE / "historical-civil-execution-deposit-certificates.json"
PROOF = EVIDENCE / "cases/CivilExecutionDepositHistoryCertificates.lean"
REVIEW = Path("research/civil-execution-deposit-history.json")
NDL = EVIDENCE / "historical-ndl-index-gaps.json"
CAPTURES = EVIDENCE / "legacy-citation-comparison.json"


def read(path):
    return json.loads(path.read_bytes())


class CivilExecutionDepositHistoryTests(unittest.TestCase):
    def test_two_reconstructed_paragraphs_and_delayed_display(self):
        report = read(REPORT)
        self.assertEqual(report["citation"]["address"], ["156", "1", ""])
        self.assertEqual(report["commencement"]["date"], report["citation"]["asof"])
        self.assertEqual(report["commencement"]["date"], "2005-04-01")
        self.assertEqual(report["display_discrepancy"]["day"], "2005-04-10")
        self.assertEqual(report["displays"]["later"]["day"], "2005-06-16")
        self.assertIn(ACT, report["observed_notices"]["after"])
        self.assertNotIn(ACT, report["observed_notices"]["later"])
        first, second = report["changes"]
        self.assertIn("差押命令により差し押さえられた金銭債権に限る", first["reconstructed"])
        self.assertIn("差押命令、差押処分又は仮差押命令", second["reconstructed"])
        for row in (first, second):
            self.assertEqual(row["before"]["text"], row["stale"]["text"])
            self.assertEqual(row["reconstructed"], row["comparison"]["text"])
        self.assertEqual(set(report["transition"]["rules"]), {"3", "8", "9", "10"})
        self.assertEqual(report["legal_applicability"], "unverified")

    def test_certificates_reject_changed_dates_scope_and_transcription(self):
        report = read(REPORT)
        lean, bindings = generate(report)
        manifest = read(MANIFEST)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(lean, PROOF.read_bytes())
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(lean).hexdigest())
        for path, expected in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(path).read_bytes()).hexdigest(), expected)
        valid, output = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        for mutation in ("commencement", "scope", "second-paragraph", "missing-savings-proviso", "inserted-article"):
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                variant = deepcopy(report)
                if mutation == "commencement":
                    variant["commencement"]["date"] = "2005-04-11"
                elif mutation == "scope":
                    row = next(e for e in variant["catalogue"]["events"] if e["number"] == ACT)
                    row["direct"]["scope"]["main"]["ranges"].append([[155], [157]])
                elif mutation == "second-paragraph":
                    row = variant["changes"][1]
                    row["later"]["text"] = row["before"]["text"]
                elif mutation == "missing-savings-proviso":
                    passage = variant["transition"]["rules"]["3"]["original"][0]
                    passage["text"] = passage["text"].split("ただし、")[0]
                else:
                    row = next(e for e in variant["catalogue"]["events"] if e["number"] == ACT)
                    row["direct"]["inserted_article_numbers"][1] = [156]
                changed, names = generate(variant)
                proof = Path(directory) / "Tampered.lean"
                proof.write_bytes(changed)
                valid, output = check(proof, names, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, output)
                self.assertIn("mismatch", output.lower())

    def test_transitional_abstraction_against_all_boolean_completions(self):
        # Independent oracle. Complete each unknown factual predicate both ways,
        # then compare the possible outcomes to the Lean classification.
        completions = {"established": (True,), "excluded": (False,), "unknown": (False, True)}
        labels = {frozenset([True]): "established", frozenset([False]): "excluded",
                  frozenset([False, True]): "unknown"}
        namespace = "JPVerify.CivilExecutionTransitionOracle"
        statements, bindings = [], []
        for inputs in product(completions, repeat=4):
            scenarios = product(*(completions[item] for item in inputs))
            reach, preservation = set(), set()
            for earlier, penalty, special, effect in scenarios:
                reach.add(earlier and not (penalty or special))
                preservation.add(effect)
            arguments = " ".join("." + item for item in inputs)
            expected = f"(.{labels[frozenset(reach)]}, .{labels[frozenset(preservation)]})"
            key = sha256(arguments.encode()).hexdigest()
            statements.append(f"theorem cert_{key} : assessment {arguments} = {expected} := rfl\n#print axioms cert_{key}")
            bindings.append(key)
        with TemporaryDirectory() as directory:
            proof = Path(directory) / "Oracle.lean"
            proof.write_text(f"import JPVerify.CivilExecutionTransition\nnamespace {namespace}\n"
                             "open CivilExecutionTransition\n" + "\n".join(statements) + f"\nend {namespace}\n")
            valid, output = check(proof, bindings, axiom_free=True, namespace=namespace)
            self.assertTrue(valid, output)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires acquired official and archival files")
class CivilExecutionDepositSourceTests(unittest.TestCase):
    def test_recompute_from_independent_sources(self):
        report = evaluate(Path("data"), read(NDL), read(CAPTURES), read(REVIEW), offline=True)
        report["inputs"] = {name: sha256(path.read_bytes()).hexdigest() for name, path in (
            ("ndl_report", NDL), ("captures", CAPTURES), ("review", REVIEW))}
        self.assertEqual(json_bytes(report), REPORT.read_bytes())

    def test_missing_catalogue_event_and_wrong_date_order_fail_closed(self):
        for mutation, diagnostic in (("catalogue", "Incomplete"), ("order", "order identity")):
            with self.subTest(mutation=mutation):
                recipe = read(REVIEW)
                if mutation == "catalogue":
                    del recipe["events"]["平成16年法律第165号"]
                else:
                    recipe["order_ndl_id"] = "0000100003"
                with self.assertRaisesRegex(ValueError, diagnostic):
                    evaluate(Path("data"), read(NDL), read(CAPTURES), recipe, offline=True)

    def test_tampered_amendment_classification_and_comparison_fail_closed(self):
        for mutation, diagnostic in (("amendment", "region differs"), ("comparison", "XML hash differs")):
            with self.subTest(mutation=mutation):
                recipe = read(REVIEW)
                if mutation == "amendment":
                    recipe["events"][ACT]["region"]["end"] = "CA00239"
                else:
                    recipe["comparison"]["sha256"] = "0" * 64
                with self.assertRaisesRegex(ValueError, diagnostic):
                    evaluate(Path("data"), read(NDL), read(CAPTURES), recipe, offline=True)
