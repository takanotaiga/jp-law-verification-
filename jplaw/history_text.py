"""Acquire exact revision bodies without changing the baseline index."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import xml.etree.ElementTree as ET

from .source import API, LAW_ID, REVISION, api_law, digest, fetch, json_bytes, write_atomic


def acquire(root, database, laws, workers):
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        indexed = {row[0] for row in db.execute("SELECT id FROM revision")}
    catalog = {}
    for law in laws:
        source = root / "api" / "history" / f"{law}.json"
        history = json.loads(source.read_bytes())
        history_sha = digest(source)
        if history["law_info"]["law_id"] != law:
            raise ValueError(f"History identity mismatch: {source}")
        for row in history["revisions"]:
            revision = row["law_revision_id"]
            match = REVISION.fullmatch(revision)
            if not match or match[1] != law:
                raise ValueError(f"Revision identity mismatch: {revision}")
            if revision not in indexed:
                catalog[revision] = history_sha

    def retrieve(entry):
        revision, history_sha = entry
        url = f"{API}/law_data/{revision}?response_format=xml"
        path = root / "api" / "historical-text" / f"{revision}.xml"

        def validate(response):
            api_law(response.read_bytes(), revision)

        result = {"revision": revision, "url": url, "history_sha256": history_sha}
        try:
            if path.exists():
                validate(path)
            else:
                fetch(url, path, validate)
            return {**result, "sha256": digest(path), "bytes": path.stat().st_size}
        except (OSError, ValueError, ET.ParseError) as exc:
            return {**result, "error": str(exc)}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(retrieve, sorted(catalog.items())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--law", required=True, action="append")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    args = parser.parse_args()
    if any(not LAW_ID.fullmatch(law) for law in args.law):
        parser.error("Invalid law ID")
    results = acquire(args.data, args.db, args.law, args.workers)
    write_atomic(args.output, json_bytes(results))
    failures = sum("error" in row for row in results)
    print(f"Historical revision bodies: {len(results) - failures}/{len(results)} acquired")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
