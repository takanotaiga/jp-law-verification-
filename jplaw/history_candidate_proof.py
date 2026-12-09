"""Certify historical citation targets in the recorded candidate editions."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .crossref_asof_audit import address_paths
from .crossref_proof import certificate_module, citation_key, target_certificate
from .history_crossrefs import compare_reports
from .history_target_refresh import refresh, subset, verify_source_spans
from .history_text import manifest_checksums
from .prove import check
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.HistoricalCandidateCertificates"


def validate_report(data, report, baseline, checksums, *, witness_nodes=None, target_workers=1):
    if report.get("partial_references") is not True:
        raise ValueError("Expected a changes-only target refresh report")
    before = date.fromisoformat(report["date_before"]) if report["date_before"] else None
    prior = subset(baseline, before)
    refreshed = refresh(data, prior, checksums, witness_nodes=witness_nodes, target_workers=target_workers)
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


def generate_statements(data, report, baseline, checksums, *, target_workers=1):
    witness_nodes = {}
    prior, changes = validate_report(data, report, baseline, checksums, witness_nodes=witness_nodes,
                                     target_workers=target_workers)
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
        for ref, target in observations:
            path, = target["paths"]
            nodes = witness_nodes[revision, tuple(ref["address"])]
            if (ref["law_candidates"] != [revision.split("_", 1)[0]]
                    or target["source_sha256"] != checksums[revision]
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
    return statements, bindings


def generate(data, report, baseline, checksums):
    statements, bindings = generate_statements(data, report, baseline, checksums)
    return certificate_module(statements, NAMESPACE), bindings


def proof_files(statements, identifiers, lean_output, shard_dir, shard_size, *, render=None, prefix="CandidateTargets"):
    if render is None:
        def render(rows):
            return certificate_module(rows, NAMESPACE).encode()
    if lean_output is not None:
        return [(lean_output, render(statements), identifiers)]
    return [(shard_dir / f"{prefix}{offset // shard_size + 1:04}.lean",
             render(statements[offset:offset + shard_size]),
             identifiers[offset:offset + shard_size]) for offset in range(0, len(statements), shard_size)]


def check_files(files, *, verify, workers, namespace=NAMESPACE):
    if verify and any(path.read_bytes() != source for path, source, _ in files):
        raise ValueError("Existing certificate artifacts differ from rebound evidence")
    with TemporaryDirectory() as directory:
        jobs = []
        for index, (path, source, identifiers) in enumerate(files):
            if not verify:
                path = Path(directory) / f"CandidateTargets{index:04}.lean"
                path.write_bytes(source)
            jobs.append((path, identifiers))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(check, path, identifiers, axiom_free=True, namespace=namespace)
                       for path, identifiers in jobs]
            for (path, identifiers), future in zip(jobs, futures, strict=True):
                ok, log = future.result()
                if not ok:
                    errors = [line for line in log.splitlines() if "does not depend on any axioms" not in line]
                    detail = "\n".join(errors[-20:]) if errors else "The expected axiom-free declarations differ"
                    raise SystemExit(f"{path.name} failed kernel replay for {len(identifiers)} declarations\n{detail}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--lean-output", type=Path)
    mode.add_argument("--shard-dir", type=Path, help="Store each independently checkable Lean module in this directory")
    parser.add_argument("--shard-size", type=int, default=512)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--target-workers", type=int, choices=range(1, 5), default=1,
                        help="Parallel processes for independent target XML projection")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true", help="Rebind and check the existing certificate artifacts")
    args = parser.parse_args()
    if args.shard_size < 1:
        parser.error("The shard size must be positive")
    report_raw = args.report.read_bytes()
    baseline_raw = args.baseline.read_bytes()
    report = json.loads(report_raw)
    baseline_sha256 = sha256(baseline_raw).hexdigest()
    if report["source_report_sha256"] != baseline_sha256:
        raise ValueError("Baseline report hash differs from the recorded input")
    manifests = sorted(digest(path) for path in args.manifest)
    if sorted(report["manifests"].values()) != manifests:
        raise ValueError("Acquisition manifest hashes differ from the recorded inputs")
    statements, bindings = generate_statements(args.data, report, json.loads(baseline_raw), manifest_checksums(args.manifest),
                                               target_workers=args.target_workers)
    files = proof_files(statements, list(bindings), args.lean_output, args.shard_dir, args.shard_size)
    file_hashes = ({"certificate_sha256": sha256(files[0][1]).hexdigest()} if args.lean_output else
                   {"certificate_shards": [{"file": path.name, "sha256": sha256(source).hexdigest(),
                                            "certificates": len(identifiers)} for path, source, identifiers in files]})
    metadata = json_bytes({"report_sha256": sha256(report_raw).hexdigest(), "baseline_sha256": baseline_sha256,
                           "acquisition_manifest_sha256": manifests, **file_hashes,
                           "certificates": len(bindings), "bindings": bindings,
                           "namespace": NAMESPACE,
                           "predicate_sha256": digest(Path("JPVerify/HistoricalCitation.lean")),
                           "claim_scope": "Recorded historical candidate and address in its archived XML",
                           "legal_applicability": "unverified"})
    if args.verify and args.output.read_bytes() != metadata:
        raise ValueError("Existing certificate manifest differs from rebound evidence")
    check_files(files, verify=args.verify, workers=args.workers)
    if not args.verify:
        for path, source, _ in files:
            write_atomic(path, source)
        write_atomic(args.output, metadata)
    print(f"Lean checked {len(bindings)} candidate target certificates at trust 0 without axioms in {len(files)} modules")


if __name__ == "__main__":
    main()
