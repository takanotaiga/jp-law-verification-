from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.local_government_commencement import (
    IMMIGRATION, KERNEL_SOURCES, NAMESPACE, census_general, date_status, evaluate, generate,
)
from jplaw.prove import check
from jplaw.source import json_bytes


HISTORY = Path("evidence/local-government-history.json")
TRANSITIONS = Path("evidence/local-government-transition.json")
REVIEW = Path("research/local-government-commencement.json")
REPORT = Path("evidence/local-government-commencement.json")
CERTIFICATES = Path("evidence/cases/LocalGovernmentCommencementCertificates.lean")
MANIFEST = Path("evidence/local-government-commencement-certificates.json")


def read(path):
    return json.loads(path.read_bytes())


class LocalGovernmentCommencementTests(unittest.TestCase):
    def test_tracked_certificate_manifest_follows_imported_lean_sources(self):
        manifest = read(MANIFEST)
        self.assertEqual(manifest["kernel_inputs"], {name: sha256(Path(name).read_bytes()).hexdigest()
                                                     for name in KERNEL_SOURCES})
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(CERTIFICATES.read_bytes()).hexdigest())

    def test_published_and_application_dates_stay_separate(self):
        printed = "この法律は、公布の日から、これを施行し、海上保安庁法施行の日（昭和二十三年五月一日）から、これを適用する。"
        window, application = census_general([printed], "1948-06-03")
        self.assertEqual(window["earliest"], "1948-06-03")
        self.assertIn("昭和二十三年五月一日", application)
        other = "２　昭和二十三年五月一日から適用する。"
        window, application = census_general(["この法律は、公布の日から、これを施行する。", other], "1948-06-03")
        self.assertEqual(window["latest"], "1948-06-03")
        self.assertIsNone(application)

    def test_relative_and_maximum_date_rules_preserve_uncertainty(self):
        cases = [
            ("この法律は、公布の日から起算して一年を経過した日から施行する。", "2015-06-19", "2016-06-19"),
            ("この法律は、公布の日の属する月の翌月の初日（公布の日が月の初日であるときは、その日）から施行する。",
             "2005-11-01", "2005-11-01"),
            ("この法律は、公布の日の属する月の翌月の初日（公布の日が月の初日であるときは、その日）から施行する。",
             "2005-11-07", "2005-12-01"),
        ]
        for clause, publication, expected in cases:
            interval, _ = census_general([clause], publication)
            self.assertEqual((interval["earliest"], interval["latest"]), (expected, expected))
        cap, _ = census_general(["この法律は、平成十四年三月三十一日までの間において政令で定める日から施行する。"], "2000-05-26")
        self.assertEqual(cap["latest"], "2002-03-31")
        self.assertEqual(date_status("2001-06-01", cap), "unresolved")
        unsupported, _ = census_general(["この法律は、公布の日から起算して一月を経過した日から施行する。"], "2013-05-31")
        self.assertIsNone(unsupported)

    def test_source_calendar_covers_all_inventory_records_without_full_recovery(self):
        report = read(REPORT)
        self.assertEqual(report["counts"], {"reviewed_enactments": 10, "reviewed_clauses": 12, "numbered_exceptions_bound": 3})
        self.assertEqual(len(report["calendar_inventory"]["records"]), 475)
        self.assertTrue(all(sum(group.values()) == 475 for group in report["calendar_inventory"]["counts_by_query_date"].values()))
        self.assertEqual(report["whole_citation_date_text_recovery"], "unverified")
        disagreements = {(item["law_number"], item["supplementary_article"], item["query_date"],
                          item["clause_specific"], item["general_date_only"]) for item in report["general_date_counterexamples"]}
        self.assertEqual(disagreements, {
            ("平成21年法律第79号", 42, "2012-01-13", "commenced", "pending"),
            ("平成26年法律第50号", 4, "2015-01-01", "pending", "commenced"),
            ("平成28年法律第21号", 36, "2016-04-01", "commenced", "pending"),
        })
        annex = report["immigration_annex_replay"]
        self.assertEqual((annex["inserted_on"], annex["replaced_on"]), ("2012-01-13", "2012-07-09"))
        self.assertEqual(annex["initial_inserted"], "附則第二十七条第一項の規定により市町村が処理することとされている事務")
        self.assertEqual(len(annex["confirmed_comparisons"]), 4)
        referendum = report["referendum_annex_comparison"]
        self.assertIn("▼▼▼", referendum["printed_title"]["text"])
        self.assertEqual(referendum["official_law_number"], "平成19年法律第51号")
        self.assertEqual(len(referendum["comparisons"]), 4)
        self.assertEqual(referendum["legal_defect"], "unverified")

    def test_kernel_rejects_changed_exception_scope_and_annex_text(self):
        report = read(REPORT)
        source, bindings = generate(report)
        self.assertEqual(source, CERTIFICATES.read_bytes())
        valid, log = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        for change in ("substitute-date", "ambiguous-scope", "wrong-annex"):
            changed = deepcopy(report)
            calendar = next(act for act in changed["calendar"] if act["id"] == IMMIGRATION)
            if change == "substitute-date":
                calendar["schedules"][1]["covered_supplementary"] = [43]
            elif change == "ambiguous-scope":
                conflict = deepcopy(calendar["schedules"][1])
                conflict["index"] = 20
                calendar["schedules"].append(conflict)
            else:
                changed["immigration_annex_replay"]["edit"]["old"] = "附則第二十七条第二項"
            lean, expected = generate(changed)
            with TemporaryDirectory() as directory:
                path = Path(directory) / "Mutation.lean"
                path.write_bytes(lean)
                valid, log = check(path, expected, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, log)
            self.assertIn("error:", log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialLocalGovernmentCommencementTests(unittest.TestCase):
    def test_all_enactments_and_witnesses_replay(self):
        result = evaluate(Path("data"), read(HISTORY), read(TRANSITIONS), read(REVIEW), offline=True)
        self.assertEqual(json_bytes(result), json_bytes({k: v for k, v in read(REPORT).items() if k != "inputs"}))

    def test_binding_a_witness_date_to_the_wrong_exception_fails(self):
        review = read(REVIEW)
        witness = review["enactments"][IMMIGRATION]["date_witnesses"][0]
        witness["bindings"]["4"] = witness["bindings"]["4"].replace("/Item[1]", "/Item[3]")
        with self.assertRaisesRegex(ValueError, "Unreviewed witness date syntax"):
            evaluate(Path("data"), read(HISTORY), read(TRANSITIONS), review, offline=True)
        review = read(REVIEW)
        review["enactments"][IMMIGRATION]["exceptions_reaching_reviewed_clauses"]["4"]["selector"] += "誤"
        with self.assertRaisesRegex(ValueError, "exception selector differs"):
            evaluate(Path("data"), read(HISTORY), read(TRANSITIONS), review, offline=True)
