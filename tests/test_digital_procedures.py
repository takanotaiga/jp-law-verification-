from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.appendix_scope import annex_projection
from jplaw.electronic_filing_fees import NAMESPACE as FEE_NAMESPACE, audit as audit_fees, generate as generate_fees
from jplaw.enactments import EnactedLaw
from jplaw.historical_recovery_status import (
    LEGACY_COMPARISONS, LOCAL_ARCHIVE, LOCAL_ARCHIVED_TEXT, LOCAL_COMMENCEMENT, LOCAL_DEFINITION,
    LOCAL_TRANSITIONS, RECOVERIES, SHARED_LEGACY_COMMENCEMENT, reconcile,
)
from jplaw.historical_stability import NAMESPACE, audit, generate
from jplaw.prove import check
from jplaw.source import json_bytes


REPLAY = Path("evidence/historical-digital-procedures-replay.json")
REVIEW = Path("research/digital-procedures-stability.json")
CERTIFICATES = Path("evidence/cases/DigitalProceduresHistoricalCertificates.lean")
FEE_REPORT = Path("evidence/electronic-filing-fees.json")
FEE_CERTIFICATES = Path("evidence/cases/ElectronicFilingFeeCertificates.lean")


def load(path):
    return json.loads(Path(path).read_bytes())


def enactment(markup):
    return EnactedLaw(f'<p class="hj3pj"><a name="start"></a>改正</p>{markup}'.encode("cp932"))


class DigitalProceduresTests(unittest.TestCase):
    def test_projection_preserves_article_text_inside_a_physical_table(self):
        document = enactment('<p class="hj3pj"><a name="cmd"></a>別表に次のように加える。</p>'
                             '<table><tr><td><p class="hj3pj">第三条</p></td></tr></table>'
                             '<p class="hj3pj"><a name="next"></a>第十二条を削る。</p>')
        live, annexes = annex_projection(document, "start", document.paragraphs[1:], [3])
        self.assertEqual(live, [("next", "第十二条を削る。")])
        self.assertEqual(annexes[0]["cells"], [{"paragraph": 3, "anchor": None,
                                               "physical_cell": [1, 1, 1], "text": "第三条"}])

    def test_projection_rejects_ambiguous_operation_and_detached_payloads(self):
        for markup, error in (
            ('<p class="hj3pj">別表及び第三条を削る。</p>', 'Unclassified annex operation'),
            ('<p class="hj3pj">別表及び本則を削る。</p>', 'Unclassified annex operation'),
            ('<p class="hj3pj">別表旅券法（昭和二十六年法律第二百六十七号）の項中「第三条を削る。</p>',
             'Unbalanced amendment quotations'),
            ('<p class="hj3pj">別表に次のように加える。</p>'
             '<table><tr><td></td><p class="hj3pj">第三条</p></tr></table>', 'Expected one physical table'),
            ('<table><tr><td><p class="hj3pj">第三条</p></td></tr></table>', 'without an annex command'),
        ):
            with self.subTest(markup=markup), self.assertRaisesRegex(ValueError, error):
                document = enactment(markup)
                annex_projection(document, "start", document.paragraphs[1:], [3])

    def test_kernel_rejects_changed_historical_article(self):
        report = load(REPLAY)
        source, bindings = generate(report)
        self.assertEqual(source, CERTIFICATES.read_bytes())
        valid, log = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        report["articles"]["3"]["comparison"][0]["text"] += "異文"
        altered, bindings = generate(report)
        self.assertNotEqual(source, altered)
        with TemporaryDirectory() as tmp:
            variant = Path(tmp) / "MutatedText.lean"
            variant.write_bytes(altered)
            valid, log = check(variant, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertFalse(valid, log)
        self.assertIn("type mismatch", log)

    def test_recovery_ledger_rejects_double_counted_citation(self):
        evidence = Path("evidence")
        report = reconcile(evidence)
        self.assertEqual(json_bytes(report), (evidence / "historical-recovery-status.json").read_bytes())
        self.assertEqual(report["reconstructed"] + report["unverified"], report["cohort_count"])
        self.assertTrue(all(r["legal_applicability"] == "unverified" for r in report["records"]))
        self.assertEqual(report["unverified_with_supporting_evidence"], 7)
        self.assertEqual(sum("supplementary_transition_evidence" in r for r in report["records"]), 2)
        self.assertEqual(sum("commencement_evidence" in r for r in report["records"]), 3)
        self.assertEqual(sum("archived_display_evidence" in r for r in report["records"]), 3)
        self.assertEqual(sum("legacy_egov_evidence" in r for r in report["records"]), 28)
        self.assertEqual(sum("legacy_commencement_evidence" in r for r in report["records"]), 12)
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for name in (*RECOVERIES, "ndl-index-gaps"):
                filename = f"historical-{name}.json"
                if filename != REPLAY.name:
                    (directory / filename).symlink_to((evidence / filename).resolve())
            (directory / LOCAL_ARCHIVE).symlink_to((evidence / LOCAL_ARCHIVE).resolve())
            (directory / LOCAL_ARCHIVED_TEXT).symlink_to((evidence / LOCAL_ARCHIVED_TEXT).resolve())
            (directory / LEGACY_COMPARISONS).symlink_to((evidence / LEGACY_COMPARISONS).resolve())
            (directory / SHARED_LEGACY_COMMENCEMENT).symlink_to((evidence / SHARED_LEGACY_COMMENCEMENT).resolve())
            (directory / LOCAL_TRANSITIONS).symlink_to((evidence / LOCAL_TRANSITIONS).resolve())
            (directory / LOCAL_COMMENCEMENT).symlink_to((evidence / LOCAL_COMMENCEMENT).resolve())
            (directory / LOCAL_DEFINITION).symlink_to((evidence / LOCAL_DEFINITION).resolve())
            changed = load(REPLAY)
            changed["results"].append(changed["results"][0])
            (directory / REPLAY.name).write_bytes(json_bytes(changed))
            with self.assertRaisesRegex(ValueError, "duplicated or unqualified recovery"):
                reconcile(directory)

    def test_independent_fee_table_rejects_changed_reduction(self):
        report = load(FEE_REPORT)
        source, bindings = generate_fees(report)
        self.assertEqual(source, FEE_CERTIFICATES.read_bytes())
        valid, log = check(FEE_CERTIFICATES, bindings, axiom_free=True, namespace=FEE_NAMESPACE)
        self.assertTrue(valid, log)
        report["activity_rates_yen"]["shorterHydrologyPeriod"][1] += 2
        changed, bindings = generate_fees(report)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "ChangedFee.lean"
            path.write_bytes(changed)
            valid, log = check(path, bindings, axiom_free=True, namespace=FEE_NAMESPACE)
        self.assertFalse(valid, log)
        self.assertIn("type mismatch", log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialDigitalProceduresTests(unittest.TestCase):
    def test_title_identity_and_amendment_inventory_are_source_bound(self):
        ndl = load("evidence/historical-ndl-index-gaps.json")
        review = load(REVIEW)
        report = audit(Path("data"), ndl, review, offline=True)
        self.assertEqual(json_bytes(report), json_bytes({k: v for k, v in load(REPLAY).items() if k != "inputs"}))
        self.assertEqual(len(report["results"]), 3)
        self.assertEqual(len(report["articles"]["3"]["original"]), 4)
        self.assertEqual(report["inventory"]["counts"], {"both": 36, "ndl-only": 1})
        self.assertEqual(report["commencement"]["source"]["date"], "2003-02-03")
        self.assertEqual(report["titles"]["amendment"]["statements"][-1][1], report["titles"]["indexed"])
        self.assertEqual(report["legal_applicability"], "unverified")
        observation, = report["publication_observations"]
        self.assertEqual(observation["kind"], "publication-placeholder-discrepancy")
        self.assertEqual(observation["legal_defect"], "unverified")
        self.assertIn("▼▼▼", observation["house"]["cells"][0]["text"])
        self.assertIn("第五十一号", observation["egov"]["cells"][0]["text"])
        for field, key, replacement, error in (
            ("title_amendment", "opening", "CA00004", "does not establish"),
            ("inserted_amendments", "first_inserted", "CA00175", "Insertion does not bind"),
        ):
            altered = deepcopy(review)
            altered[field][key] = replacement
            with self.assertRaisesRegex(ValueError, error):
                audit(Path("data"), ndl, altered, offline=True)
        review["annex_comparisons"][0]["physical_row"] = 2
        with self.assertRaisesRegex(ValueError, "complete three-cell row"):
            audit(Path("data"), ndl, review, offline=True)

    def test_fee_context_has_three_distinct_revisions_and_an_explicit_exclusion(self):
        historical = load(REPLAY)
        report = audit_fees(Path("data"), historical, offline=True)
        self.assertEqual(json_bytes(report), json_bytes({k: v for k, v in load(FEE_REPORT).items()
                                                        if k not in {"historical_sha256", "evaluation"}}))
        first, second = report["sources"]["vessel"]
        self.assertNotEqual(first["xml"]["revision"], second["xml"]["revision"])
        self.assertEqual(first["xml"]["date"], second["xml"]["date"])
        self.assertEqual(report["schedule_exclusion"]["case_level_schedule_coverage"], "unverified")
        historical["results"][0]["citation"]["path"] = historical["results"][0]["citation"]["path"].replace("Column[2]", "Column[1]")
        with self.assertRaisesRegex(ValueError, "reference span differs"):
            audit_fees(Path("data"), historical, offline=True)
