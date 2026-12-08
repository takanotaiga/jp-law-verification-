"""Inventory later XML and publication records for citations with no dated e-Gov edition."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from .audit import independent
from .crossref_asof_audit import address_paths, main_unit_paths
from .enactments import cohort
from .history_gap_audit import ENFORCED
from .history_target_refresh import verify_source_spans
from .history_text import read_history_body
from .ndl_history import law_number_key
from .source import API, REVISION, api_law, fetch, json_bytes, write_atomic


def catalog_rows(root, law, expected_hash):
    source = root / "api" / "history" / f"{law}.json"
    raw = source.read_bytes()
    doc = json.loads(raw)
    if sha256(raw).hexdigest() != expected_hash or doc["law_info"]["law_id"] != law:
        raise ValueError(f"Different history catalog: {law}")
    seen, dated = set(), []
    for row in doc["revisions"]:
        revision = row["law_revision_id"]
        match = REVISION.fullmatch(revision)
        if not match or match[1] != law or revision in seen:
            raise ValueError(f"Invalid or duplicate catalog revision: {revision}")
        seen.add(revision)
        if row["current_revision_status"] in ENFORCED and row.get("amendment_enforcement_date"):
            day = date.fromisoformat(row["amendment_enforcement_date"])
            if day.strftime("%Y%m%d") != revision.split("_")[1]:
                raise ValueError(f"Invalid catalog revision date: {revision}")
            dated.append((day, revision, row))
    return sorted(dated)


def read_edition(root, entry, *, offline):
    day, revision, row = entry
    archive = root / "api" / "historical-text" / f"{revision}.xml"
    url = f"{API}/law_data/{revision}?response_format=xml"

    def validate(raw):
        law = api_law(raw, revision)
        info = ET.fromstring(raw).find("revision_info")
        if (info.findtext("amendment_enforcement_date") != day.isoformat()
                or info.findtext("amendment_law_num") != row.get("amendment_law_num")):
            raise ValueError(f"Inconsistent XML edition metadata: {revision}")
        return law

    stored = read_history_body(root, revision)
    if stored is None:
        if offline:
            raise ValueError(f"Missing comparison edition: {revision}")
        fetch(url, archive, lambda path: validate(path.read_bytes()))
        stored = archive, archive.read_bytes()
    _, raw = stored
    law = validate(raw)
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    supplement = []
    for index, item in enumerate(law.findall("LawBody/SupplProvision"), 1):
        if label := item.get("AmendLawNum"):
            supplement.append({"law_number": label, "path": f"/Law[1]/LawBody[1]/SupplProvision[{index}]",
                               "extracted": item.get("Extract") == "true"})
    return {"revision": revision, "date": day.isoformat(), "url": url,
            "storage": str(archive.relative_to(root)), "sha256": sha256(raw).hexdigest(), "bytes": len(raw),
            "amendment_law_num": row.get("amendment_law_num"),
            "main_unit_count": len(main_unit_paths(nodes)),
            "supplementary_amendment_labels": supplement}, nodes, sentences


def review_window(query, date_after, catalog):
    due = []
    for event in catalog["events"]:
        if not event["promulgated"]:
            status = "publication-date-unknown"
        elif query <= date.fromisoformat(event["promulgated"]) <= date_after:
            status = "published-on-query-date" if query.isoformat() == event["promulgated"] else "published-after-query-date"
        else:
            continue
        due.append({**event, "status": status})
    return due


def target_lookup(nodes, sentences, address, main_available):
    paths = address_paths(nodes, address)
    if not paths:
        status = "address-not-active" if main_available else "main-provision-unavailable"
        return {"status": status, "paths": [], "sentences": []}
    if len(paths) > 1:
        return {"status": "address-ambiguous", "paths": paths, "sentences": []}
    prefix = paths[0] + "/"
    content = [{"path": path, "text": sentence} for path, sentence in sentences.items()
               if path.startswith(prefix) and not any(nodes[path][2:])]
    return {"status": "address-present", "paths": paths, "sentences": content}


def binding_key(ref):
    return ref["revision"], ref["path"], tuple(ref["span"])


def audit(root, ndl, gap, *, offline):
    sources = {}
    for law, catalog, ref in cohort(ndl):
        key = binding_key(ref)
        if key in sources:
            raise ValueError(f"Duplicate NDL citation: {key}")
        sources[key] = (law, catalog, ref)
    groups = {}
    seen = set()
    for group in gap["groups"]:
        key = group["law"], date.fromisoformat(group["date"])
        if group["status"] != "confirmed-dated-edition-gap" or key in groups:
            raise ValueError("Earliest-edition audit requires confirmed, distinct gap groups")
        for ref in group["references"]:
            ref_key = binding_key(ref)
            if ref_key in seen or ref_key not in sources:
                raise ValueError(f"Citation inventories differ: {ref_key}")
            source_law, _, citation = sources[ref_key]
            if source_law != key[0] or citation != ref or ref["asof"] != group["date"]:
                raise ValueError("Citation or date differs between gap and NDL reports")
            seen.add(ref_key)
        groups[key] = group
    if seen != sources.keys():
        raise ValueError("Incomplete citation inventory")
    source_audit = verify_source_spans(root, [ref for _, _, ref in sources.values()], explicit_addresses=True)

    by_law = defaultdict(list)
    for (law, query), group in groups.items():
        by_law[law].append((query, group))

    def read_law(entry):
        law, law_groups = entry
        expected = gap["source_and_target_catalog_sha256"][law]
        dated = catalog_rows(root, law, expected)
        if not dated or any(query >= dated[0][0] for query, _ in law_groups):
            raise ValueError(f"No strict gap before the oldest dated edition: {law}")
        dates = sorted({day.isoformat() for day, _, _ in dated})
        if any(group["catalog_dates"] != dates or group["catalog_sha256"] != expected for _, group in law_groups):
            raise ValueError(f"Changed catalog date inventory: {law}")
        earliest = dated[0][0]
        candidates = [read_edition(root, row, offline=offline) for row in dated if row[0] == earliest]
        evidence = {doc["revision"]: doc for doc, _, _ in candidates}
        results = []
        for query, group in law_groups:
            for ref in group["references"]:
                _, catalog, _ = sources[binding_key(ref)]
                targets = []
                for doc, nodes, sentences in candidates:
                    amendment = doc["amendment_law_num"]
                    amendment_rows = [event for event in catalog["events"] if amendment and event["announcement"]
                                      and law_number_key(amendment) == law_number_key(event["announcement"])]
                    labels = [item for item in doc["supplementary_amendment_labels"] if amendment
                              and law_number_key(amendment) == law_number_key(item["law_number"])]
                    targets.append({"revision": doc["revision"],
                                    **target_lookup(nodes, sentences, ref["address"], bool(doc["main_unit_count"])),
                                    "amendment_catalog_records": amendment_rows, "amendment_supplement_paths": labels})
                results.append({"citation": ref, "ndl_id": catalog["ndl_id"], "comparison_date": earliest.isoformat(),
                                "days_after_query": (earliest - query).days, "comparison_targets": targets,
                                "publication_observations": review_window(query, earliest, catalog),
                                "query_text_status": "not-established-by-this-audit"})
        return law, {"catalog_sha256": expected, "comparison_editions": evidence, "results": results}

    with ThreadPoolExecutor(max_workers=4) as pool:
        laws = dict(pool.map(read_law, sorted(by_law.items())))
    counts = Counter(target["status"] for entry in laws.values() for row in entry["results"]
                     for target in row["comparison_targets"])
    return {"source_audit": source_audit, "laws": laws, "comparison_statuses": dict(counts),
            "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--ndl-report", required=True, type=Path)
    parser.add_argument("--gap-report", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    inputs = {"ndl_report": args.ndl_report.read_bytes(), "gap_report": args.gap_report.read_bytes()}
    report = audit(args.data, *(json.loads(raw) for raw in inputs.values()), offline=args.offline)
    report["inputs"] = {key: sha256(raw).hexdigest() for key, raw in inputs.items()}
    raw = json_bytes(report)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Comparison inventory differs from the published evidence")
    else:
        write_atomic(args.output, raw)
    print(len(report["laws"]), "laws;", report["source_audit"], report["comparison_statuses"])


if __name__ == "__main__":
    main()
