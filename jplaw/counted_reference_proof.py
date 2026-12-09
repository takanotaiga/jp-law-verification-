"""Produce and replay axiom-free positional certificates for counted ranges."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re

from .cite import COUNTED_RELATIVE, PROVISION_KIND, number
from .prove import check, lean_list
from .source import digest, json_bytes, write_atomic


NAMESPACE = "JPVerify.CountedReferenceIndexCertificates"
ORDINAL = re.compile(r"/(Article|Paragraph|Item)\[([1-9]\d*)\]")
SHARD_SIZE = 96


def witness(ref):
    direction, count, level = COUNTED_RELATIVE.fullmatch(ref["relative"]).groups()
    kind = PROVISION_KIND[level]
    anchor = next((part for part in reversed(list(ORDINAL.finditer(ref["owner"]))) if part[1] == kind), None)
    if anchor is None or ref["quote"] != ref["relative"]:
        raise ValueError(f"Unqualified source witness expected for {ref['revision']} {ref['path']}")
    current = ref["owner"][:anchor.start()]
    positions = []
    for path in ref["target_paths"]:
        parent, ending = path.rsplit("/", 1)
        match = ORDINAL.fullmatch("/" + ending)
        if parent != current or match is None or match[1] != kind:
            raise ValueError(f"Different source and target sibling lists: {ref['path']}")
        positions.append(int(match[2]))
    return (int(anchor[2]), int(number(count)), direction == "次", positions)


def render(row):
    current, count, following, positions = row
    return f"⟨{current}, {count}, {str(following).lower()}, {lean_list(positions, str)}⟩"


def shard_source(rows, identifier):
    return f"""import JPVerify.CountedReference

namespace {NAMESPACE}
open CountedReference
set_option maxRecDepth 8192
set_option maxHeartbeats 0

theorem cert_{identifier} :
  ({lean_list(rows, render)} : List Witness).all Witness.matches = true := rfl
#print axioms cert_{identifier}

end {NAMESPACE}
""".encode()


def load_rows(receipt, report):
    if sha256(receipt).hexdigest() != report["receipt_sha256"]:
        raise ValueError("The filing of counted-reference rows differs from the audited run")
    rows = [line for line in receipt.splitlines() if json.loads(line)["status"] == "address-range-resolved"]
    if len(rows) != report["status_counts"]["address-range-resolved"]:
        raise ValueError("Resolved counted-reference count differs from the audited run")
    return rows


def prove(report, receipt, destination, workers):
    rows = load_rows(receipt, json.loads(report))
    report_hash = sha256(report).hexdigest()
    destination.mkdir(parents=True, exist_ok=True)
    jobs = []
    for start in range(0, len(rows), SHARD_SIZE):
        chunk = rows[start:start + SHARD_SIZE]
        chunk_hash = sha256(b"\n".join(chunk) + b"\n").hexdigest()
        identifier = sha256(json_bytes([report_hash, start, chunk_hash])).hexdigest()
        source = shard_source([witness(json.loads(row)) for row in chunk], identifier)
        path = destination / f"Counted_{start // SHARD_SIZE:04d}_{identifier[:12]}.lean"
        if not path.exists() or path.read_bytes() != source:
            write_atomic(path, source)
        jobs.append((path, identifier, start, len(chunk), chunk_hash))

    def replay(job):
        path, identifier, offset, count, checksum = job
        accepted, output = check(path, {identifier}, axiom_free=True, namespace=NAMESPACE)
        if not accepted:
            raise ValueError(f"Lean rejected {path.name}:\n{output}")
        return {"module": path.name, "module_sha256": digest(path), "certificate": identifier,
                "resolved_row_offset": offset, "resolved_row_count": count, "resolved_rows_sha256": checksum}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        modules = list(pool.map(replay, jobs))
    return {"kernel_inputs": {path: digest(Path(path)) for path in ("lean-toolchain", "JPVerify/CountedReference.lean")},
            "index_report_sha256": report_hash, "receipt_sha256": sha256(receipt).hexdigest(),
            "verified_rows": len(rows), "modules": modules, "axiom_free": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "rows", "output", "modules"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("workers must be positive")
    result = prove(args.report.read_bytes(), args.rows.read_bytes(), args.modules, args.workers)
    output = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != output:
            raise ValueError("Counted-reference proof manifest differs from independent replay")
    else:
        write_atomic(args.output, output)
    print(result["verified_rows"], "counted reference ranges", len(result["modules"]), "axiom-free certificates", flush=True)


if __name__ == "__main__":
    main()
