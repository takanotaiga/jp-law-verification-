from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.local_government_history import scan
from jplaw.local_government_transition import NAMESPACE, book, direct_amendment, evaluate, generate
from jplaw.prove import check
from jplaw.source import json_bytes


HISTORY = Path("evidence/local-government-history.json")
REVIEW = Path("research/local-government-transition.json")
OUTPUT = Path("evidence/local-government-transition.json")
CERTIFICATES = Path("evidence/cases/LocalGovernmentTransitionCertificates.lean")


def read(path):
    return json.loads(path.read_bytes())


class LocalGovernmentTransitionTests(unittest.TestCase):
    def test_consecutive_amendment_clauses_inherit_the_same_title_as_a_candidate(self):
        statements = [
            ("heading", "（地方自治法の一部改正）"),
            ("first", "第三十六条　地方自治法（昭和二十二年法律第六十七号）の一部を次のように改正する。"),
            ("first-operation", "第七十四条第五項中「以下」を削る。"),
            ("second", "第三十七条　地方自治法の一部を次のように改正する。"),
            ("second-operation", "第二百五十二条の十九第一項第十一号を削る。"),
        ]
        result = scan(statements, "改正", "事例")
        self.assertEqual([b["opening"][0] for b in result["blocks"]], ["first", "second"])
        self.assertEqual(result["blocks"][1]["qualification"], "adjacent-same-target")
        self.assertEqual(result["blocks"][1]["markers"][0]["mentions"], ["第二百五十二条の十九"])
        self.assertEqual(result["effect_on_watched_provisions"], "unverified")
        statements.insert(3, ("other-law", "（別の法律の一部改正）"))
        self.assertEqual(len(scan(statements, "改正", "事例")["blocks"]), 1)

    def test_kernel_rejects_missed_amendment_and_wrong_commencement(self):
        report = read(OUTPUT)
        source, bindings = generate(report)
        self.assertEqual(source, CERTIFICATES.read_bytes())
        valid, log = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        for edit in ("scope", "date", "publication", "division"):
            corrupted = deepcopy(report)
            if edit == "scope":
                corrupted["reviewed_publications"][0]["projection"]["ranges"] = [[[250], [253]]]
            elif edit == "date":
                late = corrupted["selected_deferred_amendment"]
                late["commencement"]["specific_date"] = late["commencement"]["general_date"]
            elif edit == "publication":
                corrupted["reviewed_publications"].pop()
            else:
                corrupted["selected_earlier_reform"]["changed_divisions"].append([[0, 2], [1, 12]])
            generated, expected = generate(corrupted)
            with TemporaryDirectory() as directory:
                target = Path(directory) / "Mutation.lean"
                target.write_bytes(generated)
                valid, log = check(target, expected, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, log)
            self.assertIn("error:", log)

    def test_case_evaluation_separates_scope_markers_and_legal_effect(self):
        report = read(OUTPUT)
        self.assertEqual(report["counts"], {"direct-scope": 18, "indirect-scope": 3, "later-inserted-annex": 1})
        self.assertEqual(sum(report["candidate_evaluation"]["counts"].values()), 26)
        self.assertFalse(report["candidate_evaluation"]["verify_direct_clause_starts"]["missed"])
        self.assertEqual(report["remaining_coverage"]["whole_citation_date_text_recovery"], "unverified")
        deferred = report["selected_deferred_amendment"]
        self.assertEqual(deferred["commencement"]["specific_date"], "2018-04-01")
        self.assertEqual(deferred["commencement"]["general_date"], "2015-01-01")
        self.assertEqual(len(deferred["earlier_editions"]), 5)
        self.assertEqual(len(deferred["commencement_date_editions"]), 2)
        self.assertTrue(all(row["text"] is None for row in deferred["earlier_editions"]))
        reform = report["selected_earlier_reform"]
        self.assertEqual(reform["education_indirect_addresses"], [[252, 21, 2]])
        self.assertEqual(len(reform["inserted_articles"]), 12)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official enactments and e-Gov XML")
class OfficialLocalGovernmentTransitionTests(unittest.TestCase):
    def test_all_pinned_sources_and_deferred_date_replay(self):
        report = read(OUTPUT)
        prior = read(HISTORY)
        audited = evaluate(Path("data"), prior, read(REVIEW), offline=True)
        self.assertEqual(json_bytes(audited), json_bytes({k: v for k, v in report.items() if k != "inputs"}))
        incomplete = read(REVIEW)
        incomplete["direct"].pop("0000138857")
        with self.assertRaisesRegex(ValueError, "full promulgation interval"):
            evaluate(Path("data"), prior, incomplete, offline=True)

    def test_missing_second_clause_and_ambiguous_main_edit_fail_closed(self):
        archive = read(HISTORY)
        record, = [row for row in archive["amendments"] if row["ndl_id"] == "0000139280"]
        document, _ = book(Path("data"), record, offline=True)
        spans = read(REVIEW)["direct"]["0000139280"]
        event = record["record"]["ndl_event"]
        with self.assertRaisesRegex(ValueError, "different|differ from"):
            direct_amendment(document, spans[:1], event)
        loc = document.at("DA00182")
        key, text = document.paragraphs[loc]
        document.paragraphs[loc] = key, text.removesuffix("。") + "、次に本則を改める。"
        with self.assertRaisesRegex(ValueError, "Unsupported amendment scope"):
            direct_amendment(document, spans, event)
