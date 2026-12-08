"""Extract explicit old/new self-citations in consolidated supplementary provisions."""
import argparse
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from .cite import NUM, key, normalized_law_number
from .history_lookup import date_candidates
from .source import LAW_ID, api_law, json_bytes, write_atomic


def amendment_key(text):
    undated = re.sub(rf"(年){NUM}月{NUM}日", r"\1", text)
    return normalized_law_number(undated)


def evaluate(db, root, law):
    rev, title, source, locator, sha = db.execute(
        "SELECT r.id,r.title,r.source,r.locator,r.sha256 FROM revision r "
        "JOIN inventory i ON r.id=i.revision WHERE i.law=?", (law,)
    ).fetchone()
    if source == "bulk":
        with ZipFile(root / "bulk.zip") as archive:
            raw = archive.read(locator)
        xml = ET.fromstring(raw)
    else:
        raw = (root / "api/text" / f"{rev}.xml").read_bytes()
        xml = api_law(raw, rev)
    if sha256(raw).hexdigest() != sha:
        raise ValueError("Source XML does not match index provenance")
    supplements = xml.findall("LawBody/SupplProvision")
    history = json.loads((root / "api/history" / f"{law}.json").read_bytes())["revisions"]
    by_number = {}
    for entry in history:
        num = entry.get("amendment_law_num")
        if num:
            by_number.setdefault(amendment_key(num), []).append(entry)
    pattern = re.compile(
        rf"(?P<era>[旧新]){re.escape(title)}第(?P<article>{NUM})条"
        rf"(?P<suffix>(?:[のノ]{NUM})*)(?:第(?P<paragraph>{NUM})項)?"
    )
    rows = []
    for path, text in db.execute(
        "SELECT path,text FROM sentence WHERE revision=? AND scope LIKE '%/SupplProvision[%' "
        "AND active=1 AND quoted=0 ORDER BY path", (rev,)
    ):
        for anchor in pattern.finditer(text):
            scope = re.search(r"/SupplProvision\[(\d+)\]", path)
            number = supplements[int(scope[1])-1].get("AmendLawNum", "")
            amendment = by_number.get(amendment_key(number), [])
            dates = sorted({entry["amendment_enforcement_date"] for entry in amendment
                            if entry.get("amendment_enforcement_date")})
            candidates = []
            if not amendment:
                state = "amendment-not-in-history"
            elif len(dates) != 1 or any(not entry.get("amendment_enforcement_date") for entry in amendment):
                state = "commencement-ambiguous-or-unknown"
            else:
                day = date.fromisoformat(dates[0])
                if anchor["era"] == "旧":
                    candidates = date_candidates(history, day - timedelta(days=1))["latest_dated_candidates"]
                else:
                    candidates = sorted(entry["law_revision_id"] for entry in amendment
                                        if entry.get("current_revision_status") in {"CurrentEnforced", "PreviousEnforced"})
                state = "edition-candidates" if candidates else "edition-unavailable"
            rows.append({"revision": rev, "source_sha256": sha, "path": path,
                         "quote": anchor[0], "span": list(anchor.span()), "text": text,
                         "article": key(anchor["article"], anchor["suffix"]),
                         "paragraph": key(anchor["paragraph"]) if anchor["paragraph"] else "",
                         "xml_amendment_number": number, "commencement_dates": dates,
                         "candidate_revisions": candidates, "status": state,
                         "legal_applicability": "unverified"})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--law", action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if any(not LAW_ID.fullmatch(law) for law in args.law):
        parser.error("Invalid e-Gov law ID")
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        rows = [row for law in sorted(set(args.law)) for row in evaluate(db, args.data, law)]
    write_atomic(args.output, json_bytes(rows))


if __name__ == "__main__":
    main()
