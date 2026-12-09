"""Compile independently bound historical citation witnesses into Lean certificates."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .asof_probe import inspect_response, read_asof_archive
from .audit import independent
from .crossref_asof_audit import audit, audit_census
from .prove import check, lean_list, lean_string
from .source import json_bytes, write_atomic


RECOVERED_NAMESPACE = "JPVerify.HistoricalAsOfRecoveredCertificates"


def citation_key(revision, path, span):
    return revision, path, tuple(span)


def membership_proof(position):
    membership = "List.Mem.head _"
    for _ in range(position):
        membership = f"List.Mem.tail _ ({membership})"
    return membership


def target_certificate(source, revision, path, nodes, target_sha256, *, direct=False):
    key = citation_key(source["revision"], source["path"], source["span"])
    candidates = sorted({target["revision"] for target in source["targets"]})
    expected = [number for number in source["address"] if number]
    levels, flags, parent = [], [False, False, False], path
    expected_kinds = ["Article", "Paragraph", "Item"][:len(expected)]
    for expected_kind in reversed(expected_kinds):
        kind, number, deleted, hidden, quoted = nodes[parent]
        if kind != expected_kind:
            raise ValueError(f"Unexpected XML level: {kind}")
        levels.append(number)
        flags = [bool(a or b) for a, b in zip(flags, (deleted, hidden, quoted))]
        parent = parent.rsplit("/", 1)[0]
    witness = list(reversed(levels))
    identifier = sha256(json_bytes([key, revision, path])).hexdigest()
    candidate_values = lean_list(candidates, lean_string)
    address_value = lean_list(expected, lean_string)
    target_value = lean_list(witness, lean_string)
    fields = ", ".join("true" if flag else "false" for flag in flags)
    proof = "by decide"
    if direct:
        membership = membership_proof(candidates.index(revision))
        proof = f"⟨{membership}, rfl, rfl, rfl, rfl⟩"
    statement = (f"theorem cert_{identifier} : VerifiedTarget {candidate_values} "
                 f"{address_value} ⟨{lean_string(revision)}, {target_value}, {fields}⟩ := {proof}\n"
                 f"#print axioms cert_{identifier}")
    binding = {"source": key, "source_sha256": source["source_sha256"],
               "target_revision": revision, "target_path": path,
               "target_sha256": target_sha256, "target_address": witness}
    return identifier, statement, binding


def certificate_module(statements, namespace=None):
    header = "import JPVerify.HistoricalCitation\nopen JPVerify.HistoricalCitation\n"
    body = "\n\n".join(statements) + "\n"
    if namespace:
        body = f"namespace {namespace}\n\n{body}\nend {namespace}\n"
    return header + "\n" + body


def generate(data, report, baseline, *, recovered_only=False):
    if recovered_only:
        audit_census(report, baseline)
    bound = audit(data, report)
    if bound["mismatches"]:
        raise ValueError(f"Source binding failed: {bound['mismatches']}")
    citations = {citation_key(row["revision"], row["path"], row["span"]): row
                 for row in baseline["references"]}
    statements, mappings = [], {}
    for group in report["observations"]:
        if "error" in group:
            continue
        entries = [row for row in group["results"] if row["status"] == "address-present"
                   and (not recovered_only or (row["local_status"] == "body-unavailable" and row["catalog_match"]))]
        if not entries:
            continue
        raw = read_asof_archive(data / "api/asof-text" / group["law"] / f"{group['date']}.xml")
        if sha256(raw).hexdigest() != group["sha256"]:
            raise ValueError("Target response hash differs after source audit")
        revision = inspect_response(raw, group["law"])
        if revision != group["edition"]:
            raise ValueError("Target revision differs from response")
        _, nodes, _ = independent(raw)
        for row in entries:
            key = citation_key(row["source_revision"], row["source_path"], row["span"])
            source = citations[key]
            if any(source[field] != row[field] for field in ("quote", "address", "source_sha256")):
                raise ValueError("Citation differs from baseline")
            if source["asof"] != group["date"] or source["law_candidates"] != [group["law"]]:
                raise ValueError("Date or law differs from baseline")
            path, = row["paths"]
            identifier, statement, binding = target_certificate(source, revision, path, nodes, group["sha256"],
                                                                direct=recovered_only)
            if identifier in mappings:
                raise ValueError("Duplicate certificate witness")
            statements.append(statement)
            mappings[identifier] = binding
    if not mappings:
        raise ValueError("No positive target witnesses to certify")
    return certificate_module(statements, RECOVERED_NAMESPACE if recovered_only else None), mappings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--lean-output", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--recovered-only", action="store_true",
                        help="From a census, certify the selected editions whose bodies the baseline lacks")
    args = parser.parse_args()
    report_raw = args.report.read_bytes()
    baseline_raw = args.baseline.read_bytes()
    report = json.loads(report_raw)
    if report["report_sha256"] != sha256(baseline_raw).hexdigest():
        raise ValueError("Baseline report hash differs from the recorded input")
    lean, ids = generate(args.data, report, json.loads(baseline_raw), recovered_only=args.recovered_only)
    namespace = RECOVERED_NAMESPACE if args.recovered_only else None
    with TemporaryDirectory() as directory:
        path = Path(directory) / "HistoricalCitationTargets.lean"
        path.write_bytes(lean.encode())
        ok, log = check(path, ids, axiom_free=args.recovered_only, namespace=namespace)
    if not ok:
        raise SystemExit(log)
    manifest = {"report_sha256": sha256(report_raw).hexdigest(), "baseline_sha256": sha256(baseline_raw).hexdigest(),
                "certificate_sha256": sha256(lean.encode()).hexdigest(), "certificates": len(ids), "bindings": ids}
    if args.recovered_only:
        manifest.update(namespace=namespace,
                        predicate_sha256=sha256(Path("JPVerify/HistoricalCitation.lean").read_bytes()).hexdigest(),
                        legal_applicability="unverified")
    write_atomic(args.lean_output, lean.encode())
    write_atomic(args.output, json_bytes(manifest))
    print(f"Lean checked {len(ids)} certificates at trust 0")


if __name__ == "__main__":
    main()
