from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.december_2014_historical_cohort import NAMESPACE, RECOVERED, evaluate, generate, paragraph_edits
from jplaw.local_tax_amendment_relay import LAW as LOCAL_TAX, numbered_parent_selectors
from jplaw.prove import check
from jplaw.shared_legacy_commencement import separate_leading_toc
from jplaw.social_medical_bond import expected_duty, thresholds
from jplaw.source import json_bytes


REPORT = Path("evidence/historical-december-2014-cohort.json")
PROOF = Path("evidence/cases/December2014HistoricalCohortCertificates.lean")
MANIFEST = Path("evidence/historical-december-2014-cohort-certificates.json")
INPUTS = [Path("evidence/historical-ndl-index-gaps.json"), Path("evidence/legacy-citation-comparison.json"),
          Path("research/shared-legacy-commencement.json"), Path("research/december-2014-historical-cohort.json")]


class DecemberHistoricalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_bytes())
        cls.rows = {row["law"]: row for row in cls.report["cases"]}

    def test_all_cohort_citations_and_indirect_transitional_bounds(self):
        self.assertEqual(self.report["citation_spans"], {"revisions": 1, "spans": 12})
        self.assertEqual(self.report["counts"]["catalogue_events"], 33)
        self.assertEqual(self.report["counts"]["reviewed_clauses"], 48)
        self.assertEqual(sum(row["status"] == RECOVERED for row in self.rows.values()), 5)
        self.assertEqual(self.rows[LOCAL_TAX]["unresolved"], [])
        insurance = self.rows["407AC0000000105"]
        self.assertEqual(insurance["displays"]["before"]["day"], "2013-05-02")
        self.assertEqual(insurance["comparison"]["units"][0]["address"], ["5"])
        article2, = [row for row in insurance["amendments"]["reviews"] if row["status"] == "paragraph-outside-edited-paragraphs"]
        self.assertEqual(article2["paragraph_edits"], [19, 21, 22])
        reach, = [row for row in insurance["amendments"]["reviews"] if row["status"] == "all-clause-phases-pending"]
        self.assertEqual(reach["date_windows"][0]["window"], ["2015-05-01", "2015-05-01"])
        self.assertEqual({row["legal_applicability"] for row in self.rows.values()}, {"unverified"})

    def test_scope_parsers_reject_spillover_and_keep_a_mutated_paragraph(self):
        insurance = self.rows["407AC0000000105"]
        source, = [row for row in insurance["amendments"]["reviews"] if "paragraph_edits" in row]
        toc = source["review"]["table_of_contents"]
        beyond = {"text": "第二条第五項中「甲」を「乙」に改める。"}
        self.assertEqual(separate_leading_toc(toc + [beyond]), (toc, [beyond]))
        invalid = [{"text": toc[0]["text"].replace("に改める。", "に改め、第二条を削る。")}]
        with self.assertRaisesRegex(ValueError, "table-of-contents"):
            separate_leading_toc(invalid)
        self.assertEqual(paragraph_edits(beyond, (2,)), [5])
        with self.assertRaisesRegex(ValueError, "different article"):
            paragraph_edits({"text": beyond["text"][:-2] + "、第三条を削る。"}, (2,))

    def test_delegated_thresholds_and_unverified_ordinance_edition(self):
        rule = self.report["social_medical_bond"]
        text = rule["comparison"]["unit"]["text"]
        self.assertEqual(thresholds(rule["statute_text"]["text"], text), (100000000, 50))
        self.assertEqual(rule["historical_regulation_applicability"], "unverified")
        with self.assertRaisesRegex(ValueError, "Unsupported wording"):
            thresholds(rule["statute_text"]["text"], text.replace("五十を下回る", "五十以下"))
        self.assertEqual([expected_duty(True, True, True, True, 100000000, 50, total, 3)
                          for total in (149, 150, 151)], [False, True, True])
        self.assertIsNone(expected_duty(True, True, None, True, 100000000, 50, 149, 3))

    def test_local_tax_relay_reconciles_the_renumbered_supplement(self):
        local = self.rows[LOCAL_TAX]
        self.assertEqual(local["comparison"]["units"][0]["address"], ["1", "14"])
        relay = local["amendments"]["ordinal_amendment"]
        self.assertEqual([r["opening"]["anchor"] for r in relay["supplementary_enactments"]],
                         ["DA00284", "DA00287", "DA00290", "DA00292", "DA00301", "DA00308"])
        self.assertEqual([w["window"][0] for w in relay["commencement"]["second_stage"]],
                         ["2016-01-01", "2016-10-01", "2017-01-01"])
        self.assertEqual(relay["late_relay"]["original_number"], 30)
        self.assertEqual(relay["late_relay"]["catalogue_number"], 29)
        self.assertEqual(relay["renumbering"]["scope"], [28, 32])
        early = relay["early_relay"]
        self.assertEqual(early["targets"], [
            {"area": "main", "article": [71, 29]}, {"area": "supplement", "article": [41]}])
        rows = deepcopy(early["text"][1:])
        rows[0]["text"] = rows[0]["text"].replace("第二条のうち", "第一条のうち", 1)
        with self.assertRaisesRegex(ValueError, "original Article 2 selector"):
            numbered_parent_selectors(rows, early["original_commands"])
        rows = deepcopy(early["text"][1:])
        rows[2]["text"] += "第一条を削る。"
        with self.assertRaisesRegex(ValueError, "another article"):
            numbered_parent_selectors(rows, early["original_commands"])

    def test_kernel_rejects_address_scope_and_number_mutations(self):
        manifest = json.loads(MANIFEST.read_bytes())
        source, bindings = generate(self.report)
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(source, PROOF.read_bytes())
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        for name, checksum in manifest["kernel_inputs"].items():
            self.assertEqual(checksum, sha256(Path(name).read_bytes()).hexdigest())
        valid, diagnostic = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, diagnostic)
        for mutation in ("paragraph", "whole-article", "delegated", "renumbering", "indirect"):
            with self.subTest(mutation=mutation), TemporaryDirectory() as tmp:
                altered = deepcopy(self.report)
                if mutation == "paragraph":
                    insurance = next(c for c in altered["cases"] if c["law"] == "407AC0000000105")
                    row = next(r for r in insurance["amendments"]["reviews"] if "paragraph_edits" in r)
                    row["paragraph_edits"].append(5)
                elif mutation == "whole-article":
                    medical = next(c for c in altered["cases"] if c["law"] == "323AC0000000205")
                    medical["amendments"]["reviews"][0]["review"]["scope"]["main"]["articles"].append([54, 5])
                elif mutation == "delegated":
                    altered["social_medical_bond"]["comparison"]["unit"]["text"] += "。"
                else:
                    relay = next(c for c in altered["cases"] if c["law"] == LOCAL_TAX)["amendments"]["ordinal_amendment"]
                    if mutation == "renumbering":
                        relay["late_relay"]["catalogue_number"] = 30
                    else:
                        relay["early_relay"]["targets"][0]["article"] = [1]
                bad_source, bad_bindings = generate(altered)
                proof = Path(tmp) / "Bad.lean"
                proof.write_bytes(bad_source)
                valid, _ = check(proof, bad_bindings, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires archived authority responses")
    def test_offline_source_replay(self):
        actual = evaluate(Path("data"), *(json.loads(path.read_bytes()) for path in INPUTS), offline=True)
        expected = {key: value for key, value in self.report.items() if key not in {"inputs", "laws"}}
        self.assertEqual(sha256(json_bytes(actual)).hexdigest(), sha256(json_bytes(expected)).hexdigest())
