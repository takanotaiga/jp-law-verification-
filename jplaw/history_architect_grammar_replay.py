"""Compare grammar versions on a pinned historical cohort and certify the corrected target."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from .audit import independent
from .crossref_asof_audit import address_paths
from .crossref_proof import certificate_module, target_certificate
from .history_candidate_proof import check_files
from .history_target_refresh import verify_source_spans
from .history_text import read_history_body
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.ArchitectGradeCandidate"
CASE = Path("evidence/architect-grade-citation-boundary.json")
REPORT = Path("evidence/history-architect-grade-grammar-replay.json")
MANIFEST = Path("evidence/history-architect-grade-grammar-replay-certificates.json")
LEAN = Path("evidence/cases/ArchitectGradeCitationCertificate.lean")


def anchored(report):
    rows = report["references"]
    indexed = {(row["revision"], row["path"], row["span"][0]): row for row in rows}
    if len(rows) != len(indexed):
        raise ValueError("Multiple citations use the same opening position")
    return indexed


def compare(root, previous_raw, current_raw):
    old, new = map(json.loads, (previous_raw, current_raw))
    case = json.loads(CASE.read_bytes())
    if sha256(previous_raw).hexdigest() != case["historical_scan_sha256"]:
        raise ValueError("The legacy grammar did not reproduce its pinned cohort")
    before, after = anchored(old), anchored(new)
    if old["revisions"] != new["revisions"] or before.keys() != after.keys():
        raise ValueError("The grammar repair unexpectedly added or removed citation origins")
    changes = [(row, after[key]) for key, row in before.items() if row != after[key]]
    if len(changes) != 1:
        raise ValueError("The grammar repair must change only the independently reviewed occurrence")
    (original, revised), = changes
    changed_fields = {"address", "quote", "span", "targets"}
    if ({key: value for key, value in original.items() if key not in changed_fields}
            != {key: value for key, value in revised.items() if key not in changed_fields}):
        raise ValueError("The corrected citation changed nonlexical context")
    expected_counts = dict(old["edition_results"])
    expected_counts["address-absent"] -= 1
    expected_counts["address-present"] += 1
    if old["statuses"] != new["statuses"] or expected_counts != new["edition_results"]:
        raise ValueError("The corrected citation must account for the entire count change")
    lexical = case["historical_case"]["lexical_evidence"]
    proposed = lexical["bounded_proposal"]
    historical = case["historical_case"]["source"]
    if (original["path"] != historical["path"]
            or original["span"] != historical["span"] or original["quote"] != historical["quote"]
            or revised["source_sha256"] != original["source_sha256"]
            or revised["revision"] != original["revision"] or revised["address"] != [proposed["article"], "", ""]
            or (revised["span"], revised["quote"]) != (proposed["span"], proposed["quote"])):
        raise ValueError("The changed citation differs from the independently reviewed lexical boundary")
    old_target, = original["targets"]
    target, = revised["targets"]
    if (old_target["revision"] != target["revision"] or old_target["source_sha256"] != target["source_sha256"]
            or old_target["status"] != "address-absent" or target["status"] != "address-present"):
        raise ValueError("Expected the same edition with the corrected address present")
    revision = target["revision"]
    body = read_history_body(root, revision)
    if body is None:
        raise ValueError(f"Missing corrected target edition: {revision}")
    _, raw = body
    checksum = sha256(raw).hexdigest()
    _, nodes, _ = independent(raw, collect_sentences=False)
    path, = address_paths(nodes, revised["address"])
    if checksum != target["source_sha256"] or target["paths"] != [path] or address_paths(nodes, original["address"]):
        raise ValueError("The independent target projection does not reproduce the change")
    spans = verify_source_spans(root, [revised], explicit_addresses=True)
    report = {"source_revisions": old["revisions"], "comparison_locations": len(before), "unchanged": len(before) - 1,
              "legacy_report_sha256": sha256(previous_raw).hexdigest(), "current_report_sha256": sha256(current_raw).hexdigest(),
              "lexical_case_sha256": digest(CASE), "independent_source_span": spans,
              "legacy_edition_statuses": old["edition_results"], "current_edition_statuses": new["edition_results"],
              "original": original, "revised": revised, "legal_applicability": "unverified"}
    identifier, statement, binding = target_certificate(revised, revision, path, nodes, checksum, direct=True)
    return report, certificate_module([statement], NAMESPACE).encode(), {identifier: binding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--legacy", type=Path, required=True)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result, lean, bindings = compare(args.data, args.legacy.read_bytes(), args.current.read_bytes())
    report = json_bytes(result)
    manifest = json_bytes({"bindings": bindings, "lean_sha256": sha256(lean).hexdigest(),
                           "report_sha256": sha256(report).hexdigest(), "lean_toolchain_sha256": digest(Path("lean-toolchain"))})
    if args.verify and (REPORT.read_bytes() != report or MANIFEST.read_bytes() != manifest):
        raise ValueError("Retained grammar comparison evidence differs")
    check_files([(LEAN, lean, list(bindings))], verify=args.verify, workers=1, namespace=NAMESPACE)
    if not args.verify:
        for path, data in ((REPORT, report), (LEAN, lean), (MANIFEST, manifest)):
            write_atomic(path, data)
    print(result["comparison_locations"], "compared citations and one corrected axiom-free certificate")


if __name__ == "__main__":
    main()
