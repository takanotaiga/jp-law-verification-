"""Audit archived and indexed citation targets and certify scoped address presence."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from zipfile import ZipFile

from .audit import independent
from .counted_reference_index import source_bytes
from .crossref_asof_audit import address_paths, main_unit_paths
from .crossref_proof import target_certificate
from .history_candidate_proof import NAMESPACE, check_files, proof_files
from .history_source_audit import scan_counts
from .history_target_refresh import verify_source_spans
from .history_text import manifest_checksums, read_history_body
from .source import api_law, digest, json_bytes, write_atomic


def independent_address(nodes, main_available, address):
    if not main_available:
        return "main-provision-unavailable", []
    paths = address_paths(nodes, address)
    if paths:
        return ("address-present" if len(paths) == 1 else "address-ambiguous"), paths
    if address_paths(nodes, address, include_inactive=True):
        return "address-deleted-or-hidden", []
    return "address-absent", []


def generate(root, db, report, expected, target_archive, *, progress=None):
    counts, checksums = scan_counts(report, expected)
    indexed = {revision for (revision,) in db.execute("SELECT id FROM revision")}
    dependencies = {revision: checksum for revision, checksum in checksums.items() if checksum and revision not in indexed}
    if dependencies != target_archive:
        raise ValueError("Pinned target archive differs from the exact available bodies used by the scan")
    positive = [ref for ref in report["references"] if any(t["status"] == "address-present" for t in ref["targets"])]
    spans = verify_source_spans(root, positive, explicit_addresses=True)
    pending = defaultdict(list)
    for ref in report["references"]:
        for target in ref["targets"]:
            if target["status"] != "body-unavailable":
                revision = target["revision"]
                if ref["law_candidates"] != [revision.split("_", 1)[0]]:
                    raise ValueError(f"The target revision denotes a different law: {revision}")
                pending[revision].append((ref, target))
    statements, bindings, verified = [], {}, Counter()
    with ZipFile(root / "bulk.zip") as archive:
        for position, (revision, pairs) in enumerate(sorted(pending.items()), 1):
            if revision in indexed:
                raw, checksum = source_bytes(root, archive, db, revision)
            else:
                retained = read_history_body(root, revision)
                if retained is None:
                    raise ValueError(f"Missing historical target body: {revision}")
                _, raw = retained
                api_law(raw, revision)
                checksum = sha256(raw).hexdigest()
            if checksum != checksums[revision]:
                raise ValueError(f"The original target bytes differ from the scan: {revision}")
            _, nodes, _ = independent(raw, collect_sentences=False)
            main_available = bool(main_unit_paths(nodes))
            observed = {}
            for ref, target in pairs:
                address = tuple(ref["address"])
                if address not in observed:
                    observed[address] = independent_address(nodes, main_available, address)
                state, paths = observed[address]
                if state != target["status"] or paths != sorted(target["paths"]):
                    raise ValueError(f"Independent target differs from the scan: {revision} {address}")
                verified[state] += 1
                if state == "address-present":
                    identifier, statement, binding = target_certificate(ref, revision, paths[0], nodes, checksum, direct=True)
                    if identifier in bindings:
                        raise ValueError(f"Duplicate certificate binding: {identifier}")
                    statements.append(statement)
                    bindings[identifier] = binding
            if progress and (position % 128 == 0 or position == len(pending)):
                progress(f"Original XML targets: {position}/{len(pending)}, {len(bindings)} address witnesses")
    if not statements or len(statements) != counts["edition_statuses"]["address-present"]:
        raise ValueError("The certificates do not cover the scan's address-present pairs")
    return statements, bindings, {"target_editions": len(pending), "edition_statuses": dict(verified),
                                  "positive_source_spans": spans}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    for name in ("report", "source-audit", "target-manifest", "shard-dir", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report_raw = args.report.read_bytes()
    expected = json.loads(args.source_audit.read_bytes())
    if (sha256(report_raw).hexdigest() != expected["report_sha256"]
            or digest(args.target_manifest) != expected["target_archive_manifest_sha256"]
            or {str(path): digest(path) for path in args.manifest} != expected["source_manifests"]
            or digest(args.data / "bulk.zip") != expected["bulk_sha256"]):
        raise ValueError("Scan, source acquisitions, target archive or official bulk snapshot differs from the audit")
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("BEGIN")
        metadata = dict(db.execute("SELECT key,value FROM run_metadata"))
        if metadata.get("index_ready") != "1" or any(metadata.get(key) != expected[key] for key in ("asof", "bulk_sha256")):
            raise ValueError("The source audit requires its original completed baseline index")
        statements, bindings, independent_audit = generate(
            args.data, db, json.loads(report_raw), manifest_checksums(args.manifest),
            manifest_checksums([args.target_manifest]), progress=lambda message: print(message, flush=True))
    files = proof_files(statements, list(bindings), None, args.shard_dir, 512)
    receipt = json_bytes({"report_sha256": expected["report_sha256"], "source_audit_sha256": digest(args.source_audit),
                          "certificate_shards": [{"file": path.name, "sha256": sha256(source).hexdigest(),
                                                  "certificates": len(ids)} for path, source, ids in files],
                          "certificates": len(bindings), "bindings": bindings, "namespace": NAMESPACE,
                          "predicate_sha256": digest(Path("JPVerify/HistoricalCitation.lean")),
                          "independent_target_audit": independent_audit,
                          "claim_scope": "Active address in the original XML of a recorded candidate edition",
                          "legal_applicability": "unverified"})
    if args.verify and receipt != args.output.read_bytes():
        raise ValueError("The proof receipt differs from replay")
    check_files(files, verify=args.verify, workers=args.workers)
    if not args.verify:
        for path, source, _ in files:
            write_atomic(path, source)
        write_atomic(args.output, receipt)
    print(independent_audit, len(bindings), "axiom-free certificates")


if __name__ == "__main__":
    main()
