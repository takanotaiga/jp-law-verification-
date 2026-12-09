"""Replay published historical Lean shards without an acquired XML database."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from .history_candidate_proof import NAMESPACE, check_files
from .history_unqualified_proof import NAMESPACE as ITEM_NAMESPACE
from .source import digest


PREDICATES = {NAMESPACE: Path("JPVerify/HistoricalCitation.lean"), ITEM_NAMESPACE: Path("JPVerify/HistoricalItem.lean")}


def retained_files(manifest, directory, *, namespace=NAMESPACE):
    receipt = json.loads(manifest.read_bytes())
    if receipt["predicate_sha256"] != digest(PREDICATES[namespace]) or receipt["namespace"] != namespace:
        raise ValueError(f"The certificate predicate or namespace changed: {manifest}")
    files, paths, claimed = [], set(), set()
    for entry in receipt["certificate_shards"]:
        name = Path(entry["file"])
        if name.name != entry["file"] or name.suffix != ".lean" or name in paths:
            raise ValueError(f"Invalid or repeated certificate shard: {entry['file']}")
        paths.add(name)
        path = directory / name
        source = path.read_bytes()
        if sha256(source).hexdigest() != entry["sha256"]:
            raise ValueError(f"Certificate shard hash differs: {path}")
        identifiers = [identifier.decode() for identifier in re.findall(rb"(?m)^theorem cert_([0-9a-f]{64})\s*:", source)]
        if len(identifiers) != entry["certificates"] or len(set(identifiers)) != len(identifiers) or claimed.intersection(identifiers):
            raise ValueError(f"Certificate shard claims differ from the manifest: {path}")
        claimed.update(identifiers)
        files.append((path, source, identifiers))
    if not claimed or claimed != receipt["bindings"].keys() or len(claimed) != receipt["certificates"]:
        raise ValueError(f"Published certificates do not cover their declared bindings: {manifest}")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--shard-dir", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--items", action="store_true", help="Check historical unqualified item proof modules")
    args = parser.parse_args()
    namespace = ITEM_NAMESPACE if args.items else NAMESPACE
    files = retained_files(args.manifest, args.shard_dir, namespace=namespace)
    check_files(files, verify=True, workers=args.workers, namespace=namespace)
    print(f"Replayed {sum(len(ids) for _, _, ids in files)} published axiom-free Lean certificates")


if __name__ == "__main__":
    main()
