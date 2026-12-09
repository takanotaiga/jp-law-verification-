from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jplaw.legacy_stable_article import NAMESPACE as STABLE_NAMESPACE, evaluate as stable, generate as stable_proof
from jplaw.prove import check
from jplaw.shared_legacy_commencement import NAMESPACE, evaluate, generate, select_list, selector_mask
from jplaw.source import json_bytes


EVIDENCE = Path("evidence")
RESEARCH = Path("research")
SHARED = "shared-legacy-commencement"
STABLE = "legacy-stable-article"
NDL = "historical-ndl-index-gaps"
CAPTURES = "legacy-citation-comparison"
RECOVERY = "historical-administrative-organization-html-stability"


def read(directory, name):
    return json.loads((directory / f"{name}.json").read_bytes())


def check_mutation(source, bindings, namespace):
    with TemporaryDirectory() as directory:
        path = Path(directory) / "Mutated.lean"
        path.write_bytes(source)
        return check(path, bindings, axiom_free=True, namespace=namespace)


class SharedLegacyCommencementTests(unittest.TestCase):
    def assert_certificate(self, report_name, certificate_name, lean_name, namespace, generate):
        data = (EVIDENCE / f"{report_name}.json").read_bytes()
        code, names = generate(json.loads(data))
        manifest = read(EVIDENCE, certificate_name)
        proof = EVIDENCE / f"cases/{lean_name}.lean"
        self.assertEqual(names, manifest["bindings"])
        self.assertEqual(code, proof.read_bytes())
        self.assertEqual(sha256(data).hexdigest(), manifest["report_sha256"])
        self.assertEqual(sha256(code).hexdigest(), manifest["lean_sha256"])
        for path, checksum in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(path).read_bytes()).hexdigest(), checksum)
        valid, log = check(proof, names, axiom_free=True, namespace=namespace)
        self.assertTrue(valid, log)

    def test_checked_shared_scope_and_archive_status(self):
        report = read(EVIDENCE, SHARED)
        self.assertEqual(report["counts"]["citation_amendment_edges"], 28)
        self.assertEqual(report["counts"]["amending_clause_checks"], 38)
        self.assertEqual(report["counts"]["scope_status"], {"outside-projected-scope": 35, "unresolved": 3})
        self.assertEqual(report["counts"]["printed_after_reviewed_clauses_commenced"], 4)
        self.assertTrue(all(row["citation_date_text"] == row["legal_applicability"] == "unverified"
                            for row in report["comparisons"]))
        financial = report["publications"]["平成26年法律第44号"]
        self.assertEqual(financial["phases"]["2"]["window"], ["2014-05-30", "2014-11-30"])
        self.assertEqual(financial["date_evidence"]["2"]["date"], "2014-11-29")
        self.assertIn("平成26年法律第44号", financial["date_evidence"]["2"]["source_paragraph"])
        link = report["publications"]["平成26年法律第91号"]
        self.assertEqual(link["parent"]["law_number"], "平成26年法律第90号")
        self.assertEqual(link["linked"]["law_number"], "平成25年法律第45号")
        self.assertEqual(link["parent"]["date"], "2015-05-01")
        self.assertEqual(link["linked"]["date_evidence"]["date"], "2014-12-01")
        self.assert_certificate(SHARED, SHARED + "-certificates", "SharedLegacyCommencementCertificates", NAMESPACE,
                                generate)

    def test_kernel_rejects_false_status_and_false_scope(self):
        original = read(EVIDENCE, SHARED)
        for mutation in ("scope", "status", "later-of"):
            with self.subTest(mutation=mutation):
                report = deepcopy(original)
                row = next(r for r in report["comparisons"] if r["citation"]["address"] == ["139_8", "", ""]
                           and r["amendment"] == "平成26年法律第91号")
                review, = row["reviews"]
                if mutation == "scope":
                    review["scope"]["main"]["ranges"].append([[139, 7], [139, 9]])
                elif mutation == "status":
                    review["phases"][0]["citation_day_status"] = "commenced"
                else:
                    report["publications"][row["amendment"]]["linked"]["date_evidence"]["date"] = "2015-06-01"
                passed, log = check_mutation(*generate(report), NAMESPACE)
                self.assertFalse(passed, log)

    def test_qualified_and_unqualified_lists_agree_only_at_same_ordinal(self):
        report = read(EVIDENCE, SHARED)
        row = next(r for r in report["comparisons"] if r["law"] == "322AC0000000132"
                   and r["amendment"] == "平成24年法律第86号")
        early, later = row["reviews"]
        self.assertIn("（昭和二十二年法律第百三十二号）", early["selected_row"]["text"])
        self.assertNotIn("（昭和二十二年法律第百三十二号）", later["selected_row"]["text"])
        selector = "前（「規定（」を「規定並びに」に）後"
        self.assertEqual(selector_mask(selector), "前" + "□" * (len(selector) - 2) + "後")
        base = [{"text": "opener"}, early["selected_row"]]
        with self.assertRaisesRegex(ValueError, "not consecutively numbered"):
            select_list(base)
        qualified = {"text": early["selected_row"]["text"].replace("二　", "一　", 1)}
        paired = {"text": later["selected_row"]["text"].replace("二　", "一　", 1)}
        law = select_list([base[0], qualified])
        self.assertEqual(len(select_list([base[0], paired], previous=law)), 1)
        paired["text"] = paired["text"].replace("第九十二条の五", "第九十二条の六")
        with self.assertRaisesRegex(ValueError, "differs from its qualified predecessor"):
            select_list([base[0], paired], previous=law)

    def test_stability_certificate_rejects_temporal_and_text_corruption(self):
        self.assert_certificate(RECOVERY, STABLE + "-certificates", "LegacyStableArticleCertificates",
                                STABLE_NAMESPACE, stable_proof)
        for mutation in ("schedule", "text"):
            with self.subTest(mutation=mutation):
                report = read(EVIDENCE, RECOVERY)
                if mutation == "schedule":
                    report["schedule"]["window"] = ["2013-01-01"] * 2
                else:
                    report["xml_comparison"]["source_sentences"][0]["text"] += "。"
                passed, log = check_mutation(*stable_proof(report), STABLE_NAMESPACE)
                self.assertFalse(passed, log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official source files")
class OfficialSharedLegacyCommencementTests(unittest.TestCase):
    def test_official_inputs_reproduce_both_reports(self):
        ndl, captures = (read(EVIDENCE, key) for key in (NDL, CAPTURES))
        for evaluation, recipe, report in ((evaluate, SHARED, SHARED), (stable, STABLE, RECOVERY)):
            with self.subTest(report=report):
                actual = evaluation(Path("data"), ndl, captures, read(RESEARCH, recipe), offline=True)
                self.assertEqual(json_bytes(actual),
                                 json_bytes({k: v for k, v in read(EVIDENCE, report).items() if k != "inputs"}))

    def test_regulator_notice_must_match_enacted_term_within_bound(self):
        from jplaw.shared_legacy_commencement import regulator_phase_date

        report = read(EVIDENCE, SHARED)["publications"]["平成26年法律第44号"]
        recipe = read(RESEARCH, SHARED)["amendments"]["平成26年法律第44号"]["regulator_dates"]["2"]
        source = report["date_evidence"]["2"]
        raw = (Path("data") / source["archive"]).read_bytes()
        record = {"title": "金融商品取引法等の一部を改正する法律", "promulgated": "2014-05-30"}
        for old, new in (("具体的には、平成26年11月29日（土）", "具体的には、平成26年12月1日（月）"),
                         ("６月を超えない範囲", "７月を超えない範囲")):
            with self.subTest(old=old), TemporaryDirectory() as directory:
                root = Path(directory)
                altered = raw.replace(old.encode(), new.encode())
                self.assertNotEqual(raw, altered)

                def substitute(url, path, inspect):
                    path.parent.mkdir(parents=True)
                    path.write_bytes(altered)
                    inspect(path)

                notice = {**recipe, "sha256": sha256(altered).hexdigest()}
                with patch("jplaw.shared_legacy_commencement.fetch", substitute):
                    with self.assertRaisesRegex(ValueError, "differs from the enacted commencement selector"):
                        regulator_phase_date(root, report["number"], record, report["phases"]["2"], notice,
                                             offline=False)

    def test_reject_broken_house_provenance_and_a_new_printed_pendency(self):
        ndl, captures = (read(EVIDENCE, key) for key in (NDL, CAPTURES))
        recipe = read(RESEARCH, SHARED)
        recipe["amendments"]["平成26年法律第91号"]["link"]["house"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "House publication hash mismatch"):
            evaluate(Path("data"), ndl, captures, recipe, offline=True)
        row = next(r for r in captures["comparisons"] if r["law"] == "323AC0000000120")
        row["observations"][0]["projection"]["printed_uncommenced"].append({"law_number": "平成24年法律第47号"})
        with self.assertRaisesRegex(ValueError, "Incomplete historical stability bracket"):
            stable(Path("data"), ndl, captures, read(RESEARCH, STABLE), offline=True)
