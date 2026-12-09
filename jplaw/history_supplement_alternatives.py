"""Find active supplementary addresses behind unavailable main-provision targets."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from xml.etree import ElementTree
from zipfile import ZipFile

from .audit import independent
from .cite import Edition
from .counted_reference_index import source_bytes
from .crossref_asof_audit import address_paths
from .history_target_refresh import verified_source_texts
from .history_text import read_history_body
from .index import parse
from .source import api_law, json_bytes, write_atomic


MAIN_STATUSES = {"address-absent", "main-provision-unavailable"}


def supplementary_paths(raw, revision, kind, addresses):
    _, rows, _ = parse(raw, revision, kind, revision, {})
    edition = Edition(row[1:] for row in rows)
    _, nodes, _ = independent(raw)
    body = api_law(raw, revision) if kind == "api" else ElementTree.fromstring(raw)
    supplements = body.findall("LawBody/SupplProvision")
    alternatives = {address: [] for address in addresses}
    for i, supplement in enumerate(supplements, 1):
        scope = f"/Law[1]/LawBody[1]/SupplProvision[{i}]"
        for address in addresses:
            paths = sorted(path for path, deleted, hidden in edition.targets.get((scope, *address), ())
                           if not (deleted or hidden))
            if paths != address_paths(nodes, address, scope=scope):
                raise ValueError(f"Supplement paths differ between XML projections: {revision} {scope} {address}")
            for path in paths:
                alternatives[address].append({"path": path, "supplement_path": scope,
                                              "amending_law_number": supplement.get("AmendLawNum"),
                                              "printed_label": edition.paths[scope][2]})
    if any(address_paths(nodes, address) for address in addresses):
        raise ValueError(f"The main address is present in the selected edition: {revision}")
    return edition.main_available, alternatives


def evaluate(root, db, scan):
    references = []
    targets = defaultdict(set)
    checksums = {}
    for row in scan["references"]:
        missing = [target for target in row["targets"] if target["status"] in MAIN_STATUSES]
        if not missing:
            continue
        references.append((row, missing))
        for target in missing:
            revision = target["revision"]
            targets[revision].add(tuple(row["address"]))
            if checksums.setdefault(revision, target["source_sha256"]) != target["source_sha256"]:
                raise ValueError(f"Conflicting target digest: {revision}")

    observations = {}
    with ZipFile(root / "bulk.zip") as bulk:
        for revision, addresses in sorted(targets.items()):
            exact = read_history_body(root, revision)
            if exact is not None:
                _, raw = exact
                kind = "api"
            else:
                raw, _ = source_bytes(root, bulk, db, revision)
                kind, = db.execute("SELECT source FROM revision WHERE id=?", (revision,)).fetchone()
            if sha256(raw).hexdigest() != checksums[revision]:
                raise ValueError(f"The scanned target does not match its source bytes: {revision}")
            observations[revision] = supplementary_paths(raw, revision, kind, addresses)

    checked_sources = {}
    candidates = []
    outcomes = Counter()
    for row, missing in references:
        for target in missing:
            revision = target["revision"]
            main_available, alternatives = observations[revision]
            if main_available != (target["status"] == "address-absent"):
                raise ValueError(f"Main provision state differs from the frozen scan: {revision}")
            paths = alternatives[tuple(row["address"])]
            outcomes.update(["candidate-found" if paths else "no-active-supplementary-address"])
            if paths:
                candidates.append((row, target, paths))
    for ref, text in verified_source_texts(root, (row for row, _ in references), explicit_addresses=True):
        checked_sources[ref["revision"], ref["path"], *ref["span"]] = text
    return {"candidate_pairs": sum(outcomes.values()), "target_editions": len(targets),
            "source_spans": len(checked_sources), "outcomes": dict(outcomes),
            "candidates": [{"source": ref, "target": target, "alternatives": paths,
                            "source_sentence": checked_sources[ref["revision"], ref["path"], *ref["span"]]}
                           for ref, target, paths in candidates],
            "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--scan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    raw = args.scan.read_bytes()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        result = evaluate(args.data, db, json.loads(raw))
    encoded = json_bytes({"scan_sha256": sha256(raw).hexdigest(), **result})
    if args.verify:
        if args.output.read_bytes() != encoded:
            raise ValueError("Supplement alternative report differs from the official XML replay")
    else:
        write_atomic(args.output, encoded)
    print(result["candidate_pairs"], result["target_editions"], result["outcomes"])


if __name__ == "__main__":
    main()
