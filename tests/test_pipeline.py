from copy import deepcopy
from datetime import date
from hashlib import sha256
from http.client import IncompleteRead
from io import BytesIO
from threading import current_thread, main_thread
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

from jplaw.audit import independent
from jplaw.asof_probe import asof_urls, has_asof_archive, probe, read_asof_archive, read_asof_body
from jplaw.cite import LEGACY_GRAMMAR, Edition, Titles, citations, key, legal_address_node, number
from jplaw.crossref_asof import evaluate as evaluate_asof
from jplaw.crossref_asof_audit import address_paths, audit as audit_asof, audit_catalog_dates, audit_census
from jplaw.historical_repeal_refs import evaluate as evaluate_repeal_refs, repeal_date
from jplaw.history_audit import audit as audit_history
from jplaw.history_candidate_proof import generate as generate_candidate_proofs
from jplaw.history_coverage import coverage as history_coverage
from jplaw.history_crossrefs import compare_reports
from jplaw.history_evaluation import evaluation_dates
from jplaw.history_gap_audit import NAMESPACE as GAP_NAMESPACE, generate as generate_gap_proofs, observe as observe_gap
from jplaw.history_lookup import date_candidates
from jplaw.history_target_refresh import refresh, subset as select_target_citations, verify_source_spans
from jplaw.history_text import (acquire, acquire_batch, acquisition_order, citation_priority, law_coverage_order, manifest_checksums, read_history_body,
                                retrieve_entries, unresolved_coverage)
from jplaw.history_unqualified_items import TABLE_NODES, inspect_address, numbered_table_rows, prefetch_dates
from jplaw.history_unqualified_proof import NAMESPACE as ITEM_NAMESPACE, generate as generate_item_proofs
from jplaw.index import parse
from jplaw.model_binding import verify, verify_file
from jplaw.ndl_history import announcement_date, law_number_key
from jplaw.prove import check
from jplaw.semantic import signals
from jplaw.source import api_law, digest, fetch, manifest, write_atomic
from jplaw.transition_refs import amendment_key


class AcquisitionTests(unittest.TestCase):
    def test_missing_revision_ledger_lists_partition_and_binds_failure_reason(self):
        law = "129AC0000000089"
        revisions = [f"{law}_{day}_504AC0000000102" for day in
                     ("20221216", "20230401", "20240401", "20250401")]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            database = root / "index.db"
            with sqlite3.connect(database) as db:
                db.execute("CREATE TABLE inventory (law TEXT PRIMARY KEY)")
                db.execute("INSERT INTO inventory VALUES (?)", (law,))
                db.execute("CREATE TABLE revision (id TEXT PRIMARY KEY)")
                db.execute("INSERT INTO revision VALUES (?)", (revisions[0],))
            cache = root / "api/historical-text"
            write_atomic(cache / f"{revisions[1]}.xml", b"<Law/>")
            write_atomic(cache / "batch-failures.json", json.dumps({revisions[2]: {"error": "HTTP 404"}}).encode())
            manifest = json.dumps({"law_info": {"law_id": law}, "revisions": [
                {"law_revision_id": revision, "current_revision_status": "PreviousEnforced"}
                for revision in revisions
            ]}).encode()
            write_atomic(root / "api/history" / f"{law}.json", manifest)
            ledger = BytesIO()
            result = history_coverage(root, database, ledger)
        self.assertEqual(result["counts"], {"indexed": 1, "archived": 1, "acquisition-failed": 1, "not-acquired": 1})
        self.assertEqual(result["missing_body_ledger"], {"records": 2, "sha256": sha256(ledger.getvalue()).hexdigest()})
        failed, queued = map(json.loads, ledger.getvalue().splitlines())
        self.assertEqual((failed["revision"], failed["last_error"]), (revisions[2], "HTTP 404"))
        self.assertEqual((queued["revision"], queued["history_sha256"]), (revisions[3], sha256(manifest).hexdigest()))
        self.assertNotIn("last_error", queued)

    def test_batch_reuses_cached_bodies_and_resumes_a_prepared_receipt(self):
        law = "129AC0000000089"
        revisions = [f"{law}_{day}_504AC0000000102" for day in ("20221216", "20230401", "20240401")]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cache = root / "api/historical-text"
            pending = cache / ".pending-batch.json"
            database = root / "index.db"
            output = root / "receipt.json"
            with sqlite3.connect(database) as db:
                db.execute("CREATE TABLE revision (id TEXT PRIMARY KEY)")
                db.execute("CREATE TABLE inventory (law TEXT PRIMARY KEY)")
                db.execute("INSERT INTO inventory VALUES (?)", (law,))
            catalog = root / "api/history" / f"{law}.json"
            write_atomic(catalog, json.dumps({"law_info": {"law_id": law}, "revisions": [
                {"law_revision_id": revision} for revision in revisions
            ]}).encode())
            downloaded = []

            def download(url, path, validate, *, on_invalid):
                revision = url.rsplit("/", 1)[-1].split("?", 1)[0]
                downloaded.append(revision)
                if downloaded == revisions[:2]:
                    raise KeyboardInterrupt
                path.write_text(f"<response><revision_info><law_revision_id>{revision}</law_revision_id>"
                                "</revision_info><law_full_text><Law><LawBody/></Law></law_full_text></response>")
                validate(path)

            def interrupt_publication(path, raw):
                if path == output:
                    raise KeyboardInterrupt
                write_atomic(path, raw)

            with patch("jplaw.history_text.fetch", side_effect=download):
                with self.assertRaises(KeyboardInterrupt):
                    acquire_batch(root, database, 1, 2, False, output=output)
                self.assertTrue(read_history_body(root, revisions[0]))
                self.assertFalse(output.exists())
                self.assertNotIn("results", json.loads(pending.read_bytes()))
                with self.assertRaisesRegex(ValueError, "Resume the pending batch"):
                    acquire_batch(root, database, 1, 2, False, output=root / "other-receipt.json")
                with patch("jplaw.history_text.write_atomic", side_effect=interrupt_publication):
                    with self.assertRaises(KeyboardInterrupt):
                        acquire_batch(root, database, 1, 1, False, output=output)
                self.assertEqual(downloaded, [revisions[0], revisions[1], revisions[1]])

            prepared = json.loads(pending.read_bytes())["results"]
            with patch("jplaw.history_text.retrieve_entries", side_effect=AssertionError("Already prepared")):
                result = acquire_batch(root, database, 1, 1, False, output=output)
            self.assertEqual(result, prepared)
            self.assertEqual(json.loads(output.read_bytes()), prepared)
            self.assertEqual([row["revision"] for row in result], revisions[:2])
            self.assertFalse(pending.exists())
            self.assertIsNone(read_history_body(root, revisions[2]))

    def test_offline_asof_probe_never_fetches_a_missing_response(self):
        with tempfile.TemporaryDirectory() as folder, patch("jplaw.asof_probe.fetch") as fetch_response:
            with self.assertRaisesRegex(ValueError, "No archived response"):
                probe(Path(folder), "129AC0000000089", [date(2023, 4, 1)], [("1", "", "")], offline=True)
            fetch_response.assert_not_called()

    def test_chunk_interruption_retries_without_publishing_partial_body(self):
        class Response(BytesIO):
            headers = {}

        class IncompleteResponse(Response):
            def read(self, size=-1):
                chunk = super().read(size)
                if not chunk:
                    raise IncompleteRead(b"")
                return chunk

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "body.xml"
            with patch("jplaw.source.urlopen",
                       side_effect=[IncompleteResponse(b"partial"), Response(b"complete")]) as requests:
                with patch("jplaw.source.time.sleep"):
                    fetch("https://laws.e-gov.go.jp/", path)
            self.assertEqual(requests.call_count, 2)
            self.assertEqual(path.read_bytes(), b"complete")
            self.assertEqual(list(Path(folder).iterdir()), [path])

    def test_replay_refuses_to_publish_a_body_with_a_different_hash(self):
        class Response(BytesIO):
            headers = {}

        law = "129AC0000000089"
        revision = f"{law}_20221216_504AC0000000102"
        raw = (f'<response><revision_info><law_revision_id>{revision}</law_revision_id></revision_info>'
               '<law_full_text><Law><LawBody/></Law></law_full_text></response>').encode()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            database = root / "test.db"
            with sqlite3.connect(database) as db:
                db.execute("CREATE TABLE revision (id TEXT PRIMARY KEY)")
                db.execute("INSERT INTO revision VALUES (?)", (revision,))
            catalog = root / "api" / "history" / f"{law}.json"
            catalog.parent.mkdir(parents=True)
            catalog.write_text(json.dumps({"law_info": {"law_id": law},
                                           "revisions": [{"law_revision_id": revision}]}))
            with patch("jplaw.source.urlopen", side_effect=lambda *args, **kwargs: Response(raw)):
                with patch("jplaw.source.time.sleep"):
                    rejected, = acquire(root, database, [law], 1, True, replay={revision: "0" * 64})
                self.assertIn("Acquisition hash mismatch", rejected["error"])
                self.assertIsNone(read_history_body(root, revision))
                checksum = sha256(raw).hexdigest()
                replayed, = acquire(root, database, [law], 1, True, replay={revision: checksum})
            self.assertEqual(replayed["sha256"], checksum)
            self.assertEqual(read_history_body(root, revision)[1], raw)

    def test_records_invalid_response_shape_and_preserves_the_valid_revision(self):
        class HtmlResponse(BytesIO):
            status = 200
            headers = {"Content-Type": "text/html; charset=utf-8"}

        class XmlResponse(BytesIO):
            status = 200
            headers = {"Content-Type": "application/xml"}

        revision = "129AC0000000089_20221216_504AC0000000102"
        error_page = b"<!doctype html><html><title>Service unavailable</title></html>"
        raw = (f'<response><revision_info><law_revision_id>{revision}</law_revision_id></revision_info>'
               '<law_full_text><Law><LawBody/></Law></law_full_text></response>').encode()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch("jplaw.source.urlopen", side_effect=[HtmlResponse(error_page), XmlResponse(raw)]):
                with patch("jplaw.source.time.sleep"):
                    receipt, = retrieve_entries(root, [(revision, "history-hash")], 1, True)
            self.assertEqual(read_history_body(root, revision)[1], raw)
            self.assertEqual(receipt["rejected_responses"], [{
                "attempt": 1, "status": 200, "media_type": "text/html", "shape": "html-doctype",
                "bytes": len(error_page), "sha256": sha256(error_page).hexdigest(), "validation_error": "DTD in API XML",
            }])
            self.assertEqual(len(list((root / "api/historical-text").iterdir())), 1)

    def test_asof_html_recovery_retains_the_actual_url_and_rejects_changed_origin(self):
        class HtmlResponse(BytesIO):
            status = 200
            headers = {"Content-Type": "text/html"}

        class XmlResponse(BytesIO):
            status = 200
            headers = {"Content-Type": "application/xml"}

        law, day = "129AC0000000089", date(2018, 4, 1)
        revision = f"{law}_20180401_429AC0000000044"
        raw = (f'<response><law_info><law_id>{law}</law_id></law_info>'
               f'<revision_info><law_revision_id>{revision}</law_revision_id></revision_info>'
               '<law_full_text><Law><LawBody/></Law></law_full_text></response>').encode()
        canonical, alternate = asof_urls(law, day)
        requested = []

        def urlopen(request, **_kwargs):
            requested.append(request.full_url)
            if request.full_url == canonical:
                return HtmlResponse(b"<!doctype html><html><title>Retry</title></html>")
            self.assertEqual(request.full_url, alternate)
            return XmlResponse(raw)

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch("jplaw.source.urlopen", side_effect=urlopen), patch("jplaw.source.time.sleep"):
                self.assertEqual(read_asof_body(root, law, day), (raw, revision, alternate))
            self.assertEqual(requested, [canonical] * 4 + [alternate])
            path = root / "api/asof-text" / law / f"{day}.xml"
            rejected = json.loads(path.with_suffix(".rejected.json").read_bytes())
            self.assertEqual(rejected["url"], canonical)
            self.assertEqual(len(rejected["attempts"]), 4)
            self.assertEqual(read_asof_body(root, law, day, offline=True), (raw, revision, alternate))
            path.write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "origin does not match"):
                read_asof_body(root, law, day, offline=True)


class HistoricalEditionTests(unittest.TestCase):
    def test_asof_prefetch_retries_validation_failures_in_series(self):
        law = "129AC0000000089"
        older, valid, recovered, invalid, failed = [(law, date(year, 4, 1)) for year in range(2016, 2021)]
        attempts = {}

        def retrieve(_root, *group):
            serial = current_thread() is main_thread()
            attempts.setdefault(group, []).append(serial)
            if group == recovered and not serial:
                raise ValueError("Unexpected law identity in API response")
            if group == invalid:
                raise ET.ParseError("invalid XML")
            if group == failed:
                raise OSError("terminal response")

        with tempfile.TemporaryDirectory() as folder:
            with patch("jplaw.history_unqualified_items.read_asof_body", side_effect=retrieve):
                failures = prefetch_dates(Path(folder), [older, valid, recovered, invalid, failed], 3)
        self.assertEqual(failures, {invalid: "invalid XML", failed: "terminal response"})
        self.assertEqual(attempts, {valid: [False], recovered: [False, True], invalid: [False, True], failed: [False]})

    def test_acquisition_order_avoids_redundant_candidates(self):
        def target(revision, status="body-unavailable"):
            return {"revision": revision, "status": status}
        report = {"references": [
            {"targets": [target("a"), target("b")]},
            {"targets": [target("a"), target("b")]},
            {"targets": [target("c")]},
            {"targets": [target("d"), target("local", "address-present")]},
        ]}
        frequencies = {"a": 2, "b": 2, "c": 1, "d": 1}
        coverage = unresolved_coverage(report)
        self.assertEqual(acquisition_order(frequencies, frequencies, None, 2), ["a", "b"])
        self.assertEqual(acquisition_order(frequencies, frequencies, coverage, 2), ["a", "c"])

    def test_law_coverage_order_does_not_begin_at_the_same_law_each_batch(self):
        pending = ["A_20180101_X", "A_20190101_X", "B_20200101_X", "B_20210101_X", "C_20190101_X"]
        attempted = {"A_20170101_X", "B_20170101_X", "C_20170101_X"}
        first = law_coverage_order(pending, attempted, 2)
        self.assertEqual(first, ["A_20180101_X", "B_20200101_X"])
        replay = law_coverage_order(set(pending) - set(first), attempted | set(first), 3)
        self.assertEqual(replay, ["C_20190101_X", "A_20190101_X", "B_20210101_X"])

    def test_target_refresh_subset_uses_exclusive_date_floor(self):
        targets = [{"status": "body-unavailable"}]
        prior = {"asof": "2017-03-31", "targets": targets}
        boundary = {"asof": "2017-04-01", "targets": targets}
        missing = {"asof": None, "targets": []}
        result = select_target_citations({"references": [prior, boundary, missing]}, date(2017, 4, 1))
        self.assertEqual(result["references"], [prior])
        self.assertEqual(result["edition_results"], {"body-unavailable": 1})

    def test_single_edition_evaluation_preserves_api_disagreement(self):
        civil = "129AC0000000089"
        ref = {"law_candidates": [civil], "asof": "2023-04-01",
               "revision": "src", "source_sha256": "src-hash", "path": "src-path",
               "span": [0, 1], "quote": "一", "address": ["1", "", ""]}
        single = {**ref, "targets": [{"revision": "local", "status": "body-unavailable"}]}
        tied = {**ref, "targets": [{"revision": "local", "status": "body-unavailable"},
                                    {"revision": "official", "status": "address-present"}]}
        response = {"revision": "official", "sha256": "digest", "url": "url",
                    "main_provision": "main",
                    "addresses": [{"article": "1", "paragraph": "", "paths": ["path"]}]}
        with patch("jplaw.crossref_asof.probe", return_value=[response]):
            report = evaluate_asof(Path("data"), {"references": [single, tied]}, 1, 1, "single")
        self.assertEqual(report["citations_checked"], 1)
        self.assertEqual(report["edition_in_catalog"], 0)
        self.assertEqual(report["address_statuses"], {"address-present": 1})

    def test_all_groups_audit_requires_exact_citations_and_candidate_membership(self):
        law = "129AC0000000089"
        other_law = "334AC0000000121"
        ref = {"law_candidates": [law], "asof": "2023-04-01", "revision": "source",
               "source_sha256": "digest", "path": "/source/one", "span": [0, 1],
               "quote": "一", "address": ["1", "", ""],
               "targets": [{"revision": "official", "status": "address-present",
                            "source_sha256": "target-digest", "paths": ["/target"]}]}
        tied = {**ref, "path": "/source/two", "targets": [*ref["targets"],
                {"revision": "other", "status": "body-unavailable"}]}
        before_floor = {**ref, "path": "/source/three", "asof": "2017-03-31"}
        inaccessible = {**ref, "path": "/source/four", "law_candidates": [other_law]}
        baseline = {"references": [ref, tied, before_floor, inaccessible]}
        response = {"revision": "official", "sha256": "target-digest", "url": "url",
                    "main_provision": "main", "addresses": [{"article": "1", "paragraph": "", "paths": ["/target"]}]}
        def response_for(root, requested_law, days, addresses, *, offline=False):
            if requested_law == other_law:
                raise OSError("Unavailable")
            return [response]

        with patch("jplaw.crossref_asof.probe", side_effect=response_for):
            report = evaluate_asof(Path("data"), baseline, None, 1, "any")
        report["edition_count"] = "any"
        totals = audit_census(report, baseline)
        self.assertEqual(report["citations_before_api_date_floor"], 1)
        self.assertEqual(totals["eligible_citations"], 3)
        self.assertEqual(totals["candidate_body_hash_matches"], 2)
        self.assertEqual(totals["citations_in_failed_groups"], 1)

        altered = deepcopy(report)
        altered["observations"][0]["results"][0]["catalog_match"] = False
        with self.assertRaisesRegex(ValueError, "candidate match differs"):
            audit_census(altered, baseline)
        altered = deepcopy(report)
        altered["observations"][0]["results"].pop()
        with self.assertRaisesRegex(ValueError, "Missing citations"):
            audit_census(altered, baseline)
        altered = deepcopy(report)
        altered["observations"][0]["results"][0]["paths"] = ["/wrong-target"]
        with self.assertRaisesRegex(ValueError, "Target paths differ for identical XML"):
            audit_census(altered, baseline)

    def test_asof_audit_excludes_hidden_and_table_local_addresses(self):
        main = "/Law[1]/LawBody[1]/MainProvision[1]"
        article = main + "/Article[1]"
        paragraph = article + "/Paragraph[1]"
        table_paragraph = paragraph + "/TableStruct[1]/Table[1]/TableRow[1]/TableColumn[1]/Paragraph[1]"
        nodes = {
            article: ("Article", "4", 0, 0, 0),
            paragraph: ("Paragraph", "1", 0, 0, 0),
            table_paragraph: ("Paragraph", "1", 0, 0, 0),
            article + "/Paragraph[2]": ("Paragraph", "1", 0, 1, 0),
        }
        self.assertEqual(address_paths(nodes, ["4", "1", ""]), [paragraph])

    def test_paired_comparison_requires_same_citations_and_candidates(self):
        citation = {"revision": "source", "source_sha256": "digest", "path": "path",
                    "span": [0, 1], "quote": "一", "address": ["1", "", ""],
                    "asof": "2023-04-01", "law_candidates": ["129AC0000000089"],
                    "status": "edition-candidates", "legal_applicability": "unverified"}
        def report(status, revision="candidate"):
            targets = [{"revision": revision, "status": status}]
            return {"references": [{**citation, "targets": targets}], "edition_results": {status: 1}}
        before = report("body-unavailable")
        after = report("address-present")
        summary = compare_reports(before, after)
        self.assertEqual(summary["citations_newly_present_in_at_least_one_candidate"], 1)
        self.assertEqual(summary["changed_pairs"], {"body-unavailable -> address-present": 1})
        with self.assertRaisesRegex(ValueError, "Edition candidates changed"):
            compare_reports(before, report("address-present", "other-edition"))
        duplicate = deepcopy(after)
        duplicate["references"][0]["targets"] *= 2
        with self.assertRaisesRegex(ValueError, "Edition candidates changed"):
            compare_reports(before, duplicate)
        changed = deepcopy(after)
        changed["references"][0]["address"] = ["2", "", ""]
        with self.assertRaisesRegex(ValueError, "Citation context changed \\(address\\)"):
            compare_reports(before, changed)

    def test_refresh_parses_shared_target_once_even_after_many_other_editions(self):
        revision = "129AC0000000089_20221216_504AC0000000102"
        path = Path("edition.xml")
        raw = (f'<response><revision_info><law_revision_id>{revision}</law_revision_id></revision_info>'
               '<law_full_text><Law><LawBody><MainProvision><Article Num="1"/></MainProvision>'
               '</LawBody></Law></law_full_text></response>').encode()
        def citation(candidate, article="1"):
            return {"address": [article, "", ""],
                    "targets": [{"revision": candidate, "status": "body-unavailable"}]}
        prior = {"references": [citation(revision)] + [citation(f"missing-{i}") for i in range(40)]
                 + [citation(revision), citation(revision, "2")]}
        original = deepcopy(prior)
        witnesses = {}
        with patch("jplaw.history_target_refresh.read_history_body",
                   side_effect=lambda root, candidate: (path, raw) if candidate == revision else None):
            with patch("jplaw.history_target_refresh.independent", wraps=independent) as audit:
                result = refresh(Path("data"), prior, witness_nodes=witnesses)
        self.assertEqual(audit.call_count, 1)
        self.assertEqual(prior, original)
        self.assertEqual(result["edition_results"],
                         {"address-present": 2, "address-absent": 1, "body-unavailable": 40})

        self.assertEqual(result["references"][0], result["references"][-2])
        self.assertEqual(witnesses, {(revision, ("1", "", "")): {
            "/Law[1]/LawBody[1]/MainProvision[1]/Article[1]": ("Article", "1", 0, 0, 0)
        }})

        with patch("jplaw.history_target_refresh.read_history_body", return_value=(path, raw)) as read:
            self.assertEqual(refresh(Path("data"), prior, {}), {
                "references": original["references"], "edition_results": {"body-unavailable": 43}})
            read.assert_not_called()
            with self.assertRaisesRegex(ValueError, "Acquisition hash mismatch"):
                refresh(Path("data"), prior, {revision: "0" * 64})
            result = refresh(Path("data"), prior, {revision: sha256(raw).hexdigest()})
        self.assertEqual(result["edition_results"],
                         {"address-present": 2, "address-absent": 1, "body-unavailable": 40})

    def test_refresh_source_audit_rejects_a_shifted_span(self):
        raw = ('<Law><LawBody><MainProvision><Article Num="1"><Paragraph Num="1">'
               '<ParagraphSentence><Sentence>第一条及び第二条</Sentence></ParagraphSentence>'
               '</Paragraph></Article></MainProvision></LawBody></Law>').encode()
        path, = independent(raw)[2]
        citation = {"revision": "source", "path": path, "source_sha256": sha256(raw).hexdigest(),
                    "span": [0, 3], "quote": "第一条"}
        with patch("jplaw.history_target_refresh.read_history_body", return_value=(Path("source.xml"), raw)):
            self.assertEqual(verify_source_spans(Path("data"), [citation]), {"revisions": 1, "spans": 1})
            with self.assertRaisesRegex(ValueError, "Citation source span differs"):
                verify_source_spans(Path("data"), [{**citation, "span": [1, 4]}])

    def test_priority_counts_each_missing_candidate_once_per_citation(self):
        missing = {"revision": "129AC0000000089_20221216_504AC0000000102",
                   "status": "body-unavailable"}
        present = {"revision": "129AC0000000089_20230401_503AC0000000061",
                   "status": "address-present"}
        report = {"references": [{"targets": [missing, missing, present]},
                                 {"targets": [missing]}]}
        self.assertEqual(citation_priority(report), {missing["revision"]: 2})

    def test_evaluation_samples_dates_and_prior_days(self):
        history = [
            {"amendment_enforcement_date": day, "current_revision_status": status}
            for day, status in (
                ("2020-04-01", "PreviousEnforced"),
                ("2021-04-01", "PreviousEnforced"),
                ("2021-04-01", "PreviousEnforced"),
                ("2022-04-01", "CurrentEnforced"),
                ("2023-04-01", "UnEnforced"),
                ("2025-04-01", "CurrentEnforced"),
            )
        ]
        self.assertEqual(
            evaluation_dates(history, 2, date(2024, 1, 1)),
            [date(2020, 4, 1), date(2022, 3, 31), date(2022, 4, 1)],
        )

    def test_amendment_number_matches_legacy_xml_spelling(self):
        self.assertEqual(amendment_key("令和三年四月二八日法律第二四号"),
                         amendment_key("令和三年法律第二十四号"))
        self.assertNotEqual(amendment_key("令和三年法律第二十四号"),
                            amendment_key("平成三年法律第二十四号"))

    def test_same_day_editions_are_retained_and_future_editions_excluded(self):
        revisions = [
            {"law_revision_id": revision, "amendment_enforcement_date": day,
             "current_revision_status": status}
            for revision, day, status in (
                ("first", "2020-04-01", "PreviousEnforced"),
                ("same-day", "2020-04-01", "PreviousEnforced"),
                ("earlier", "2019-04-01", "PreviousEnforced"),
                ("later", "2021-04-01", "CurrentEnforced"),
                ("scheduled", "2020-04-01", "UnEnforced"),
                ("unknown", None, "PreviousEnforced"),
            )
        ]
        result = date_candidates(revisions, date(2020, 4, 1))
        self.assertEqual(result["latest_dated_candidates"], ["first", "same-day"])
        self.assertEqual(result["excluded_or_unranked"], ["scheduled", "unknown"])
        self.assertEqual(result["legal_applicability"], "unverified")


class GrammarTests(unittest.TestCase):
    def test_ndl_announcement_preserves_ordinance_identity_and_bounds_era_conversion(self):
        self.assertEqual(law_number_key("（明治26年9月20日大蔵省令第19号）"), "明治26年大蔵省令第19号")
        self.assertEqual(law_number_key("平成元年法律第九十一号"), "平成1年法律第91号")
        self.assertEqual(announcement_date("大正11年2月1日大蔵省令第6号"), "1922-02-01")
        self.assertIsNone(announcement_date("大正11年大蔵省令第6号"))
        self.assertIsNone(announcement_date("明治5年12月1日太政官布告第1号"))
        event = {"promulgated": None, "note": "大正11年3月1日司法省令第2号", "related_ndl_id": "one"}
        self.assertEqual(repeal_date(event), "1922-03-01")
        with self.assertRaisesRegex(ValueError, "Conflicting repeal announcement dates"):
            repeal_date({**event, "promulgated": "1922-02-01"})

    def test_numbered_table_rows_require_contiguous_top_level_and_ordered_kana(self):
        labels = [(f"/TableRow[{index}]/TableColumn[1]/Sentence[1]", text) for index, text in enumerate(
            ["一　最初の号", "二　次に掲げるもの", "イ　イの部分", "ロ　ロの部分", "三　最後の号"], 1)]
        found = numbered_table_rows(labels)
        self.assertEqual([row["number"] for row in found], [1, 2, 3])
        self.assertEqual(found[-1]["path"], "/TableRow[5]")
        for index, mutation in ((0, "本文に一　数字"), (2, "ロ　順序が違う"), (4, "四　欠番")):
            with self.subTest(mutation=mutation):
                altered = list(labels)
                altered[index] = labels[index][0], mutation
                self.assertEqual(numbered_table_rows(altered), [])

    def test_numerals(self):
        self.assertEqual(number("百二十六"), "126")
        self.assertEqual(number("二万三千五"), "23005")
        self.assertEqual(key("１４", "の二ノ三"), "14_2_3")

    def test_explicit_number_and_local_context(self):
        text = "会社法（平成十七年法律第八十六号）第二十三条第二項及び第三項。"
        found = list(citations(text, Titles(["会社法"])))
        self.assertEqual(len(found), 2)
        self.assertEqual((found[0].article, found[0].paragraph), ("23", "2"))
        self.assertEqual(found[0].law, "平成十七年法律第八十六号")
        self.assertTrue(found[1].inherited)
        for item in found:
            self.assertEqual(text[item.start:item.end], item.quote)

    def test_architect_grades_do_not_extend_the_article_number(self):
        evidence = json.loads(Path("evidence/architect-grade-citation-boundary.json").read_bytes())
        titles = Titles(["建築士法"])
        historical = evidence["historical_case"]
        source = historical["source"]["source_text"]
        old = next(citations(source, titles, grammar=LEGACY_GRAMMAR))
        current = next(citations(source, titles))
        self.assertEqual((old.article, old.quote), ("12_1", "昭和二十五年法律第二百二号）第十二条の一"))
        self.assertEqual((current.article, current.quote), ("12", "昭和二十五年法律第二百二号）第十二条"))
        self.assertEqual(source[current.start:current.end], current.quote)
        for grade in ("一級", "二級"):
            text = f"建築士法第八条の二の{grade}建築士"
            item = next(citations(text, titles))
            self.assertEqual((item.article, item.quote), ("8_2", "建築士法第八条の二"))
            self.assertEqual(text[item.end:], f"の{grade}建築士")
        for row in evidence["current"]["authenticated_controls"]:
            text = row["source_text"]
            self.assertEqual(list(citations(text, titles)), list(citations(text, titles, grammar=LEGACY_GRAMMAR)))

    def test_overlap_does_not_duplicate_start(self):
        items = list(citations("第十条第一項第十二号の規定及び第二条", Titles(["第一項第十二号の規定及び"])))
        self.assertEqual(len({i.start for i in items}), len(items))
        self.assertTrue(all(a.end <= b.start for a, b in zip(items, items[1:])))

    def test_references_after_external_citation_are_quarantined(self):
        items = list(citations("民法第六条の規定にかかわらず、第七条を準用する。", Titles(["民法"])))
        self.assertEqual(items[0].law, "民法")
        self.assertTrue(items[1].inherited)

    def test_old_numeral_and_generic_authority(self):
        items = list(citations("法第二条ノ二の規定", Titles([])))
        self.assertEqual(items[0].article, "2_2")
        self.assertTrue(items[0].inherited)

    def test_decimal_regression_from_marine_equipment_rules(self):
        self.assertNotIn("numeric-interval", signals("一・五時間以上三時間未満"))
        self.assertNotIn("numeric-interval", signals("一・五個以上三個未満"))
        self.assertEqual(signals("三人以上五人未満")["numeric-interval"][0][3:], [3, 4])

    def test_nested_table_numbering_has_its_own_namespace(self):
        scope = "/Law[1]/LawBody[1]/MainProvision[1]"
        item = "/Chapter[3]/Article[2]/Paragraph[1]/Item[2]"
        table_item = "/Chapter[3]/Article[2]/Paragraph[1]/TableStruct[1]/Table[1]/TableRow[1]/TableColumn[2]/Paragraph[1]/Item[2]"
        self.assertTrue(legal_address_node(scope + item, scope, "Item"))
        self.assertFalse(legal_address_node(scope + table_item, scope, "Item"))

    def test_dtd_rejected_by_both_parsers(self):
        raw = b'<!DOCTYPE Law [<!ENTITY e "untrusted">]><Law><LawBody>&e;</LawBody></Law>'
        with self.assertRaises(ValueError):
            independent(raw)
        with self.assertRaises(ValueError):
            parse(raw, "321CONSTITUTION_19470503_000000000000000", "bulk", "fixture", {})


@unittest.skipUnless(shutil.which("lean") and Path(".lake/build/lib/lean/JPVerify/Core.olean").exists(),
                     "Build Lean and activate the pinned toolchain")
class ProofTests(unittest.TestCase):
    def test_historical_report_certificates_replay(self):
        suites = [
            ("historical-crossrefs-certificates.json", "HistoricalCitationTargets.lean", None),
            ("historical-single-candidate-certificates.json", "HistoricalSingleCandidateTargets.lean", None),
            ("history-128-candidate-certificates.json", "HistoricalCandidateTargets.lean", "HistoricalCitation.lean"),
            ("history-backlog-certificates.json", "HistoricalBacklogTargets.lean", "HistoricalCitation.lean"),
            ("history-128-asof-recovered-certificates.json", "HistoricalAsOfRecoveredTargets.lean", "HistoricalCitation.lean"),
            ("historical-unqualified-items-certificates.json", "HistoricalUnqualifiedItems.lean", "HistoricalItem.lean"),
            ("historical-egov-edition-gaps-certificates.json", "HistoricalEditionGaps.lean", "HistoricalAvailability.lean"),
        ]
        for metadata, filename, predicate in suites:
            with self.subTest(filename=filename):
                manifest = json.loads((Path("evidence") / metadata).read_bytes())
                source = Path("evidence/cases") / filename
                self.assertEqual(digest(source), manifest["certificate_sha256"])
                self.assertEqual(len(manifest["bindings"]), manifest["certificates"])
                if predicate:
                    self.assertEqual(digest(Path("JPVerify") / predicate), manifest["predicate_sha256"])
                success, output = check(source, manifest["bindings"], axiom_free=bool(predicate),
                                        namespace=manifest.get("namespace"))
                self.assertTrue(success, output)

    def test_historical_gap_proof_rejects_a_matching_date_or_nonempty_endpoint(self):
        report = json.loads(Path("evidence/historical-egov-edition-gaps.json").read_bytes())
        group = report["groups"][0]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "InvalidGap.lean"
            for field, value in (("catalog_dates", [group["date"]]), ("filtered_revisions", ["available-edition"])):
                with self.subTest(field=field):
                    changed = {**group, field: value}
                    source, bindings = generate_gap_proofs({**report, "groups": [changed]})
                    path.write_bytes(source)
                    success, output = check(path, bindings, axiom_free=True, namespace=GAP_NAMESPACE)
                    self.assertFalse(success, output)
                    self.assertIn("error:", output)

    def test_unqualified_item_proofs_reject_hidden_paragraph_and_wrong_table_row(self):
        report = json.loads(Path("evidence/historical-unqualified-items.json").read_bytes())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "BadItem.lean"
            cases = (("xml-item-present", "hidden"), ("numbered-table-row", "article"), ("numbered-table-row", "item"))
            for status, change in cases:
                with self.subTest(status=status, change=change):
                    record = deepcopy(next(ref for ref in report["references"] if ref["status"] == status))
                    if change == "hidden":
                        record["paragraphs"][0]["flags"][1] = True
                    elif change == "article":
                        record["source"]["address"][0] = "6"
                    else:
                        record["source"]["address"][2] = "5"
                    source, bindings = generate_item_proofs({**report, "references": [record]})
                    path.write_bytes(source)
                    success, output = check(path, bindings, axiom_free=True, namespace=ITEM_NAMESPACE)
                    self.assertFalse(success)
                    self.assertIn("type mismatch", output.lower())

    def test_historical_target_certificate_rejects_wrong_witness(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "BadTarget.lean"
            ident = "c" * 64
            for witness in ('⟨"other", ["4"], false, false, false⟩',
                            '⟨"rev", ["5"], false, false, false⟩',
                            '⟨"rev", ["4"], false, true, false⟩'):
                for proof, error, axiom_free in (("by decide", "is false", False),
                                                 ("⟨List.Mem.head _, rfl, rfl, rfl, rfl⟩", "type mismatch", True)):
                    with self.subTest(witness=witness, proof=proof):
                        body = ("import JPVerify.HistoricalCitation\n"
                                "open JPVerify.HistoricalCitation\n"
                                f'theorem cert_{ident} : VerifiedTarget ["rev"] ["4"] {witness} := {proof}\n'
                                f"#print axioms cert_{ident}\n")
                        path.write_text(body)
                        success, output = check(path, [ident], axiom_free=axiom_free)
                        self.assertFalse(success)
                        self.assertIn(error, output.lower())

    def test_mutations_fail_kernel_replay(self):
        cert = "e" * 64
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "Mutation.lean"
            header = "import JPVerify.Core\nopen JPVerify\n"
            tail = f"\n#print axioms cert_{cert}\n"
            conditions = [
                ("descending [12, 2] [11, 7]", True),
                ("descending [11, 2] [12, 7]", False),
                ('duplicateAddress ["a"] ["a"] "path1" "path2"', True),
                ('duplicateAddress ["a"] ["a"] "path1" "path1"', False),
                ('(["2"] : Address) ≠ ["2"]', False),
                ('!(["15", "23"].contains "22") = true', True),
                ('!(["15", "22", "23"].contains "22") = true', False),
            ]
            for predicate, expected in conditions:
                with self.subTest(predicate=predicate):
                    file.write_text(header + f"theorem cert_{cert} : {predicate} := by decide" + tail)
                    result, output = check(file, [cert], timeout=15)
                    self.assertEqual(result, expected, output)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires acquired official corpus")
class OfficialCorpusTests(unittest.TestCase):
    def test_ndl_repeal_leads_replay_against_current_egov_text(self):
        data = Path("data")
        expected = json.loads(Path("evidence/historical-repeal-reference-candidates.json").read_bytes())
        if any(not (data / source["archive"]).exists() for source in expected["current_sources"].values()):
            self.skipTest("Requires the saved current e-Gov law response")
        if any(not (data / act["detail_source"]["archive"]).exists() for act in expected["repeal_acts"].values()):
            self.skipTest("Requires saved NDL repeal-ordinance records")
        ndl_raw = Path("evidence/historical-ndl-index-gaps.json").read_bytes()
        self.assertEqual(sha256(ndl_raw).hexdigest(), expected.pop("ndl_report_sha256"))
        self.assertEqual(evaluate_repeal_refs(data, json.loads(ndl_raw), offline=True), expected)
        reviewed = json.loads(Path("research/official-gazette-1922-repeals.json").read_bytes())["records"]
        by_id = {(row["repeal_act_ndl_id"], row["target_ndl_id"]): row for row in reviewed}
        for finding in expected["findings"]:
            doc = by_id[finding["repeal_event"]["related_ndl_id"], finding["target_ndl_id"]]
            self.assertEqual(doc["issue_date"], finding["repeal_promulgated"])
            self.assertLess(doc["declared_commencement"], finding["source"]["asof"])

    def test_historical_gap_transport_rejects_mutated_recorded_body(self):
        report = json.loads(Path("evidence/historical-egov-edition-gaps.json").read_bytes())
        group = report["groups"][0]
        archive = Path(group["asof_response"]["archive"])
        source = Path("data") / archive
        if not source.exists():
            self.skipTest("Requires the archived official as-of response")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cached = root / archive
            cached.parent.mkdir(parents=True)
            cached.write_bytes(source.read_bytes())
            day = date.fromisoformat(group["date"])
            body, provenance = observe_gap(root, group["law"], day, "asof", offline=True)
            self.assertEqual(body["code"], "400044")
            self.assertEqual(provenance["sha256"], group["asof_response"]["sha256"])
            changed = json.loads(cached.read_bytes())
            changed["raw_base64"] = "e30="
            cached.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, "Archived HTTP response differs"):
                observe_gap(root, group["law"], day, "asof", offline=True)

    def test_unqualified_item_does_not_accept_hidden_misnumbered_or_multiply_scoped_table(self):
        path = Path("data/api/asof-text/408AC0000000109/2024-04-01.xml")
        if not has_asof_archive(path):
            self.skipTest("Requires the saved Civil Procedure Code response")
        raw = read_asof_archive(path)
        revision = ET.fromstring(raw).findtext("revision_info/law_revision_id")

        def project(data):
            _, rows, _ = parse(data, revision, "api", str(path), {})
            _, nodes, sentences = independent(data, extra_kinds=TABLE_NODES)
            return inspect_address(Edition(row[1:] for row in rows), api_law(data, revision), nodes, sentences, "5", "4")

        initial = project(raw)
        self.assertEqual(initial["status"], "numbered-table-row")
        article_path, = initial["article_paths"]
        label_path = initial["row"]["label_path"]
        for change, expected in (("hidden", "item-not-structured"), ("renumbered", "item-not-structured"),
                                 ("another paragraph", "paragraph-context-unresolved")):
            with self.subTest(change=change):
                wrapper = ET.fromstring(raw)
                law = wrapper.find("law_full_text/Law")
                article = law.find("." + article_path.removeprefix("/Law[1]"))
                label = law.find("." + label_path.removeprefix("/Law[1]"))
                if change == "hidden":
                    label.set("Hide", "true")
                elif change == "renumbered":
                    label.text = label.text.replace("四　", "五　", 1)
                else:
                    ET.SubElement(article, "Paragraph", {"Num": "2"})
                result = project(ET.tostring(wrapper))
                self.assertEqual(result["status"], expected)

    def test_asof_history_catalog_audit_rejects_different_source_and_candidate_editions(self):
        data = Path("data")
        evaluated = json.loads(Path("evidence/history-128-target-changes.json").read_bytes())
        ref = evaluated["references"][0]
        if any(not (data / "api/history" / f"{law}.json").exists()
               for law in [ref["revision"].split("_", 1)[0], *ref["law_candidates"]]):
            self.skipTest("Requires the archived official history metadata")
        self.assertEqual(audit_catalog_dates(data, {"references": [ref]}, "any")["source_revision_dates"], 1)
        altered = {**ref, "targets": [{**ref["targets"][0], "revision": "different"}, *ref["targets"][1:]]}
        with self.assertRaisesRegex(ValueError, "Candidate editions differ from historical catalog"):
            audit_catalog_dates(data, {"references": [altered]}, "any")
        other_source = "321CONSTITUTION_19470503_000000000000000"
        if (data / "api/history/321CONSTITUTION.json").exists():
            with self.assertRaisesRegex(ValueError, "Query date differs from source edition history"):
                audit_catalog_dates(data, {"references": [{**ref, "revision": other_source}]}, "any")

    def test_asof_audit_checks_response_edition_and_target_status_against_xml(self):
        data = Path("data")
        report = json.loads(Path("evidence/history-128-asof-census.json").read_bytes())
        observed = report["observations"][0]
        body = data / "api/asof-text" / observed["law"] / f"{observed['date']}.xml"
        if not has_asof_archive(body) or any(read_history_body(data, row["source_revision"]) is None
                                    for row in observed["results"]):
            self.skipTest("Requires the archived as-of response and historical citation sources")
        self.assertEqual(audit_asof(data, {"observations": [observed]})["mismatches"], [])
        origin = {**observed, "url": asof_urls(observed["law"], observed["date"])[1]}
        self.assertEqual(audit_asof(data, {"observations": [origin]})["mismatches"][0]["reason"],
                         "target response origin differs")
        edition = {**observed, "edition": "different-edition"}
        self.assertEqual(audit_asof(data, {"observations": [observed, edition]})["mismatches"][0]["reason"],
                         "target response edition differs")
        status = deepcopy(observed)
        status["results"][0]["status"] = "address-not-active"
        self.assertEqual(audit_asof(data, {"observations": [status]})["mismatches"][0]["reason"],
                         "target address or status differs")

    def test_candidate_proof_rejects_mutated_source_and_target_evidence(self):
        data, evidence = Path("data"), Path("evidence")
        baseline = json.loads((evidence / "historical-cross-references.json").read_bytes())
        delta = json.loads((evidence / "history-128-target-changes.json").read_bytes())
        selected = delta["references"][0]
        before = next(row for row in baseline["references"] if all(
            row[key] == selected[key] for key in ("revision", "path", "span")))
        available = manifest_checksums([evidence / "history-128-next-batch.json"])
        pinned = {target["revision"]: available[target["revision"]] for target in before["targets"]
                  if target["revision"] in available and target["status"] == "body-unavailable"}
        if any(read_history_body(data, rev) is None for rev in [before["revision"], *pinned]):
            self.skipTest("Requires the archived historical citation and target bodies")
        self.assertTrue(pinned)

        def record(ref):
            prior = select_target_citations({"references": [ref]}, None)
            newer = refresh(data, prior, pinned)
            report = {**newer, "date_before": None, "partial_references": True,
                      "comparison": compare_reports(prior, newer), "source_span_audit": {"spans": 1, "revisions": 1}}
            return prior, report

        prior, report = record(before)
        _, bindings = generate_candidate_proofs(data, report, prior, pinned)
        self.assertEqual(len(bindings), len(pinned))
        for field, value in (("revision", "321CONSTITUTION_19470503_000000000000000"),
                             ("source_sha256", "0" * 64), ("paths", ["/Law[1]"])):
            with self.subTest(target_field=field), self.assertRaisesRegex(ValueError, "references differ from replay"):
                mutated = deepcopy(report)
                target = next(t for t in mutated["references"][0]["targets"] if t["revision"] in pinned)
                target[field] = value
                generate_candidate_proofs(data, mutated, prior, pinned)
        for field, value in (("span", [before["span"][0] + 1, before["span"][1]]),
                             ("source_sha256", "0" * 64)):
            with self.subTest(source_field=field), self.assertRaisesRegex(ValueError, "Citation source span differs"):
                mutated_prior, mutated_report = record({**before, field: value})
                generate_candidate_proofs(data, mutated_report, mutated_prior, pinned)
        address = ["99999", *before["address"][1:]]
        mutated_prior, mutated_report = record({**before, "address": address})
        with self.assertRaisesRegex(ValueError, "Citation address differs from extraction"):
            generate_candidate_proofs(data, mutated_report, mutated_prior, pinned)
        with self.assertRaisesRegex(ValueError, "Refreshed references differ from replay"):
            generate_candidate_proofs(data, {**report, "references": []}, prior, pinned)
        with self.assertRaisesRegex(ValueError, "Acquisition hash mismatch"):
            generate_candidate_proofs(data, report, prior, dict.fromkeys(pinned, "0" * 64))

    def test_history_audit_checks_actual_payload_and_rejects_changed_digest(self):
        entry = json.loads(Path("evidence/history-compression.json").read_bytes())[0]
        if read_history_body(Path("data"), entry["revision"]) is None:
            self.skipTest("Requires the archived Civil Code edition")
        with tempfile.TemporaryDirectory() as folder:
            manifest = Path(folder) / "manifest.json"
            manifest.write_text(json.dumps([entry]))
            verified = audit_history(Path("data"), [manifest])
            self.assertEqual(verified["counts"]["parsed_revisions"], 1)
            self.assertEqual(verified["mismatches"], {})
            self.assertEqual(audit_history(Path("data"), [manifest], workers=2), verified)
            manifest.write_text(json.dumps([{**entry, "sha256": "0" * 64}]))
            rejected = audit_history(Path("data"), [manifest])
            self.assertEqual(rejected["mismatches"][entry["revision"]],
                             ["raw SHA-256 differs from acquisition manifest"])
            self.assertEqual(audit_history(Path("data"), [manifest], workers=2), rejected)

    def test_civil_transition_binding_rejects_mutations(self):
        binding_path = Path("evidence/civil-transition-model-binding.json")
        data = Path("data")
        verify_file(binding_path, data, data / "law.db")
        binding = json.loads(binding_path.read_bytes())
        model = Path(binding["model"])
        with zipfile.ZipFile(data / "bulk.zip") as archive:
            raw = archive.read(binding["source"]["locator"])
        mutations = [
            ("source", "amendment", "令和三年法律第二十五号", "Amendment identity"),
            ("source", "path", binding["source"]["path"].replace("Paragraph[2]", "Paragraph[1]"),
             "Sentence differs"),
            ("phrases", "prior_finality_exclusion", {"span": [0, 1], "quote": "誤"}, "Source phrase"),
        ]
        for category, key_name, value, message in mutations:
            with self.subTest(category=category, key=key_name):
                changed = deepcopy(binding)
                changed[category][key_name] = value
                with self.assertRaisesRegex(ValueError, message):
                    verify(changed, raw, model)
        with self.assertRaisesRegex(ValueError, "Source XML hash"):
            verify(binding, raw + b" ", model)
        with tempfile.TemporaryDirectory() as directory:
            mutated_model = Path(directory) / model.name
            mutated_model.write_bytes(model.read_bytes() + b"\n ")
            with self.assertRaisesRegex(ValueError, "Lean source hash"):
                verify(binding, raw, mutated_model)

    def test_japanese_constitution_from_official_bytes(self):
        with zipfile.ZipFile("data/bulk.zip") as archive:
            members, inventory = manifest(archive)
            revision = "321CONSTITUTION_19470503_000000000000000"
            raw = archive.read(members[revision])
            _, nodes, sentences = parse(raw, revision, "bulk", members[revision], inventory[revision])
        self.assertEqual(len([r for r in nodes if r[4] == "Article"]), 103)
        self.assertTrue(any("国会は、国権の最高機関" in row[-1] for row in sentences))
        self.assertEqual(independent(raw)[2], {row[1]: row[-1] for row in sentences})

    def test_snapshot_inventory(self):
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ingestion_error").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM inventory WHERE revision NOT IN "
                                        "(SELECT id FROM revision)").fetchone()[0], 0)
