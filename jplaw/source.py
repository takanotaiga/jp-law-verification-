"""Official source acquisition. Successful responses are retained verbatim."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import file_digest
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import argparse
import csv
import io
import json
import os
import re
import shutil
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile

BULK = "https://laws.e-gov.go.jp/bulkdownload?file_section=1&only_xml_flag=true"
API = "https://laws.e-gov.go.jp/api/2"
LAW_ID = re.compile(r"[A-Z0-9]{15}")
REVISION = re.compile(r"([A-Z0-9]{15})_([0-9]{8})_([A-Z0-9]{15})")


def digest(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
        handle.write(data)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def invalid_body_shape(path):
    with path.open("rb") as handle:
        prefix = handle.read(4096).removeprefix(b"\xef\xbb\xbf").lstrip().lower()
    doctype = re.match(rb"(?:<\?xml[^>]*>\s*)?<!doctype\s+([a-z][a-z0-9_:.\-]*)", prefix)
    if doctype:
        return "html-doctype" if doctype[1] == b"html" else "other-doctype"
    if prefix.startswith(b"<html"):
        return "html"
    if prefix.startswith((b"{", b"[")):
        return "json-like"
    return "markup" if prefix.startswith(b"<") else "other"


def fetch(url, path, validate=lambda path: None, *, on_invalid=None):
    for attempt in range(4):
        wait = 2 ** attempt
        tmp = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with urlopen(Request(url, headers={"User-Agent": "jp-law-verify/0.1"}), timeout=90) as response:
                status = getattr(response, "status", None)
                media_type = response.headers.get("Content-Type", "").partition(";")[0].strip().lower()
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
                    tmp = Path(handle.name)
                    shutil.copyfileobj(response, handle)
                    length = response.headers.get("Content-Length")
                    if length is not None and handle.tell() != int(length):
                        raise IOError("Incomplete response")
            try:
                validate(tmp)
            except (ValueError, ET.ParseError, zipfile.BadZipFile) as exc:
                if on_invalid is not None:
                    on_invalid({"attempt": attempt + 1, "status": status, "media_type": media_type,
                                "shape": invalid_body_shape(tmp), "sha256": digest(tmp),
                                "bytes": tmp.stat().st_size, "validation_error": str(exc)})
                raise
            os.replace(tmp, path)
            return
        except (OSError, ValueError, ET.ParseError, zipfile.BadZipFile, IncompleteRead) as exc:
            if isinstance(exc, HTTPError):
                if exc.code not in {408, 429, 500, 502, 503, 504}:
                    raise
                retry_after = exc.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    wait = max(wait, int(retry_after))
            if attempt == 3:
                if isinstance(exc, IncompleteRead):
                    raise OSError("Incomplete HTTP response after retries") from exc
                raise
            time.sleep(wait)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)


def manifest(archive):
    names = archive.namelist()
    if len(set(names)) != len(names):
        raise ValueError("Archive has duplicate member names")
    members = {}
    for name in names:
        if not name.endswith(".xml"):
            continue
        revision = Path(name).stem
        if not REVISION.fullmatch(revision) or name != f"{revision}/{revision}.xml":
            raise ValueError(f"Unrecognized XML archive member {name}")
        members[revision] = name
    inventory = {}
    lines = io.StringIO(archive.read("all_law_list.csv").decode("utf-8-sig"))
    for row in csv.DictReader(lines):
        law_id = row["法令ID"]
        url = row["本文URL"]
        revision = law_id + "_" + url.rsplit("/", 1)[-1]
        if revision not in members or revision in inventory or not url.startswith(
            f"https://laws.e-gov.go.jp/law/{law_id}/"
        ):
            raise ValueError(f"Inventory mismatch for {revision}")
        inventory[revision] = row
    if members.keys() != inventory.keys():
        raise ValueError("Archive XML and inventory are not bijective")
    return members, inventory


def validate_zip(path):
    with zipfile.ZipFile(path) as archive:
        manifest(archive)


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def list_laws(root, asof):
    date.fromisoformat(asof)
    root = root / "api" / asof
    offset, total = 0, None
    result = {}
    while True:
        path = root / f"page-{offset}.json"
        query = urlencode(dict(asof=asof, limit=1000, offset=offset, omit_current_revision_info="true"))
        if not path.exists():
            fetch(f"{API}/laws?{query}", path, lambda p: json.loads(p.read_bytes()))
        page = json.loads(path.read_bytes())
        if total is None:
            total = page["total_count"]
        if total != page["total_count"] or page["count"] != len(page["laws"]):
            raise ValueError("API pagination is inconsistent")
        for entry in page["laws"]:
            law_id = entry["law_info"]["law_id"]
            revision = entry["revision_info"]["law_revision_id"]
            if not LAW_ID.fullmatch(law_id) or law_id in result or not REVISION.fullmatch(revision):
                raise ValueError(f"Malformed or duplicate law {law_id}: {revision}")
            if revision.split("_")[0] != law_id:
                raise ValueError(f"Wrong revision identity for {law_id}")
            result[law_id] = entry
        nxt = page.get("next_offset")
        if nxt is None or len(result) == total:
            if len(result) != total:
                raise ValueError("Incomplete API inventory")
            break
        if nxt != offset + page["count"] or nxt <= offset:
            raise ValueError("API offset failed to advance")
        offset = nxt
    write_atomic(root / "inventory.json", json_bytes(result))
    return result


def api_law(raw, revision):
    # Preserve the whole response as provenance and verify its requested revision.
    if b"<!DOCTYPE" in raw.upper():
        raise ValueError("DTD in API XML")
    response = ET.fromstring(raw)
    if response.findtext("revision_info/law_revision_id") != revision:
        raise ValueError("API revision mismatch")
    law = response.find("law_full_text/Law")
    if law is None:
        raise ValueError("API response has no Law element")
    return law


def sync(root, asof, workers, history=False):
    bulk = root / "bulk.zip"
    if not bulk.exists():
        fetch(BULK, bulk, validate_zip)
    with zipfile.ZipFile(bulk) as archive:
        members, inventory = manifest(archive)
    entries = list_laws(root, asof)
    missing = sorted(e["revision_info"]["law_revision_id"] for e in entries.values()
                     if e["revision_info"]["law_revision_id"] not in members)
    print(f"Bulk: {len(members)} revisions. API: {len(entries)} laws. API-only revisions: {len(missing)}.", flush=True)

    def acquire(revision):
        path = root / "api" / "text" / f"{revision}.xml"
        if not path.exists():
            url = f"{API}/law_data/{revision}?response_format=xml"
            fetch(url, path, lambda p: api_law(p.read_bytes(), revision))

    def acquire_history(law_id):
        path = root / "api" / "history" / f"{law_id}.json"
        if not path.exists():
            def validate(response):
                data = json.loads(response.read_bytes())
                if data["law_info"]["law_id"] != law_id or not isinstance(data["revisions"], list):
                    raise ValueError("Invalid API history")
            try:
                fetch(f"{API}/law_revisions/{law_id}?response_format=json", path, validate)
            except (ValueError, HTTPError):
                fetch(f"{API}/law_revisions/{law_id}", path, validate)

    def guarded(action, value):
        try:
            action(value)
        except (OSError, ValueError, ET.ParseError) as exc:
            return value, str(exc)
        return value, None

    failures = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for label, action, ids in [("text", acquire, missing),
                                   ("history", acquire_history, sorted(entries) if history else [])]:
            if label == "history" and not history:
                continue
            errors = {}
            for i, (key, error) in enumerate(pool.map(lambda k: guarded(action, k), ids), 1):
                if error:
                    errors[key] = error
                if i % 100 == 0:
                    print(f"API {label}: {i}/{len(ids)}, failures {len(errors)}", flush=True)
            failures[label] = errors
            write_atomic(root / "api" / asof / f"{label}-failures.json", json_bytes(errors))

    metadata = {"bulk_url": BULK, "bulk_sha256": digest(bulk), "asof": asof,
                "bulk_revisions": len(members), "bulk_laws": len({m["法令ID"] for m in inventory.values()}),
                "api_laws": len(entries), "api_only_laws": len(set(entries) - {m["法令ID"] for m in inventory.values()}),
                "api_only_revisions": missing, "history_requested": history, "failures": failures}
    write_atomic(root / "api" / asof / "sync.json", json_bytes(metadata))
    return any(failures.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--asof", required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--history", action="store_true")
    args = parser.parse_args()
    raise SystemExit(sync(args.data, args.asof, args.workers, args.history))


if __name__ == "__main__":
    main()
