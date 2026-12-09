"""Bind every non-present pair in the chronological cohort to its retained source review."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from .source import json_bytes, write_atomic


EVIDENCE = Path("evidence")
REPORT = EVIDENCE / "history-national-first-exception-index.json"


def build(raw_scan):
    scan = json.loads(raw_scan)
    scan_hash = sha256(raw_scan).hexdigest()
    pending = {}
    counts = Counter()
    for row in scan["references"]:
        for target in row["targets"]:
            state = target["status"]
            counts[state] += 1
            if state == "address-present":
                continue
            key = (row["revision"], row["path"], tuple(row["span"]), target["revision"], state)
            if key in pending:
                raise ValueError(f"Repeated exception in the frozen scan: {key}")
            pending[key] = (row, target)
    if counts != scan["edition_results"]:
        raise ValueError("Scan totals differ from original citation rows")

    receipts, findings = {}, []

    def load(stem):
        name = stem + ".json"
        raw = (EVIDENCE / name).read_bytes()
        receipts[name] = sha256(raw).hexdigest()
        return name, json.loads(raw)

    def bind(source, target, state, name, disposition, *, nested=False):
        source_meta = source["source"] if nested else source
        source_hash = source_meta.get("source_sha256", source_meta.get("sha256"))
        key = (source_meta["revision"], source["path"], tuple(source["span"]), target["revision"], state)
        row, original = pending.pop(key, (None, None))
        if (row is None or source_hash != row["source_sha256"] or target.get("sha256") != original["source_sha256"]
                or source.get("quote", row["quote"]) != row["quote"]):
            raise ValueError(f"The review does not bind the original pair and XML hashes: {key}")
        findings.append({"citation_revision": key[0], "citation_path": key[1], "span": key[2],
                         "source_sha256": source_hash, "quote": row["quote"], "address": row["address"], "asof": row["asof"],
                         "target_revision": key[3], "target_sha256": original["source_sha256"], "status": state,
                         "source_review": name, "review_observation": disposition})

    name, sailors = load("history-sailor-insurance-citation")
    for source in sailors["source_rows"]:
        bind(source, sailors["literal_candidate"], "address-absent", name, sailors["classification"])

    name, other = load("history-national-first-scope-adjudications")
    for entry in other["observations"]:
        bind(entry["source_reference"], entry["exact_target"], "address-absent", name, entry["disposition"])

    name, tax = load("history-national-first-tax-empty-main")
    tax_xml = {record["revision"]: record for record in tax["exact_xmls"]}
    for entry in tax["references"]:
        for revision in entry["empty_exact_revisions"]:
            bind(entry["citation"], tax_xml[revision], "main-provision-unavailable", name, tax["status"], nested=True)

    name, latest = load("history-national-first-target-nonpresent")
    insurance = latest["insurance_payroll"]
    for row in insurance["source_occurrences"]:
        bind(row, insurance["empty_exact"], "main-provision-unavailable", name, insurance["disposition"], nested=True)
    maritime = latest["maritime_proviso"]
    alternative = maritime["dated_target_exact_alternative"]["xml"]
    for target in (maritime["initial_exact_absence"], alternative):
        bind(maritime["citation"], target, "address-absent", name, maritime["disposition"], nested=True)

    name, tail = load("history-national-first-exact-tail-audit")
    if tail["baseline_sha256"] != scan_hash or any(not item["last_failure"] for item in tail["exact_bodies"]):
        raise ValueError("The exact-failure audit does not cover the retained scan")
    dates = {(row["source_revision"], row["source_path"], tuple(row["span"])): row
             for group in tail["date_selected"]["observations"] for row in group.get("results", ())}
    for key, (row, target) in list(pending.items()):
        result = dates.get(key[:3])
        if key[-1] == "body-unavailable" and result and result["status"] == "address-present":
            bind(row, target, "body-unavailable", name, "address-present-in-official-date-selected-response")
    if pending or len(findings) != sum(count for status, count in counts.items() if status != "address-present"):
        raise ValueError(f"The source reviews do not account for all non-present pairs: {len(pending)} remain")
    findings.sort(key=lambda row: (row["citation_revision"], row["citation_path"], row["span"], row["target_revision"]))
    return {"scan_sha256": scan_hash, "edition_statuses": dict(counts), "source_review_sha256": receipts,
            "checked_nonpresent_pairs": len(findings), "findings": findings, "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = build(args.scan.read_bytes())
    raw = json_bytes(result)
    if args.verify:
        if REPORT.read_bytes() != raw:
            raise ValueError("The exception index and the retained source reviews differ")
    else:
        write_atomic(REPORT, raw)
    print(result["checked_nonpresent_pairs"], "pairs linked to source review")


if __name__ == "__main__":
    main()
