"""Compare local historical candidates with the e-Gov date-specific endpoint."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from .cite import Edition, xml_order
from .index import parse
from .source import API, LAW_ID, REVISION, fetch, json_bytes, write_atomic


def inspect_response(raw, law):
    if b"<!DOCTYPE" in raw.upper():
        raise ValueError("DTD in API XML")
    root = ET.fromstring(raw)
    revision = root.findtext("revision_info/law_revision_id", "")
    identity = REVISION.fullmatch(revision)
    if not identity or identity[1] != law or root.findtext("law_info/law_id") != law:
        raise ValueError("Unexpected law identity in API response")
    if root.find("law_full_text/Law") is None:
        raise ValueError("API response has no Law element")
    return revision


def asof_urls(law, day):
    endpoint = f"{API}/law_data/{law}"
    return (f"{endpoint}?asof={day}&response_format=xml", f"{endpoint}?response_format=xml&asof={day}")


def download_asof(url, path, law, rejected, *, receipt=None):
    try:
        fetch(url, path, lambda downloaded: inspect_response(downloaded.read_bytes(), law), on_invalid=rejected.append)
    finally:
        if rejected:
            write_atomic(receipt or path.with_suffix(".rejected.json"), json_bytes({"url": url, "attempts": rejected}))


def archive_asof(path, raw, url, canonical):
    origin = path.with_suffix(".origin.json")
    if url == canonical:
        origin.unlink(missing_ok=True)
    else:
        write_atomic(origin, json_bytes({"url": url, "sha256": sha256(raw).hexdigest()}))
    write_atomic(path, raw)


def archived_asof_url(path, raw, canonical, alternate):
    origin = path.with_suffix(".origin.json")
    if not origin.exists():
        return canonical
    observation = json.loads(origin.read_bytes())
    if observation != {"url": alternate, "sha256": sha256(raw).hexdigest()}:
        raise ValueError("Archived date-response origin does not match its XML bytes")
    return alternate


def read_asof_body(root, law, day, *, offline=False):
    date_label = day.isoformat()
    path = root / "api/asof-text" / law / f"{date_label}.xml"
    canonical, alternate = asof_urls(law, date_label)
    origin = path.with_suffix(".origin.json")
    if not path.exists():
        if offline:
            raise ValueError(f"No archived response for {law} on {date_label}")
        rejected = []
        try:
            download_asof(canonical, path, law, rejected)
        except (ValueError, ET.ParseError):
            if not rejected or any(row["shape"] not in {"html", "html-doctype"} for row in rejected):
                raise
            with TemporaryDirectory(dir=path.parent) as directory:
                candidate = Path(directory) / path.name
                download_asof(alternate, candidate, law, [], receipt=path.with_suffix(".alternate.rejected.json"))
                archive_asof(path, candidate.read_bytes(), alternate, canonical)
        else:
            origin.unlink(missing_ok=True)
    raw = path.read_bytes()
    return raw, inspect_response(raw, law), archived_asof_url(path, raw, canonical, alternate)


def probe(root, law, dates, addresses, *, offline=False):
    rows = []
    for day in sorted(set(dates)):
        raw, revision, url = read_asof_body(root, law, day, offline=offline)
        header, nodes, _ = parse(raw, revision, "api", url, {})
        edition = Edition(node[1:] for node in nodes)
        results = []
        for article, paragraph, item in addresses:
            matches = edition.targets.get((edition.main, article, paragraph, item), ())
            result = {"article": article, "paragraph": paragraph,
                      "paths": [p for p, deleted, hidden in matches if not deleted and not hidden]}
            if item:
                result["item"] = item
            results.append(result)
        rows.append({"date": day.isoformat(), "url": url, "revision": revision,
                     "sha256": header[10], "main_provision": edition.main, "addresses": results,
                     "legal_applicability": "unverified",
                     **({"main_available": False} if edition.main and not edition.main_available else {})})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--law", required=True)
    parser.add_argument("--asof", type=date.fromisoformat, action="append", required=True)
    parser.add_argument("--address", action="append", required=True, help="XML article or article:paragraph")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    addresses = []
    for address in args.address:
        article, _, paragraph = address.partition(":")
        if not xml_order(article) or (paragraph and not xml_order(paragraph)):
            parser.error("Invalid article or paragraph number")
        addresses.append((article, paragraph, ""))
    if not LAW_ID.fullmatch(args.law):
        parser.error("Invalid law ID")
    write_atomic(args.output, json_bytes(probe(args.data, args.law, args.asof, addresses)))


if __name__ == "__main__":
    main()
