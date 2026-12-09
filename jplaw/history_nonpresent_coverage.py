"""Join every nonpresent pair in the fixed historical run to its review evidence."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from .crossref_asof_audit import address_paths
from .history_missing_targets import latest_failures
from .history_source_absence_audit import exact_body
from .source import json_bytes, write_atomic


BASELINE = Path("data/history-source-exact-tail-review/scan.json")
DELTA = BASELINE.with_name("nonpresent.json")
EVIDENCE = Path("evidence/history-source-nonpresent-coverage.json")
ABSENCES = "history-source-absences.json"
EMPLOYMENT = "employment-mediation-history.json"
AGRICULTURAL = "agricultural-land-consolidation.json"
THIRD = "history-source-third-priority-nonpresent.json"
THIRD_DATE = "history-source-third-priority-date-selection.json"
MISSING = "history-source-exact-tail-audit.json"
FAILURE_RECEIPTS = ("history-priority-retry.json", "history-source-512-retry.json",
                    "history-source-third-priority-retry.json", "history-source-fifth-priority-retry.json")
COUNTS = {"address-absent": 12, "main-provision-unavailable": 37, "body-unavailable": 41}
SOURCE_FIELDS = ("revision", "path", "span", "source_sha256", "quote", "address", "asof")
TARGET_FIELDS = ("revision", "status", "source_sha256", "paths")


def locator(source):
    return source["revision"], source["path"], tuple(source["span"])


def archived_source(row, day=None):
    source = row["source"]
    return {**row, "revision": source["revision"], "source_sha256": source["sha256"],
            "asof": day or row.get("asof") or source["metadata"]["amendment_enforcement_date"]}


def target_record(row, *, status=None, paths=None):
    return {"revision": row["revision"], "source_sha256": row["sha256"],
            "status": status or row["candidate_status"], "paths": paths or []}


def alternative(row, paths):
    return target_record(row, status="address-present", paths=paths)


def coverage(root, baseline, delta, evidence_directory):
    scan = json.loads(baseline)
    recent = json.loads(delta)
    if (scan["revisions"] != 809 or len(scan["references"]) != 25_336
            or sum(scan["edition_results"].values()) != 26_238
            or recent["reference_selection"] != "newly-checked-nonpresent-targets" or recent["references"]
            or recent["edition_results"] != scan["edition_results"]):
        raise ValueError("Expected the full fixed study and the empty changes-only nonpresent delta")
    sources, remaining = {}, {}
    for source in scan["references"]:
        targets = source["targets"]
        if any(target["status"] != "address-present" for target in targets):
            key = locator(source)
            if key in sources or len({target["revision"] for target in targets}) != len(targets):
                raise ValueError(f"Duplicate source or candidate in the fixed study: {key}")
            sources[key] = source
            for target in targets:
                if target["status"] != "address-present":
                    remaining[key, target["revision"], target["status"]] = target
    if Counter(key[2] for key in remaining) != COUNTS:
        raise ValueError("Original nonpresent target counts differ")
    hashes, dispositions = {}, Counter()
    assignments = {}

    def receipt(name):
        raw = (evidence_directory / name).read_bytes()
        hashes[name] = sha256(raw).hexdigest()
        return json.loads(raw)

    def bind(source, target, disposition, documents, *, date_selected=None, note=None):
        loc = locator(source)
        key = loc, target["revision"], target["status"]
        if key not in remaining or key in assignments:
            raise ValueError(f"Unsupported or duplicate review assignment: {key}")
        original = sources[loc]
        if any(source[field] != original[field] for field in SOURCE_FIELDS) or any(
                target[field] != remaining[key][field] for field in TARGET_FIELDS):
            raise ValueError(f"Review differs from the exact source or candidate observation: {key}")
        if date_selected:
            candidate, = [t for t in original["targets"] if t["revision"] == date_selected["revision"]]
            if any(candidate[field] != date_selected[field] for field in TARGET_FIELDS):
                raise ValueError(f"Date-selected alternative differs from the fixed candidate: {key}")
        dispositions[disposition] += 1
        assignments[key] = {"source": {field: original[field] for field in SOURCE_FIELDS},
                            "target": {field: target[field] for field in TARGET_FIELDS},
                            "date_selected_target": date_selected, "disposition": disposition,
                            "evidence": documents, **({"qualification": note} if note else {})}

    cases = receipt(ABSENCES)
    renumber = cases["missing_address"]
    source = archived_source(renumber["citation"])
    chosen, = [row for row in renumber["target_asof"] if row["asof"] == source["asof"]]
    for row in renumber["same_day_candidates"]:
        if row["candidate_status"] == "address-absent" and row["candidate_retains_pre_renumbering_address"]:
            bind(source, target_record(row), "pre-renumbering-address-retained", [ABSENCES],
                 date_selected=alternative(chosen, [chosen["witness"]["path"]]))
    empties = cases["empty_main_revisions"]
    candidates = {row["revision"]: row for row in empties["empty_main_candidates"]}
    for observation in empties["references"]:
        chosen = alternative(empties["date_selected_body"], [observation["date_selected_witness"]["path"]])
        for revision in observation["all_empty_candidate_revisions"]:
            bind(archived_source(observation["citation"]), target_record(candidates[revision]),
                 "empty-local-tax-main-xml-date-selected-address-present", [ABSENCES], date_selected=chosen)

    employment = receipt(EMPLOYMENT)
    candidates = {row["revision"]: row for row in employment["same_day_bodies"]}
    dated = {row["asof"]: row for row in employment["asof_responses"]}
    for row in employment["reviewed_references"]:
        missing = candidates[row["missing_candidate"]]
        selected = dated[row["asof"]]
        chosen = alternative(selected, selected["paths"]) if selected["status"] == "address-present" else None
        if chosen is None and (selected["http_status"], selected["code"]) != (400, "400044"):
            raise ValueError("Expected the documented date API limit")
        bind(archived_source(row), target_record(missing, status=missing["status"], paths=missing["paths"]),
             row["disposition"], [EMPLOYMENT], date_selected=chosen,
             note=None if chosen else "Published same-day commencement and two exact matching editions. Date selection is outside the API range.")

    land = receipt(AGRICULTURAL)
    for observation in land["same_day_intermediate_sources"]:
        row = observation["reference"]
        target, = row["new_nonpresent_targets"]
        selected = land["target"]["selected"]
        if (target["revision"], target["source_sha256"], row["asof"]) != (
                selected["revision"], selected["sha256"], selected["date"]):
            raise ValueError("Agricultural target absence was not checked in the date-selected body")
        chosen = target_record(selected, status="address-absent")
        host = land["cooperative"]["selected"] if row["revision"].startswith("322AC0000000132_") else land["local_tax"]["selected"]["source"]
        if host["revision"] == row["revision"] or host["date"] != row["asof"]:
            raise ValueError("The consequential edit requires a separately identified source edition")
        bind(row, target, land["disposition"], [AGRICULTURAL], date_selected=chosen,
             note="The official date-selected target still lacks the former article. The official date-selected source contains the consequential edit.")

    third = receipt(THIRD)
    third_date = receipt(THIRD_DATE)
    chosen, = third_date["dated_targets"]
    address, = chosen["addresses"]
    if third_date["parent_sha256"] != hashes[THIRD]:
        raise ValueError("The third-priority date selection binds a different nonpresent report")
    first, *rest = third["references"]
    missing, = first["new_nonpresent_targets"]
    exact, _ = exact_body(root, missing["revision"], missing["source_sha256"], offline=True)
    selected, (nodes, _) = exact_body(root, chosen["revision"], chosen["sha256"], offline=True)
    law_title = exact["metadata"]["law_title"]
    main = exact["metadata"]["main_provision"]
    if (law_title != "地方交付税法" or selected["metadata"]["law_title"] != law_title
            or not main["present"] or main["direct_children"] or address_paths(nodes, ("14", "2", "")) != address["paths"]):
        raise ValueError("Third-priority raw XML does not establish the empty and populated Local Allocation Tax Act versions")
    for row in (first, *rest):
        target, = row["new_nonpresent_targets"]
        if (target != missing or row["asof"] != chosen["date"]
                or row["address"] != [address["article"], address["paragraph"], ""]):
            raise ValueError("Third-priority citation differs from the dated target")
        bind(row, target, "empty-allocation-tax-main-xml-date-selected-address-present", [THIRD, THIRD_DATE],
             date_selected=alternative(chosen, address["paths"]))

    tail = receipt(MISSING)
    if tail["baseline_sha256"] != sha256(baseline).hexdigest():
        raise ValueError("Exact-tail evidence binds a different fixed study")
    manifests = {Path("evidence") / name: (evidence_directory / name).read_bytes() for name in FAILURE_RECEIPTS}
    if {str(path): sha256(raw).hexdigest() for path, raw in manifests.items()} != tail["failure_manifest_sha256"]:
        raise ValueError("Exact-tail failure receipts differ")
    failures = latest_failures(manifests)
    missing_bodies = {r["revision"]: r for r in tail["exact_bodies"]}
    used_failures = Counter()
    for group in tail["date_selected"]["observations"]:
        for row in group["results"]:
            source = {**row, "revision": row["source_revision"], "path": row["source_path"], "asof": group["date"]}
            if row["status"] != "address-present" or not row["paths"] or not row["catalog_match"]:
                raise ValueError("Exact-tail date-selected citation lacks a positive target witness")
            loc = locator(source)
            for target in sources[loc]["targets"]:
                if target["status"] != "body-unavailable":
                    continue
                revision = target["revision"]
                failure = missing_bodies[revision]["last_failure"]
                if failures.get(revision) != failure or not failure["observation"]["error"].startswith("HTTP Error 404:"):
                    raise ValueError("Exact candidate is missing its retained acquisition failure")
                used_failures[revision] += 1
                bind(source, target, "exact-http-404-date-selected-address-present",
                     [MISSING, Path(failure["receipt"]).name],
                     date_selected=alternative({**group, "revision": group["edition"]}, row["paths"]))
    if used_failures != {revision: row["citation_pairs"] for revision, row in missing_bodies.items()}:
        raise ValueError("Exact failures do not cover the claimed source-pair multiplicities")

    if remaining.keys() != assignments.keys():
        raise ValueError(f"Uncovered nonpresent candidate pairs: {remaining.keys() - assignments.keys()}")
    return {"baseline_sha256": sha256(baseline).hexdigest(), "changes_only_delta_sha256": sha256(delta).hexdigest(),
            "source_evidence_sha256": hashes, "failure_receipt_sha256": tail["failure_manifest_sha256"],
            "counts_by_status": COUNTS, "counts_by_disposition": dict(dispositions), "assigned_pairs": len(assignments),
            "unsupported_pairs": 0, "duplicate_assignments": 0, "positive_legal_defects": 0,
            "third_priority_raw_law_title": law_title, "legal_applicability": "unverified",
            "reference_scope": "Fixed historical cross-law article, paragraph and item addresses",
            "pairs": [assignments[key] for key in sorted(assignments)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--delta", type=Path, default=DELTA)
    parser.add_argument("--evidence-dir", type=Path, default=Path("evidence"))
    parser.add_argument("--output", type=Path, default=EVIDENCE)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = coverage(args.data, args.baseline.read_bytes(), args.delta.read_bytes(), args.evidence_dir)
    raw = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Stored nonpresent coverage differs from replay")
    else:
        write_atomic(args.output, raw)
    print(result["assigned_pairs"], "nonpresent pairs covered", result["counts_by_disposition"])


if __name__ == "__main__":
    main()
