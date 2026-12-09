"""Compare source-only replay at different process counts on fixed archive receipts."""

import argparse
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from resource import RUSAGE_CHILDREN, RUSAGE_SELF, getrusage
from time import monotonic

from jplaw.history_crossrefs import iter_source_witnesses
from jplaw.history_text import manifest_checksums
from jplaw.source import json_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--manifest", type=Path, required=True, action="append")
    parser.add_argument("--stride", type=int, default=1)
    parser.add_argument("--workers", type=int, choices=range(1, 5), required=True, action="append")
    args = parser.parse_args()
    if args.stride < 1:
        parser.error("The revision stride must be positive")
    expected = dict(sorted(manifest_checksums(args.manifest).items())[::args.stride])
    original = None
    for workers in args.workers:
        start, fingerprints, count = monotonic(), sha256(), 0
        for revision, checksum, rows, _ in iter_source_witnesses(args.data, expected, None, None, workers):
            witnesses = [(path, text, asdict(cite)) for path, text, cite in rows]
            fingerprints.update(json_bytes((revision, checksum, witnesses)))
            count += len(witnesses)
        checksum = fingerprints.hexdigest()
        if original is not None and original != checksum:
            raise ValueError("Serial and parallel source projection fingerprints differ")
        original = checksum
        print(workers, len(expected), count, checksum, round(monotonic() - start, 3),
              getrusage(RUSAGE_SELF).ru_maxrss, getrusage(RUSAGE_CHILDREN).ru_maxrss, flush=True)


if __name__ == "__main__":
    main()
