"""Compact date-response archives after verifying exact bytes and provenance."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
from time import monotonic

from .asof_probe import (archived_asof_url, asof_urls, asof_write_lock, compressed_asof_path,
                         inspect_response, read_asof_archive)
from .source import LAW_ID, json_bytes, write_atomic


RESPONSE_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})\.xml(?:\.gz)?")


def archive_paths(root):
    directory = root / "api/asof-text"
    paths = set()
    for path in directory.glob("*/*.xml*"):
        name = RESPONSE_NAME.fullmatch(path.name)
        if name and LAW_ID.fullmatch(path.parent.name) and path.is_file():
            paths.add((path.parent.name, name[1]))
    return sorted(paths)


def storage_bytes(*paths):
    total = 0
    for path in paths:
        try:
            total += path.stat().st_size
        except FileNotFoundError:
            pass
    return total


def inspect_entry(root, law, day, *, apply):
    if not LAW_ID.fullmatch(law) or date.fromisoformat(day).isoformat() != day:
        raise ValueError(f"Invalid dated archive identity: {law}, {day}")
    path = root / "api/asof-text" / law / f"{day}.xml"
    compressed = compressed_asof_path(path)
    with asof_write_lock(path) if apply else nullcontext():
        before = storage_bytes(path, compressed)
        raw = read_asof_archive(path)
        canonical, alternate = asof_urls(law, day)
        record = {"law": law, "date": day, "revision": inspect_response(raw, law),
                  "sha256": sha256(raw).hexdigest(), "bytes": len(raw),
                  "url": archived_asof_url(path, raw, canonical, alternate)}
        if apply and path.is_file():
            if not compressed.is_file():
                write_atomic(compressed, gzip.compress(raw, compresslevel=6, mtime=0))
            if gzip.decompress(compressed.read_bytes()) != raw:
                raise ValueError(f"Compressed bytes do not restore the date response: {path}")
            path.unlink()
        return record, before, storage_bytes(path, compressed), compressed.is_file()


def scan(root, paths, *, apply, workers):
    timer = monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda key: inspect_entry(root, *key, apply=apply), paths))
    records = [record for record, _, _, _ in results]
    return {"count": len(records), "responses_sha256": sha256(json_bytes(records)).hexdigest(),
            "uncompressed_bytes": sum(record["bytes"] for record in records),
            "stored_before_bytes": sum(before for _, before, _, _ in results),
            "stored_after_bytes": sum(after for _, _, after, _ in results),
            "compressed_responses": sum(compressed for _, _, _, compressed in results),
            "elapsed_seconds": round(monotonic() - timer, 3), "responses": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="Replace verified plain copies with reversible gzip copies")
    mode.add_argument("--verify", action="store_true", help="Check the exact responses listed in the retained report")
    args = parser.parse_args()
    expected = json.loads(args.output.read_bytes()) if args.verify else None
    paths = ([(entry["law"], entry["date"]) for entry in expected["responses"]]
             if expected is not None else archive_paths(args.data))
    if not paths or paths != sorted(set(paths)):
        raise ValueError("Expected a nonempty list of unique dates in archive order")
    result = scan(args.data, paths, apply=args.apply, workers=args.workers)
    if expected is not None:
        for field in ("count", "responses_sha256", "uncompressed_bytes", "responses"):
            if result[field] != expected[field]:
                raise ValueError(f"The retained response archive differs at {field}")
    else:
        write_atomic(args.output, json_bytes(result))
    print(result["count"], "checked responses", result["stored_before_bytes"], "->", result["stored_after_bytes"],
          "stored bytes;", result["responses_sha256"])


if __name__ == "__main__":
    main()
