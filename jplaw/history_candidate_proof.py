"""Certify historical citation targets in the recorded candidate editions."""
import argparse
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .audit import independent
from .crossref_asof_audit import address_paths
from .crossref_proof import certificate_module, citation_key, target_certificate
from .history_crossrefs import compare_reports
from .history_target_refresh import refresh, subset, verify_source_spans
from .history_text import manifest_checksums, read_history_body
from .prove import check
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.HistoricalCandidateCertificates"


def validate_report(data, report, baseline, checksums):
    if report.get("partial_references") is not True:
        raise ValueError("Expected a changes-only target refresh report")
    before = date.fromisoformat(report["date_before"]) if report["date_before"] else None
    prior = subset(baseline, before)
    refreshed = refresh(data, prior, checksums)
    comparison = compare_reports(prior, refreshed)
    if (report["comparison"] != comparison
            or report["edition_results"] != refreshed["edition_results"]):
        raise ValueError("Target refresh counts differ from replay")
    changes = [new for old, new in zip(prior["references"], refreshed["references"], strict=True)
               if old["targets"] != new["targets"]]
    if report["references"] != changes:
        raise ValueError("Refreshed references differ from replay")
    spans = verify_source_spans(data, changes, explicit_addresses=True)
    if report["source_span_audit"] != spans:
        raise ValueError("Citation source audit counts differ from replay")
    return prior["references"], changes


def generate(data, report, baseline, checksums):
    prior, changes = validate_report(data, report, baseline, checksums)
    prior_status = {(citation_key(ref["revision"], ref["path"], ref["span"]), target["revision"]): target["status"]
                    for ref in prior for target in ref["targets"]}
    positives = defaultdict(list)
    for ref in changes:
        source = citation_key(ref["revision"], ref["path"], ref["span"])
        for target in ref["targets"]:
            revision = target["revision"]
            if target["status"] == "address-present" and prior_status[(source, revision)] == "body-unavailable":
                positives[revision].append((ref, target))

    statements, bindings = [], {}
    for revision, observations in sorted(positives.items()):
        body = read_history_body(data, revision)
        if body is None or sha256(body[1]).hexdigest() != checksums[revision]:
            raise ValueError(f"Target body differs from pinned acquisition: {revision}")
        _, nodes, _ = independent(body[1])
        for ref, target in observations:
            path, = target["paths"]
            if (ref["law_candidates"] != [revision.split("_", 1)[0]]
                    or address_paths(nodes, ref["address"]) != [path]):
                raise ValueError(f"Target witness differs from source: {revision} {path}")
            identifier, statement, binding = target_certificate(ref, revision, path, nodes, checksums[revision],
                                                                direct=True)
            if identifier in bindings:
                raise ValueError("Duplicate certificate witness")
            statements.append(statement)
            bindings[identifier] = binding

    if not bindings:
        raise ValueError("No newly confirmed candidate targets to certify")
    return certificate_module(statements, NAMESPACE), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    parser.add_argument("--lean-output", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true", help="Rebind and check the existing certificate artifacts")
    args = parser.parse_args()
    report_raw = args.report.read_bytes()
    baseline_raw = args.baseline.read_bytes()
    report = json.loads(report_raw)
    baseline_sha256 = sha256(baseline_raw).hexdigest()
    if report["source_report_sha256"] != baseline_sha256:
        raise ValueError("Baseline report hash differs from the recorded input")
    manifests = sorted(digest(path) for path in args.manifest)
    if sorted(report["manifests"].values()) != manifests:
        raise ValueError("Acquisition manifest hashes differ from the recorded inputs")
    lean, bindings = generate(args.data, report, json.loads(baseline_raw), manifest_checksums(args.manifest))
    source = lean.encode()
    metadata = json_bytes({"report_sha256": sha256(report_raw).hexdigest(), "baseline_sha256": baseline_sha256,
                           "acquisition_manifest_sha256": manifests, "certificate_sha256": sha256(source).hexdigest(),
                           "certificates": len(bindings), "bindings": bindings,
                           "namespace": NAMESPACE,
                           "predicate_sha256": digest(Path("JPVerify/HistoricalCitation.lean")),
                           "claim_scope": "Recorded historical candidate and address in its archived XML",
                           "legal_applicability": "unverified"})
    if args.verify:
        if args.lean_output.read_bytes() != source or args.output.read_bytes() != metadata:
            raise ValueError("Existing certificate artifacts differ from rebound evidence")
        ok, log = check(args.lean_output, bindings, axiom_free=True, namespace=NAMESPACE)
    else:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "CandidateTargets.lean"
            path.write_bytes(source)
            ok, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not ok:
        raise SystemExit(log)
    if not args.verify:
        write_atomic(args.lean_output, source)
        write_atomic(args.output, metadata)
    print(f"Lean checked {len(bindings)} candidate target certificates at trust 0 without axioms")


if __name__ == "__main__":
    main()
