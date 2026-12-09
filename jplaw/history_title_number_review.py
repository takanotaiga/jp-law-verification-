"""Independently replay selected observations from the title/number screen."""

import argparse
from datetime import date
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlencode
from zipfile import ZipFile

from .audit import independent
from .history_lookup import date_candidates
from .history_text import read_history_body
from .history_title_number_screen import checksum
from .ndl_history import NDL, law_number_key
from .numbered_article import ARTICLE_PATH, xml_article
from .source import json_bytes, write_atomic


def source_sentence(root, candidate):
    revision = candidate["source_revision"]
    archive = read_history_body(root, revision)
    if archive is None or checksum(archive[1]) != candidate["source_sha256"]:
        raise ValueError(f"Missing or changed screen source: {revision}")
    _, _, sentences = independent(archive[1])
    text = sentences[candidate["source_xml_path"]]
    start, end = candidate["span"]
    if text[start:end] != candidate["quote"]:
        raise ValueError(f"Original printed span differs: {revision}")
    return text


def ndl_reviews(root, screen, captures):
    rows = [row for cohort in screen["national_cohorts"].values()
            for row in [*cohort["candidates"], *cohort["contextual_observations"],
                        *(entry["representative"] for entry in cohort["excluded_examples"])]]
    reviews = []
    for evidence in captures["records"]:
        number = evidence["query"]
        key = law_number_key(number)
        raw = evidence["raw_response_utf8"].encode()
        url = f"{NDL}/search/detail?{urlencode({'fw': key, 'fwc': '0'})}"
        if evidence["status"] != 200 or evidence["url"] != url or checksum(raw) != evidence["sha256"]:
            raise ValueError(f"Independent search capture differs: {number}")
        result = json.loads(raw)
        returned = result["data"] or []
        if result["count"] != len(returned):
            raise ValueError(f"Independent search capture is incomplete: {number}")
        records = [row for row in returned if law_number_key(row.get("announcement") or "") == key]
        candidate = next(row for row in rows if row["number"] == number)
        sentence = source_sentence(root, candidate)
        opening = candidate["title_span"][1]
        matching = [row["subject"] for row in records if sentence[:opening].endswith(row["subject"])]
        reviews.append({"printed_number": number, "screen_title_suffix": candidate["title"],
                        "screen_classification": candidate["classification"], "source_sentence": sentence,
                        "source": {key: candidate[key] for key in ("source_revision", "source_sha256", "source_xml_path",
                                                                    "source_url", "title_span", "number_span", "span", "quote")},
                        "indexed_number_titles": [{key: row[key] for key in ("law_id", "subject", "announcement", "type")}
                                                  for row in records],
                        "titles_verbatim_at_opening_parenthesis": matching,
                        "lookup_url": url, "lookup_sha256": evidence["sha256"]})
    return reviews


def article_100_replay(root, database, screen):
    rows = screen["national_cohorts"]["national-first"]["candidates"]
    observations = []
    numeric = "419CO0000000038_20081201_000000000000000"
    expected_named = "419CO0000000318"
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        kind, locator, indexed_hash = db.execute("SELECT source,locator,sha256 FROM revision WHERE id=?", (numeric,)).fetchone()
    if kind != "bulk":
        raise ValueError("The prior numeric observation must bind to its original bulk member")
    with ZipFile(root / "bulk.zip") as archive:
        indexed = archive.read(locator)
    numeric_archive = read_history_body(root, numeric)
    if numeric_archive is None or checksum(indexed) != indexed_hash or independent(indexed) != independent(numeric_archive[1]):
        raise ValueError("The indexed and historical numeric-side original bodies do not agree in the independent projection")
    _, numeric_nodes, _ = independent(indexed)
    if any(info == ("Article", "16_2", 0, 0, 0) and ARTICLE_PATH.fullmatch(path) for path, info in numeric_nodes.items()):
        raise ValueError("A mismatched numeric-side address was expected to be absent in this exact version")
    raw_catalog = (root / "api/history" / f"{expected_named}.json").read_bytes()
    evidence = screen["identity_evidence"][expected_named]
    if checksum(raw_catalog) != evidence["history_sha256"]:
        raise ValueError("The dated title-side catalog differs")
    catalog = json.loads(raw_catalog)
    sampled_editions = {"2017-04-01": "419CO0000000318_20170401_429CO0000000009",
                        "2017-08-01": "419CO0000000318_20170801_429CO0000000213"}
    for day, sampled in sampled_editions.items():
        reference = next(row for row in rows if row["source_article"] == "100" and row["source_date_label"] == day
                         and row["title_candidate_ids"] == [expected_named] and row["prior_numeric_address"]["address"] == ["16_2", "1", "1"])
        source_sentence(root, reference)
        prior_targets = reference["prior_numeric_address"]["targets"]
        if len(prior_targets) != 1 or prior_targets[0]["revision"] != numeric or prior_targets[0]["source_sha256"] != indexed_hash:
            raise ValueError("The earlier reference audit bound a different numeric edition")
        label = date.fromisoformat(day)
        named = []
        choices = date_candidates(catalog["revisions"], label)["latest_dated_candidates"]
        if sampled not in choices:
            raise ValueError("The sampled title-side body is not in the retained dated candidate set")
        for revision in choices:
            if revision != sampled:
                named.append({"revision": revision, "status": "body-not-reviewed"})
                continue
            body = read_history_body(root, revision)
            if body is None:
                raise ValueError(f"Missing sampled title-side body: {revision}")
            articles = xml_article(body[1], "16_2")
            item, = [row for row in articles if row["address"] == ["1", "1"]]
            named.append({"revision": revision, "source_sha256": checksum(body[1]), "status": "address-present", "item": item})
        observations.append({"source_date_label": day, "source_revision": reference["source_revision"],
                             "source_sha256": reference["source_sha256"], "source_xml_path": reference["source_xml_path"],
                             "title_side_candidates": named, "number_side_target": prior_targets[0]})
    return {"title_catalog_sha256": evidence["history_sha256"], "printed_number_bulk_member": locator,
            "printed_number_bulk_sha256": indexed_hash, "printed_number_historical_api_sha256": checksum(numeric_archive[1]),
            "number_side_original_law_projections_equal": True, "observations": observations}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--screen", type=Path, default=Path("evidence/history-title-number-screen.json"))
    parser.add_argument("--searches", type=Path, default=Path("evidence/history-title-number-ndl-searches.json"))
    parser.add_argument("--out", type=Path, default=Path("evidence/history-title-number-review.json"))
    args = parser.parse_args()
    if len({path.resolve() for path in (args.screen, args.searches, args.out)}) != 3:
        parser.error("Use separate paths for the main screen, searches and the spot review")
    screen_raw, searches_raw = args.screen.read_bytes(), args.searches.read_bytes()
    screen, searches = json.loads(screen_raw), json.loads(searches_raw)
    ndl = ndl_reviews(args.data, screen, searches)
    dated = article_100_replay(args.data, args.data / "law.db", screen)
    report = {"screen_sha256": checksum(screen_raw), "ndl_stored_searches_sha256": checksum(searches_raw),
              "sample_design": "Judgmental case selection for failure analysis. The sample cannot estimate recall or precision.",
              "ndl_checks": ndl, "article_100_two_dated_contexts": dated, "legal_applicability": "unverified"}
    raw = json_bytes(report)
    if args.verify:
        if args.out.read_bytes() != raw:
            raise ValueError("The retained spot review differs from replay")
    else:
        write_atomic(args.out, raw)
    print(len(ndl), "independent NDL checks and", len(dated["observations"]), "dated XML checks")


if __name__ == "__main__":
    main()
