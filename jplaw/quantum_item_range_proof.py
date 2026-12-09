"""Check exact unique and ambiguous XML item-range projections with Lean."""
import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .prove import check, lean_list
from .quantum_item_range import BASELINE, EVIDENCE, review
from .source import json_bytes, write_atomic


NAMESPACE = "JPVerify.QuantumItemRanges"
MODULE_PATH = Path("evidence/cases/QuantumItemRanges.lean")
MANIFEST = Path("evidence/quantum-item-range-certificates.json")
HEADER = """namespace JPVerify.QuantumItemRanges

def matchesRange (first count : Nat) (enumerations : List (Nat × List Nat)) : List Nat :=
  (enumerations.filter fun paragraph =>
    (List.range' first count).all fun number => paragraph.2.count number == 1).map Prod.fst

"""


def generate(report):
    projections = [(revision, view, [view["owner"]]) for revision, view in report["targets"].items()]
    negative = report["negative_control"]
    projections.append((negative["revision"], negative, negative["matching_paragraphs"]))
    statements, bindings = [], {}
    for revision, view, matching in projections:
        first, last = view["range"]
        inventory = []
        for p in view["paragraphs"]:
            if any(p["flags"]):
                continue
            # Subitem numbers do not count as the numbered whole items in the inclusive range.
            items = [int(item["number"]) for item in p["items"]
                     if not any(item["flags"]) and item["number"].isascii() and item["number"].isdigit()]
            inventory.append((int(p["number"]), items))
        bindings_key = {"revision": revision, "article_path": view["article_path"],
                        "sha256": view.get("sha256", view.get("source_sha256")), "range": [first, last],
                        "matches": matching, "status": view["status"]}
        identifiers = sha256(json_bytes(bindings_key)).hexdigest()
        bindings[identifiers] = {**bindings_key,
                                 "source_spans": [{"revision": r["revision"], "path": r["path"], "span": r["span"]}
                                                  for r in report["references"] if r["target_revision"] == revision]}
        lean_rows = lean_list(inventory, lambda p: f"({p[0]}, {lean_list(p[1], str)})")
        lean_result = lean_list(matching, str)
        statements.append(
            f"theorem cert_{identifiers} :\n    matchesRange {first} {last - first + 1} {lean_rows}\n"
            f"    = {lean_result} := by decide\n#print axioms cert_{identifiers}"
        )
    return (HEADER + "\n\n".join(statements) + f"\n\nend {NAMESPACE}\n").encode(), bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--report", type=Path, default=EVIDENCE)
    parser.add_argument("--lean-output", type=Path, default=MODULE_PATH)
    parser.add_argument("--output", type=Path, default=MANIFEST)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report = review(args.data, args.baseline.read_bytes(), offline=True)
    raw = json_bytes(report)
    if args.report.read_bytes() != raw:
        raise ValueError("Stored report differs from authoritative XML replay")
    lean, bindings = generate(report)
    manifest = json_bytes({"report_sha256": sha256(raw).hexdigest(), "module_sha256": sha256(lean).hexdigest(),
                           "namespace": NAMESPACE, "certificates": len(bindings), "bindings": bindings,
                           "legal_applicability": "unverified"})
    if args.verify and (args.lean_output.read_bytes() != lean or args.output.read_bytes() != manifest):
        raise ValueError("Stored certificates differ from source rebound evidence")
    with TemporaryDirectory() as directory:
        path = Path(directory) / MODULE_PATH.name
        path.write_bytes(lean)
        ok, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
        if not ok:
            raise ValueError(output)
    if not args.verify:
        write_atomic(args.lean_output, lean)
        write_atomic(args.output, manifest)
    print(f"{len(bindings)} complete XML item inventory projections checked by Lean at trust 0 without axioms")


if __name__ == "__main__":
    main()
