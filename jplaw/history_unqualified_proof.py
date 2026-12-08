"""Rebuild and certify conservative XML item and numbered-table matches."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .crossref_proof import citation_key, membership_proof
from .history_unqualified_items import evaluate_files
from .prove import check, lean_list, lean_string
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.HistoricalUnqualifiedItemCertificates"


def flags(values):
    return ", ".join("true" if flag else "false" for flag in values)


def certificate_terms(row, group):
    source = row["source"]
    article, _, item = source["address"]
    revision = row["target_revision"]
    candidates = lean_list(group["candidates"], lean_string)
    membership = membership_proof(group["candidates"].index(revision))
    article_path, = row["article_paths"]
    paragraph, = row["paragraphs"]
    paragraph_path = paragraph["path"]
    article_term = lean_string(article_path)
    xml_article = row["xml_article"]
    article_witness = f"⟨{article_term}, {lean_string(xml_article['number'])}, {flags(xml_article['flags'])}⟩"
    para_term = lean_string(paragraph_path)
    para_parent = lean_string(paragraph_path.rsplit("/", 1)[0])
    para_number = lean_string(paragraph["number"])
    context = f"⟨[{article_witness}], [⟨{para_term}, {para_parent}, {para_number}, {flags(paragraph['flags'])}⟩]⟩"
    if row["status"] == "xml-item-present":
        path, = row["item_paths"]
        item_term = lean_string(path)
        item_parent = lean_string(path.rsplit("/", 1)[0])
        witness = f"⟨{lean_string(revision)}, {lean_list(row['xml_address'], lean_string)}, {flags(row['xml_flags'])}⟩"
        claim = (f"VerifiedDirectItem {candidates} {lean_string(article)} {lean_string(item)} {witness}\n"
                 f"    {context} {article_term} {para_term} {item_term} [({item_term}, {item_parent})]")
        return claim, f"⟨⟨{membership}, rfl, rfl, rfl, rfl⟩, ⟨rfl, rfl⟩, rfl⟩", path

    path = row["row"]["path"]

    def render_table_row(entry):
        row_path = entry["path"]
        parent = row_path.rsplit("/", 3)[0]
        return f"⟨{entry['number']}, {lean_string(row_path)}, {lean_string(parent)}⟩"

    rows = lean_list(row["rows"], render_table_row)
    row_membership = membership_proof(row["rows"].index(row["row"]))
    claim = (f"VerifiedTableItem {candidates} {lean_string(revision)} {lean_string(article)} {int(item)}\n"
             f"    {context} {article_term} {para_term} {lean_string(path)}\n    {rows}")
    return claim, f"⟨{membership}, ⟨rfl, rfl⟩, rfl, {row_membership}⟩", path


def generate(report):
    groups = {(row["law"], row["date"]): row for row in report["target_groups"]}
    statements, bindings = [], {}
    for row in report["references"]:
        status = row["status"]
        if status not in {"xml-item-present", "numbered-table-row"}:
            continue
        ref = row["source"]
        group = groups[(ref["law_candidates"][0], ref["asof"])]
        key = citation_key(ref["revision"], ref["path"], ref["span"])
        claim, proof, path = certificate_terms(row, group)
        identifier = sha256(json_bytes([key, group["revision"], status, path])).hexdigest()
        if identifier in bindings:
            raise ValueError("Duplicate item certificate witness")
        statements.append(f"theorem cert_{identifier} :\n    {claim} :=\n  {proof}\n#print axioms cert_{identifier}")
        bindings[identifier] = {"source": key, "source_sha256": ref["source_sha256"], "kind": status,
                                "target_path": path, "target_revision": group["revision"],
                                "target_sha256": group["sha256"], "target_url": group["url"]}
    if not bindings:
        raise ValueError("No structural item claims to certify")
    header = f"import JPVerify.HistoricalItem\nopen JPVerify.HistoricalItem\nnamespace {NAMESPACE}\n\n"
    return (header + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--pre-api-manifest", type=Path, action="append", required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--lean-output", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    raw = args.report.read_bytes()
    replayed = evaluate_files(args.data, args.baseline, args.pre_api_manifest, offline=True)
    if json.loads(raw) != replayed or replayed["statuses"].get("target-retrieval-failed"):
        raise ValueError("Report differs from the archived XML replay or contains retrieval failures")
    source, bindings = generate(replayed)
    metadata = json_bytes({"report_sha256": sha256(raw).hexdigest(), "certificate_sha256": sha256(source).hexdigest(),
                           "predicate_sha256": digest(Path("JPVerify/HistoricalItem.lean")),
                           "namespace": NAMESPACE, "certificates": len(bindings), "bindings": bindings,
                           "by_claim": dict(Counter(row["kind"] for row in bindings.values())),
                           "legal_applicability": "unverified"})
    if args.verify:
        if args.lean_output.read_bytes() != source or args.output.read_bytes() != metadata:
            raise ValueError("Certificate artifacts differ from the rebound evidence")
        ok, log = check(args.lean_output, bindings, axiom_free=True, namespace=NAMESPACE)
    else:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "UnqualifiedItems.lean"
            path.write_bytes(source)
            ok, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
    if not ok:
        raise SystemExit(log)
    if not args.verify:
        write_atomic(args.lean_output, source)
        write_atomic(args.output, metadata)
    print(f"Lean checked {len(bindings)} item certificates at trust 0 without axioms")


if __name__ == "__main__":
    main()
