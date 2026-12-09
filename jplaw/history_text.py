"""Acquire exact revision bodies without changing the baseline index."""
import argparse
from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
from hashlib import sha256
import heapq
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
import zlib

from .source import API, LAW_ID, REVISION, api_law, digest, fetch, json_bytes, write_atomic


def read_history_body(root, revision):
    if not REVISION.fullmatch(revision):
        raise ValueError("Invalid historical revision ID")
    plain = root / "api" / "historical-text" / f"{revision}.xml"
    compressed = plain.with_suffix(".xml.gz")
    if compressed.is_file():
        return compressed, gzip.decompress(compressed.read_bytes())
    if plain.is_file():
        return plain, plain.read_bytes()
    return None


def archived_revision_ids(cache):
    return {p.name.split(".", 1)[0] for pattern in ("*.xml", "*.xml.gz")
            for p in cache.glob(pattern)
            if p.is_file() and REVISION.fullmatch(p.name.split(".", 1)[0])}


def manifest_checksums(manifests):
    checksums = {}
    for manifest in manifests:
        for row in json.loads(manifest.read_bytes()):
            if "error" in row:
                continue
            revision, checksum = row["revision"], row["sha256"]
            if (not REVISION.fullmatch(revision) or not re.fullmatch(r"[0-9a-f]{64}", checksum)
                    or checksums.setdefault(revision, checksum) != checksum):
                raise ValueError(f"Invalid revision or conflicting acquisition checksum: {revision}")
    return checksums


def manifest_failures(manifests):
    revisions = set()
    for manifest in manifests:
        for row in json.loads(manifest.read_bytes()):
            if "error" in row:
                revision = row["revision"]
                if not REVISION.fullmatch(revision):
                    raise ValueError(f"Invalid failed revision: {revision}")
                revisions.add(revision)
    return revisions


def revision_catalog(root, database, laws, *, exclude=(), priority=None, replay=None):
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        indexed = {row[0] for row in db.execute("SELECT id FROM revision")}
    catalog = {}
    exclude = set(exclude)
    for law in sorted(set(laws)):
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
            if replay is not None:
                include = revision in replay
            else:
                include = (revision not in indexed and revision not in exclude
                           and (priority is None or revision in priority))
            if include:
                catalog[revision] = history_sha
    if replay is not None and catalog.keys() != replay.keys():
        missing = ", ".join(sorted(replay.keys() - catalog.keys()))
        raise ValueError(f"Manifest revisions missing from local history metadata: {missing}")
    return catalog


def retrieve_entries(root, selected, workers, compress, replay=None):
    def retrieve(entry):
        revision, history_sha = entry
        url = f"{API}/law_data/{revision}?response_format=xml"
        path = root / "api" / "historical-text" / f"{revision}.xml"

        def validate(raw):
            api_law(raw, revision)
            if replay is not None and sha256(raw).hexdigest() != replay[revision]:
                raise ValueError(f"Acquisition hash mismatch: {revision}")

        result = {"revision": revision, "url": url, "history_sha256": history_sha}
        rejected = []
        try:
            prior = read_history_body(root, revision)
            if prior is not None:
                path, raw = prior
                validate(raw)
            elif compress:
                with TemporaryDirectory() as directory:
                    downloaded = Path(directory) / path.name
                    fetch(url, downloaded, lambda response: validate(response.read_bytes()), on_invalid=rejected.append)
                    raw = downloaded.read_bytes()
            else:
                fetch(url, path, lambda response: validate(response.read_bytes()), on_invalid=rejected.append)
                raw = path.read_bytes()
            if compress and path.suffix != ".gz":
                path = path.with_suffix(".xml.gz")
                write_atomic(path, gzip.compress(raw, compresslevel=6, mtime=0))
            result.update(sha256=sha256(raw).hexdigest(), bytes=len(raw),
                          storage=str(path.relative_to(root)), stored_bytes=path.stat().st_size)
        except (OSError, ValueError, EOFError, ET.ParseError, zlib.error) as exc:
            result["error"] = str(exc)
        if rejected:
            result["rejected_responses"] = rejected
        return result

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(retrieve, selected))


def acquire(root, database, laws, workers, compress=False, *, exclude=(), limit=None,
            priority=None, coverage=None, replay=None):
    catalog = revision_catalog(root, database, laws, exclude=exclude, priority=priority, replay=replay)
    selected = [(revision, catalog[revision]) for revision in
                acquisition_order(catalog, priority, coverage, limit)]
    return retrieve_entries(root, selected, workers, compress, replay)


def citation_priority(report):
    counts = Counter()
    for row in report["references"]:
        # Count a citation once for each candidate edition, regardless of duplicate targets.
        candidates = {target["revision"] for target in row["targets"]
                      if target["status"] == "body-unavailable"}
        for revision in candidates:
            if not REVISION.fullmatch(revision):
                raise ValueError(f"Invalid candidate revision: {revision}")
            counts[revision] += 1
    return counts


def unresolved_coverage(report):
    coverage = defaultdict(set)
    for position, row in enumerate(report["references"]):
        if any(target["status"] == "address-present" for target in row["targets"]):
            continue
        for target in row["targets"]:
            if target["status"] == "body-unavailable":
                coverage[target["revision"]].add(position)
    return coverage


def acquisition_order(catalog, priority, coverage, limit):
    frequency = priority or Counter()
    pending = set(catalog)
    if coverage is None:
        return sorted(pending, key=lambda revision: (-frequency[revision], revision))[:limit]
    selected, covered = [], set()
    while pending and (limit is None or len(selected) < limit):
        revision = min(pending, key=lambda candidate: (
            -len(coverage.get(candidate, set()) - covered), -frequency[candidate], candidate
        ))
        pending.remove(revision)
        selected.append(revision)
        covered.update(coverage.get(revision, ()))
    return selected


def law_coverage_order(catalog, previously_attempted, limit):
    """Give a turn to laws with the fewest saved, indexed or attempted editions."""
    attempted = Counter(revision.split("_", 1)[0] for revision in previously_attempted)
    remaining = defaultdict(deque)
    for revision in sorted(catalog):
        remaining[revision.split("_", 1)[0]].append(revision)
    laws = [(attempted[law], law) for law in remaining]
    heapq.heapify(laws)
    selected = []
    while laws and len(selected) < limit:
        count, law = heapq.heappop(laws)
        selected.append(remaining[law].popleft())
        if remaining[law]:
            heapq.heappush(laws, (count + 1, law))
    return selected


def acquire_batch(root, database, workers, limit, retry_failures, priority=None, coverage=None, *, output,
                  required_revisions=(), spread_laws=False):
    cache = root / "api" / "historical-text"
    cache.mkdir(parents=True, exist_ok=True)
    ledger_path = cache / "batch-failures.json"
    pending_path = cache / ".pending-batch.json"
    lock_path = cache / ".batch.lock"
    destination = str(output.parent.resolve() / output.name)
    if output.is_dir() or output.resolve() in {p.resolve() for p in (ledger_path, pending_path, lock_path, database)}:
        raise ValueError("Historical batch output conflicts with a control file")
    with lock_path.open("a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        ledger = json.loads(ledger_path.read_bytes()) if ledger_path.exists() else {}
        if pending_path.exists():
            batch = json.loads(pending_path.read_bytes())
            if batch["output"] != destination:
                raise ValueError(f"Resume the pending batch with --output {batch['output']}")
            print(f"Resuming historical batch of {len(batch['entries'])} revisions", flush=True)
        else:
            with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
                laws = [law for (law,) in db.execute("SELECT law FROM inventory ORDER BY law")]
                indexed = {revision for (revision,) in db.execute("SELECT id FROM revision")} if spread_laws else set()
            if not laws or any(not LAW_ID.fullmatch(law) for law in laws):
                raise ValueError("Invalid or empty law inventory")
            complete = archived_revision_ids(cache)
            exclude = complete if retry_failures else complete | ledger.keys()
            catalog = revision_catalog(root, database, laws, exclude=exclude, priority=priority)
            missing = set(required_revisions) - complete - catalog.keys()
            if missing:
                raise ValueError(f"Failed revisions no longer available in the local inventory: {sorted(missing)}")
            if spread_laws:
                order = law_coverage_order(catalog, complete | indexed | ledger.keys(), limit)
            else:
                order = acquisition_order(catalog, priority, coverage, limit)
            batch = {"output": destination, "entries": [
                (revision, catalog[revision]) for revision in order
            ]}
            write_atomic(pending_path, json_bytes(batch))
        if "results" not in batch:
            batch["results"] = retrieve_entries(root, batch["entries"], workers, True)
            write_atomic(pending_path, json_bytes(batch))
        results = batch["results"]
        for result in results:
            revision = result["revision"]
            if "error" in result:
                ledger[revision] = result
            else:
                ledger.pop(revision, None)
        write_atomic(ledger_path, json_bytes(ledger))
        write_atomic(output, json_bytes(results))
        pending_path.unlink()
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--law", action="append")
    selection.add_argument("--all", action="store_true", help="Queue all laws in the baseline inventory")
    selection.add_argument("--replay-manifest", type=Path, action="append",
                           help="Retrieve the exact successful revision IDs and verify recorded body hashes")
    selection.add_argument("--retry-manifest", type=Path, action="append",
                           help="Retry only still-missing IDs recorded as failed in these receipts")
    parser.add_argument("--batch-size", type=int, default=64, help="Limit candidate selection with --all")
    parser.add_argument("--retry-failures", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    parser.add_argument("--compress", action="store_true", help="Store byte-exact responses in gzip")
    order = parser.add_mutually_exclusive_group()
    order.add_argument("--citation-report", type=Path,
                       help="With --all, prioritize missing editions in a cross-reference report")
    order.add_argument("--spread-laws", action="store_true",
                       help="With --all, prefer laws with fewer saved, indexed or previously attempted editions")
    parser.add_argument("--prioritize-unconfirmed", action="store_true",
                        help="Favor unique citations that lack a confirmed address")
    args = parser.parse_args()
    if args.prioritize_unconfirmed and not args.citation_report:
        parser.error("--prioritize-unconfirmed requires --citation-report")
    if (args.citation_report or args.spread_laws) and not args.all:
        parser.error("--citation-report and --spread-laws require --all")
    if args.batch_size < 1:
        parser.error("Batch size must be positive")
    if args.all:
        report = json.loads(args.citation_report.read_bytes()) if args.citation_report else None
        priority = citation_priority(report) if report is not None else None
        coverage = unresolved_coverage(report) if args.prioritize_unconfirmed else None
        results = acquire_batch(args.data, args.db, args.workers, args.batch_size,
                                args.retry_failures, priority, coverage, output=args.output, spread_laws=args.spread_laws)
    elif args.retry_manifest:
        failed = manifest_failures(args.retry_manifest)
        if not failed:
            parser.error("No failed revisions in the retry manifests")
        results = acquire_batch(args.data, args.db, args.workers, None, True, Counter(failed), output=args.output,
                                required_revisions=failed)
    elif args.replay_manifest:
        replay = manifest_checksums(args.replay_manifest)
        if not replay:
            parser.error("No successful revisions in the replay manifests")
        laws = {revision.split("_", 1)[0] for revision in replay}
        results = acquire(args.data, args.db, laws, args.workers, True, replay=replay)
    else:
        if any(not LAW_ID.fullmatch(law) for law in args.law):
            parser.error("Invalid law ID")
        results = acquire(args.data, args.db, args.law, args.workers, args.compress)
    if not (args.all or args.retry_manifest):
        write_atomic(args.output, json_bytes(results))
    failures = sum("error" in row for row in results)
    print(f"Historical revision bodies: {len(results) - failures}/{len(results)} acquired")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
