"""Compare a citation address across the official editions of an instrument."""
import argparse
from datetime import date
import json
from pathlib import Path
import sqlite3

from .cite import Edition, xml_order
from .history_text import read_history_body
from .index import parse
from .source import LAW_ID, REVISION, json_bytes, write_atomic


def lookup(db, root, law, article, paragraph="", item="", editions=None):
    source = root / "api" / "history" / f"{law}.json"
    catalog = json.loads(source.read_bytes())
    if catalog["law_info"]["law_id"] != law:
        raise ValueError("History catalog identity mismatch")
    results, catalog_revisions = [], set()
    for entry in catalog["revisions"]:
        revision = entry["law_revision_id"]
        match = REVISION.fullmatch(revision)
        if not match or match[1] != law:
            raise ValueError(f"Revision identity mismatch: {revision}")
        catalog_revisions.add(revision)
        if editions is not None and revision not in editions:
            continue
        indexed = db.execute("SELECT sha256, locator FROM revision WHERE id=?", (revision,)).fetchone()
        if indexed:
            sha, locator = indexed
            nodes = db.execute(
                "SELECT path,parent,scope,kind,num,title,deleted,hidden,quoted,article,paragraph "
                "FROM node WHERE revision=?", (revision,)
            )
            edition = Edition(nodes)
        else:
            body = read_history_body(root, revision)
            if body is None:
                results.append({**entry, "lookup": "body-unavailable"})
                continue
            path, raw = body
            locator = str(path)
            header, nodes, _ = parse(raw, revision, "api", locator, {})
            sha = header[10]
            edition = Edition(row[1:] for row in nodes)
        matches = edition.targets.get((edition.main, article, paragraph, item), ())
        paths = [path for path, deleted, hidden in matches if not deleted and not hidden]
        status = "address-absent"
        if len(paths) == 1:
            status = "address-present"
        elif len(paths) > 1:
            status = "address-ambiguous"
        elif not edition.main_available:
            status = "main-provision-unavailable"
        elif matches:
            status = "address-deleted-or-hidden"
        results.append({**entry, "lookup": status, "paths": paths, "sha256": sha, "locator": locator})
    if editions is not None and (missing := editions - catalog_revisions):
        raise ValueError(f"Revisions absent from the law history: {sorted(missing)}")
    return results


def date_candidates(rows, target_date):
    """Find the latest dated edition(s), without deciding transitional applicability."""
    eligible = {}
    unranked = []
    for row in rows:
        effective_date = row.get("amendment_enforcement_date")
        status = row.get("current_revision_status")
        if not effective_date or status not in {"CurrentEnforced", "PreviousEnforced"}:
            unranked.append(row["law_revision_id"])
        else:
            day = date.fromisoformat(effective_date)
            if day > target_date:
                continue
            eligible.setdefault(day, []).append(row["law_revision_id"])
    return {
        "date": target_date.isoformat(),
        "latest_dated_candidates": sorted(eligible[max(eligible)]) if eligible else [],
        "excluded_or_unranked": sorted(unranked),
        "legal_applicability": "unverified",
    }


def cessation_at(history, day, text_candidates):
    """Retain reported end events that may affect the selected dated text."""
    selected = set(text_candidates)
    lower_bound = max((row["amendment_enforcement_date"] for row in history
                       if row["law_revision_id"] in selected), default="")
    upper_bound = day.isoformat()
    results = []
    for row in history:
        if row["current_revision_status"] != "Repeal":
            continue
        boundary = row.get("repeal_date")
        enforcement = row.get("amendment_enforcement_date")
        # If the repeal date or both labels are unavailable, retain the uncertainty.
        if boundary and not lower_bound <= boundary <= upper_bound:
            continue
        if not boundary and enforcement and enforcement > upper_bound:
            continue
        results.append({"revision": row["law_revision_id"], "repeal_date": boundary,
                        "amendment_enforcement_date": enforcement, "repeal_status": row.get("repeal_status"),
                        "remain_in_force": row.get("remain_in_force")})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--law", required=True)
    parser.add_argument("--article", required=True)
    parser.add_argument("--paragraph", default="")
    parser.add_argument("--item", default="")
    dates_or_editions = parser.add_mutually_exclusive_group()
    dates_or_editions.add_argument("--asof", type=date.fromisoformat, action="append", default=[])
    dates_or_editions.add_argument("--revision", action="append",
                                  help="Compare only the specified revision IDs")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not LAW_ID.fullmatch(args.law) or not xml_order(args.article):
        parser.error("Supply an e-Gov law ID and an XML article number")
    if args.paragraph and not xml_order(args.paragraph):
        parser.error("Invalid XML paragraph number")
    if args.item and (not args.paragraph or not xml_order(args.item)):
        parser.error("An item requires an XML item number and a paragraph number")
    editions = set(args.revision) if args.revision else None
    if editions is not None and any(not REVISION.fullmatch(rev) or rev.split("_", 1)[0] != args.law
                                    for rev in editions):
        parser.error("Every revision must belong to the supplied law")
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        rows = lookup(db, args.data, args.law, args.article, args.paragraph, args.item, editions)
    dated = []
    for day in args.asof:
        details = date_candidates(rows, day)
        events = cessation_at(rows, day, details["latest_dated_candidates"])
        if events:
            details["cessation_events"] = events
        dated.append(details)
    report = {"law": args.law, "address": [args.article, args.paragraph, args.item],
              "date_candidates": dated, "editions": rows}
    write_atomic(args.output, json_bytes(report))


if __name__ == "__main__":
    main()
