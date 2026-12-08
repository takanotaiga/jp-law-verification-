from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.dependency_scope import candidate_scope, reaches, replacement_pairs, textual_edits
from jplaw.enactments import EnactedLaw
from jplaw.local_government_definition import (
    INAUGURAL, NAMESPACE, bound_document, evaluate, generate, historical_footprint, listed_addresses,
    reviewed_projection,
)
from jplaw.prove import check
from jplaw.source import json_bytes


HISTORY = Path("evidence/local-government-history.json")
REVIEW = Path("research/local-government-definition.json")
REPORT = Path("evidence/local-government-definition.json")
CERTIFICATES = Path("evidence/cases/LocalGovernmentDefinitionCertificates.lean")
OMNI = "0000086262"
UNSTYLED = "0000086288"
COMPANY_AMENDMENT = "0000102829"
TAX_AMENDMENT = "0000113153"
AGENCY_AMENDMENT = "0000106741"
DECENTRALIZATION_AMENDMENT = "0000087012"


def read(path):
    return json.loads(path.read_bytes())


class DefinitionHistoryTests(unittest.TestCase):
    def test_unstyled_paragraphs_require_legal_anchors_in_main_layout(self):
        raw = (
            '<a name="DA00001"></a><p>Outside the main layout.</p>'
            '<div id="mainlayout"><a name="AB00002"></a><p>Navigation.</p>'
            '<a name="DA00003"></a><p>別表第一の改正文。</p></div>'
        ).encode("cp932")
        self.assertEqual(EnactedLaw(raw, expanded_layout=True).paragraphs, [])
        actual = EnactedLaw(raw, expanded_layout=True, unstyled_legal_paragraphs=True)
        self.assertEqual(actual.paragraphs, [("DA00003", "別表第一の改正文。")])

    def test_list_cannot_hide_or_renumber_the_target_law(self):
        rows = [{"text": "一　地方自治法（昭和二十二年法律第六十七号）第二条第九項"},
                {"text": "二　別の法律第三条"}]
        self.assertEqual(listed_addresses(rows)["selector"], "第二条第九項")
        with self.assertRaisesRegex(ValueError, "consecutively"):
            listed_addresses(rows[:1] + [{"text": "三　別の法律第三条"}])
        with self.assertRaisesRegex(ValueError, "conflicting law number"):
            listed_addresses(rows + [{"text": "三　地方自治法第二条"}])

    def test_same_article_number_and_supplementary_range_have_distinct_scope(self):
        rows = [{"anchor": "main", "paragraph": 1, "text": "第五十三条中「旧」を「新」に改める。"},
                {"anchor": "supplement", "paragraph": 2, "text": "附則第五十二条から附則第五十四条までを削る。"}]
        scope, _ = candidate_scope(rows[:1])
        self.assertTrue(reaches(scope, "main", [53]))
        self.assertFalse(reaches(scope, "supplement", [53]))
        scope, _ = candidate_scope(rows[1:])
        self.assertFalse(reaches(scope, "main", [53]))
        self.assertTrue(reaches(scope, "supplement", [53]))
        with self.assertRaisesRegex(ValueError, "Unbounded"):
            candidate_scope([{"anchor": "wide", "paragraph": 1, "text": "附則中「旧」を「新」に改める。"}])

    def test_nested_replacement_requires_unambiguous_source(self):
        pairs, ending = replacement_pairs("「旧」を「新（「定義」を含む。）」に改める。")
        self.assertEqual(ending, "改める。")
        result, edits = textual_edits("左旧右", pairs)
        self.assertEqual(result, "左新（「定義」を含む。）右")
        self.assertEqual(edits[0]["right"], "右")
        with self.assertRaisesRegex(ValueError, "exactly once"):
            textual_edits("旧旧", pairs)
        with self.assertRaisesRegex(ValueError, "Unclosed"):
            replacement_pairs("「旧」を「新（「定義」を含む。）に改める。")

    def test_kernel_rejects_enlarged_scope_wrong_renumbering_and_hidden_global_hit(self):
        report = read(REPORT)
        self.assertEqual(len(report["publications"]), 176)
        self.assertIn("citation-date-text", report["unverified"])
        self.assertEqual(report["introduction"]["enacted_paragraph_number"], 9)
        history, bindings = generate(report)
        self.assertEqual(history, CERTIFICATES.read_bytes())
        valid, log = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        for mutation in ("add-crossing-range", "wrong-insertion-number", "operative-global-token", "missing-publication",
                         "parent-supplement-contact", "parent-issued-clause-changed", "wrong-transitional-text"):
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                changed = deepcopy(report)
                row = next(row for row in changed["publications"] if row["id"] == OMNI)
                if mutation == "add-crossing-range":
                    row["projection"]["ranges"].append([[1, 2], [3]])
                elif mutation == "wrong-insertion-number":
                    changed["introduction"]["enacted_paragraph_number"] = 10
                elif mutation == "operative-global-token":
                    row["projection"]["global"][0]["old"] = "都道府県"
                elif mutation == "missing-publication":
                    changed["publications"] = [r for r in changed["publications"] if r["id"] != INAUGURAL]
                elif mutation == "parent-issued-clause-changed":
                    tax = next(r for r in changed["publications"] if r["id"] == TAX_AMENDMENT)
                    tax["projection"]["dependency"]["commencement"]["effective"] = "2008-03-31"
                elif mutation == "parent-supplement-contact":
                    company = next(r for r in changed["publications"] if r["id"] == COMPANY_AMENDMENT)
                    company["projection"]["dependency"]["parent_scope"]["supplement"]["ranges"].append([[52], [54]])
                else:
                    agency = next(r for r in changed["publications"] if r["id"] == AGENCY_AMENDMENT)
                    agency["projection"]["dependency"]["transitional_annex"]["output"] += "誤。"
                lean, ids = generate(changed)
                target = Path(directory) / "Mutation.lean"
                target.write_bytes(lean)
                valid, log = check(target, ids, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, log)
                self.assertIn("error:", log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialDefinitionHistoryTests(unittest.TestCase):
    def test_all_176_sources_replay_with_exact_evidence(self):
        report = read(REPORT)
        computed = evaluate(Path("data"), read(HISTORY), read(REVIEW), offline=True)
        self.assertEqual(json_bytes(computed), json_bytes({k: v for k, v in report.items() if k != "inputs"}))
        repaired = next(row for row in computed["publications"] if row["id"] == UNSTYLED)
        self.assertEqual(repaired["unstyled_source_paragraphs"][0]["anchor"], "DA00147")
        self.assertEqual(repaired["status"], "encoded-scope-excludes-item")
        decentralized = next(row for row in computed["publications"] if row["id"] == DECENTRALIZATION_AMENDMENT)
        self.assertEqual(decentralized["status"], "encoded-scope-excludes-item")
        self.assertEqual(len(decentralized["projection"]["sections"]), 4)
        self.assertEqual(len(decentralized["retained_supplement"]["editions"]), 4)

    def test_cannot_hide_an_operative_paragraph_in_the_supplement_layout(self):
        review = read(REVIEW)
        review[DECENTRALIZATION_AMENDMENT]["supplement_chain"]["layout_only"].append("DA00028")
        with self.assertRaisesRegex(ValueError, "operative paragraph"):
            evaluate(Path("data"), read(HISTORY), review, offline=True)

    def test_omitting_a_catalogued_house_block_or_changing_reviewed_bytes_fails(self):
        row = next(row for row in read(HISTORY)["amendments"] if row["ndl_id"] == OMNI)
        document, _ = bound_document(Path("data"), row, offline=True)
        review = read(REVIEW)[OMNI]
        omitted = {"regions": review["regions"][:1]}
        with self.assertRaisesRegex(ValueError, "differ from NDL selectors"):
            historical_footprint(document, row, omitted)
        review["regions"][0]["sha256"] = "a" * 64
        with self.assertRaisesRegex(ValueError, "pinned House region differs"):
            historical_footprint(document, row, review)

    def test_anticipatory_child_requires_effective_trigger_and_parent_identity(self):
        entries = {r["ndl_id"]: r for r in read(HISTORY)["amendments"]}
        row = entries[TAX_AMENDMENT]
        document, _ = bound_document(Path("data"), row, offline=True)
        review = read(REVIEW)
        spec = review[TAX_AMENDMENT]["dependency"]
        del spec["on_parent_promulgation"]
        with self.assertRaisesRegex(ValueError, "requires a specific commencement"):
            reviewed_projection(Path("data"), document, row, entries, review, renumbering=None, offline=True)
        spec["parent"] = TAX_AMENDMENT
        with self.assertRaisesRegex(ValueError, "Circular amendment"):
            reviewed_projection(Path("data"), document, row, entries, review, renumbering=None, offline=True)
