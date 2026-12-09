"""Kernel-check source-bound candidate targets for the employment mediation case."""
import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .crossref_asof_audit import ARTICLE_PATH
from .crossref_proof import certificate_module, target_certificate
from .employment_mediation_history import ADDRESS, EVIDENCE, evaluate, read_http_reply
from .history_source_absence_audit import projection
from .prove import article_code, check, lean_list
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.EmploymentMediationHistoryCertificates"
LEAN = Path("evidence/cases/EmploymentMediationHistoryCertificates.lean")
MANIFEST = Path("evidence/employment-mediation-history-certificates.json")


def generate(data, report):
    missing, *available = report["same_day_bodies"]
    projections = {}
    for body in report["same_day_bodies"]:
        raw = read_http_reply(data / body["archive"], body["url"], body["sha256"], 200, offline=True)
        _, nodes, _ = projection(raw, body["revision"])
        projections[body["revision"]] = nodes
    nodes = projections[missing["revision"]]
    articles = sorted({number for path, (kind, number, *flags) in nodes.items()
                       if kind == "Article" and ARTICLE_PATH.fullmatch(path) and number and not any(flags)})
    if not articles or ADDRESS[0] in articles:
        raise ValueError("The missing candidate must have a comparable article index excluding the target")
    indexes = lean_list(map(article_code, articles), str)
    target = article_code(ADDRESS[0])
    absence_binding = {"target_revision": missing["revision"], "target_sha256": missing["sha256"],
                       "target_address": [ADDRESS[0]], "principal_index_count": len(articles),
                       "principal_index_sha256": sha256(json_bytes(articles)).hexdigest(),
                       "scope": "absence from active main article numbers in this revision XML"}
    absent = sha256(json_bytes(absence_binding)).hexdigest()
    bindings = {absent: absence_binding}
    statements = [
        f"private def principalArticles : List Nat := {indexes}",
        f"theorem cert_{absent} : principalArticles.contains {target} = false := by decide\n#print axioms cert_{absent}",
    ]
    for row in report["reviewed_references"]:
        source = {"revision": row["source"]["revision"], "path": row["path"], "span": row["span"],
                  "source_sha256": row["source"]["sha256"], "address": row["address"],
                  "targets": [{"revision": r} for r in row["same_day_candidates"]]}
        for candidate in available:
            path, = candidate["paths"]
            revision = candidate["revision"]
            identifier, statement, binding = target_certificate(source, revision, path, projections[revision],
                                                                candidate["sha256"], direct=True)
            bindings[identifier] = {**binding, "date_selected_for_citation": revision == row["selected_revision"]}
            statements.append(statement)
    return certificate_module(statements, NAMESPACE).encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--report", type=Path, default=EVIDENCE)
    parser.add_argument("--lean-output", type=Path, default=LEAN)
    parser.add_argument("--output", type=Path, default=MANIFEST)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report = evaluate(args.data, offline=True)
    raw = json_bytes(report)
    if raw != args.report.read_bytes():
        raise ValueError("Stored report does not match authoritative-source replay")
    lean, bindings = generate(args.data, report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(),
                           "module_sha256": sha256(lean).hexdigest(), "namespace": NAMESPACE,
                           "certificates": len(bindings), "bindings": bindings,
                           "legal_applicability": "unverified"})
    if args.verify and (args.lean_output.read_bytes() != lean or args.output.read_bytes() != manifest):
        raise ValueError("Stored certificates differ from replay")
    with TemporaryDirectory() as directory:
        path = Path(directory) / LEAN.name
        path.write_bytes(lean)
        ok, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not ok:
            raise ValueError(output)
    if not args.verify:
        write_atomic(args.lean_output, lean)
        write_atomic(args.output, manifest)
    print(f"{len(bindings)} historical XML propositions checked by Lean at trust 0 without axioms")


if __name__ == "__main__":
    main()
