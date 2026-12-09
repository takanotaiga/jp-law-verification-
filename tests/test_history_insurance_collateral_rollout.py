from copy import deepcopy
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from jplaw.asof_probe import archive_asof, asof_urls, read_asof_body
from jplaw.history_insurance_collateral_rollout import (
    AUCTION, COMPANY_VALUE, DISPLAY_DAY, LEAN, MANIFEST, NAMESPACE, REPORT, WINDOW, apply_published_change,
    article_values, asof, evaluate, generate, printed_subitems,
)
from jplaw.prove import check
from jplaw.source import json_bytes


class InsuranceCollateralRolloutTest(unittest.TestCase):
    def setUp(self):
        self.raw = REPORT.read_bytes()
        self.report = json.loads(self.raw)

    def test_complete_verified_window_and_2024_to_2026_numbered_edit(self):
        self.assertEqual(self.report["summary"], {"exact_unavailable": 2, "lagging_date_responses": 22,
                                                "first_observed_changed_display": "2026-06-05", "reported_commencement": "2026-05-25"})
        self.assertEqual(self.report["legal_applicability"], "unverified")
        self.assertIn("令和８年５月25日", self.report["authority"]["fsa"]["statement"])
        for row in self.report["targets"]:
            with self.subTest(law=row["law"]):
                self.assertEqual(row["catalogue"]["row"]["current_revision_status"], "PreviousEnforced")
                self.assertEqual(row["batch_retry"]["error"], "HTTP Error 404: Not Found")
                for receipt in row["exact_failures"]:
                    self.assertIn(receipt["form"], {"structured-404004", "redirect-to-official-not-found-html"})
                self.assertEqual([r["asof"] for r in row["reported_window"]], [day.isoformat() for day in WINDOW])
                self.assertEqual({r["revision"] for r in row["reported_window"]}, {row["old_control"]["revision"]})
                self.assertEqual({r["sha256"] for r in row["reported_window"]}, {row["old_control"]["sha256"]})
                old, new = (row[k] for k in ("old_control", "changed_control"))
                self.assertEqual(old["numbered_item_1_labels"], list("イロハニホ"))
                self.assertEqual(new["numbered_item_1_labels"], list("イロハニホヘ"))
                self.assertIn((["1", "1", "5"], AUCTION), article_values(old["article"]))
                self.assertIn((["1", "1", "5"], COMPANY_VALUE), article_values(new["article"]))
                self.assertIn((["1", "1", "6"], AUCTION), article_values(new["article"]))
        future = [r for r in self.report["parent_schedule"]["observations"] if r["status"] == "scheduled-date-projection"]
        self.assertEqual([r["catalogue_enforcement_date"] for r in future], ["2027-12-05", "2028-06-13"])
        self.assertTrue(all(row["xml_enforcement_date"] == "" and row["xml_current_revision_status"] == "UnEnforced" for row in future))

    def test_edited_article_cannot_be_used_as_old_base_and_instruction_cannot_move_wrong_item(self):
        row = self.report["targets"][0]
        directive = row["house_edit"][1][1]
        bad = directive.replace("ホをヘ", "ニをヘ")
        with self.assertRaisesRegex(ValueError, "instruction differs"):
            apply_published_change(row["old_control"]["article"], bad, directive)
        with self.assertRaisesRegex(ValueError, "cannot receive"):
            apply_published_change(row["changed_control"]["article"], directive, directive)

    def test_lean_rejects_wrong_inserted_text_moved_item_or_incomplete_calendar(self):
        proof, ids = generate(self.report)
        self.assertEqual(proof, LEAN.read_bytes())
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(manifest["bindings"], ids)
        self.assertEqual(manifest["report_sha256"], sha256(self.raw).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(proof).hexdigest())
        valid, log = check(LEAN, ids, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        wrong_item, wrong_move, missing_day = (deepcopy(self.report) for _ in range(3))
        wrong_item["targets"][0]["transform"]["inserted"] = AUCTION
        moved = next(r for r in wrong_move["targets"][0]["changed_control"]["article"] if r["address"] == ["1", "1", "6"])
        moved["address"] = ["1", "1", "7"]
        missing_day["targets"][1]["reported_window"].pop(2)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "IncorrectRollout.lean"
            for mutation in (wrong_item, wrong_move, missing_day):
                proof, ids = generate(mutation)
                path.write_bytes(proof)
                valid, log = check(path, ids, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, log)
                self.assertIn("rfl", log)

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires pinned API and publication caches")
    def test_official_sources_replay_and_incorrect_printed_kana_rejected(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), offline=True, recorded=self.report)), self.raw)
        row = self.report["targets"][0]
        raw, revision, _ = read_asof_body(Path("data"), row["law"], DISPLAY_DAY, offline=True)
        xml = ET.fromstring(raw)
        article, = [n for n in xml.find("./law_full_text/Law/LawBody/MainProvision").iter("Article") if n.get("Num") == "172"]
        label = article.find("./Paragraph/Item/Subitem1[@Num='6']/Subitem1Title")
        self.assertEqual(label.text, "ヘ")
        label.text = "ホ"
        with self.assertRaisesRegex(ValueError, "ordered printed kana"):
            printed_subitems(ET.tostring(xml, encoding="utf-8"), revision, "172", "イロハニホヘ")

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires the pinned real XML response")
    def test_recorded_route_is_used_only_on_a_missing_cache_and_pins_the_edition(self):
        target = self.report["targets"][0]
        law = target["law"]
        observed = next(row for row in target["reported_window"] if row["url"].endswith("&asof=2026-05-27"))
        day = date.fromisoformat(observed["asof"])
        canonical, alternate = asof_urls(law, day.isoformat())
        raw, revision, _ = read_asof_body(Path("data"), law, day, offline=True)
        self.assertEqual(revision, observed["revision"])

        def serve(url, path, validate):
            self.assertEqual(url, alternate)
            path.write_bytes(raw)
            validate(path)

        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "api/asof-text" / law / f"{day}.xml"
            with patch("jplaw.history_insurance_collateral_rollout.fetch", side_effect=serve) as request:
                for tampered in ({**observed, "sha256": "0" * 64}, {**observed, "revision": law + "_20260527_506AC0000000052"}):
                    with self.assertRaisesRegex(ValueError, "different edition or SHA-256"):
                        asof(root, law, day, recorded=tampered, offline=False)
                    self.assertFalse(path.exists())
                with self.assertRaisesRegex(ValueError, "Invalid recorded official"):
                    asof(root, law, day, recorded={**observed, "url": canonical + "&unexpected=1"}, offline=False)
                self.assertEqual(request.call_count, 2)
                self.assertEqual(asof(root, law, day, recorded=observed, offline=False), (observed, raw))
                self.assertEqual(request.call_count, 3)
                self.assertEqual(asof(root, law, day, recorded=observed, offline=True), (observed, raw))
            origin = json.loads(path.with_suffix(".origin.json").read_bytes())
            self.assertEqual(origin, {"sha256": observed["sha256"], "url": alternate})

        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "api/asof-text" / law / f"{day}.xml"
            archive_asof(path, raw, canonical, canonical)
            with patch("jplaw.history_insurance_collateral_rollout.fetch") as request:
                with self.assertRaisesRegex(ValueError, "Date-response provenance mismatch"):
                    asof(root, law, day, recorded=observed, offline=False)
                request.assert_not_called()
            self.assertEqual(path.read_bytes(), raw)
            self.assertFalse(path.with_suffix(".origin.json").exists())


if __name__ == "__main__":
    unittest.main()
