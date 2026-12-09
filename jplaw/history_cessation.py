"""Compare e-Gov edition labels with reported repeal and expiration boundaries."""

import argparse
from collections import Counter
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import xml.etree.ElementTree as ET

from .asof_probe import read_asof_body
from .audit import independent
from .cite import legal_address_node
from .history_lookup import cessation_at, date_candidates
from .source import LAW_ID, REVISION, json_bytes, write_atomic


def catalog(root, law):
    if not LAW_ID.fullmatch(law):
        raise ValueError(f"Invalid law ID in inventory: {law}")
    raw = (root / "api/history" / f"{law}.json").read_bytes()
    data = json.loads(raw)
    if data["law_info"]["law_id"] != law:
        raise ValueError(f"History identity mismatch: {law}")
    rows = data["revisions"]
    ids = {row["law_revision_id"] for row in rows}
    if len(ids) != len(rows) or any(not REVISION.fullmatch(edition) or edition.split("_", 1)[0] != law for edition in ids):
        raise ValueError(f"Invalid revision IDs in history: {law}")
    for row in rows:
        for field in ("amendment_enforcement_date", "repeal_date"):
            label = row.get(field)
            if label and date.fromisoformat(label).isoformat() != label:
                raise ValueError(f"Invalid date in history: {row['law_revision_id']} {field}")
    return rows, sha256(raw).hexdigest()


def probe(root, law, day, history, *, offline):
    raw, revision, url = read_asof_body(root, law, day, offline=offline)
    meta = ET.fromstring(raw).find("revision_info")
    labels = {key: meta.findtext(key) or None for key in
              ("amendment_enforcement_date", "current_revision_status", "repeal_status", "repeal_date", "remain_in_force")}
    recorded, = [row for row in history if row["law_revision_id"] == revision]
    expected = {key: recorded.get(key) for key in labels}
    if labels["remain_in_force"] in {"true", "false"}:
        labels["remain_in_force"] = labels["remain_in_force"] == "true"
    _, nodes, sentences = independent(raw)
    main_scope = "/Law[1]/LawBody[1]/MainProvision[1]"
    ordinary = [path for path, (kind, _, deleted, hidden, quoted) in nodes.items()
                if kind == "Article" and path.startswith(main_scope + "/")
                and legal_address_node(path, main_scope, kind)
                and not (deleted or hidden or quoted)]
    candidates = date_candidates(history, day)["latest_dated_candidates"]
    return {"date": day.isoformat(), "revision": revision, "url": url, "response_sha256": sha256(raw).hexdigest(),
            "labels": labels, "catalog_labels_agree": labels == expected, "dated_text_candidates": candidates,
            "response_is_dated_text_candidate": revision in candidates, "ordinary_article_paths": sorted(ordinary),
            "xml_sentences": len(sentences), "cessation_events": cessation_at(history, day, candidates)}


def evaluate(root, inventory, day, *, offline):
    historical_states, contrasts = Counter(), []
    fingerprint = sha256()
    events = 0
    for law, selected, state in sorted(inventory):
        history, checksum = catalog(root, law)
        fingerprint.update(law.encode("ascii") + bytes.fromhex(checksum))
        reported_current = [row for row in history if row["current_revision_status"] == "CurrentEnforced"
                            and row.get("amendment_enforcement_date")
                            and row["amendment_enforcement_date"] <= day.isoformat()]
        end_rows = [row for row in history if row["current_revision_status"] == "Repeal"]
        events += len(end_rows)
        historical_states[(state, bool(reported_current))] += 1
        if state != "Repeal" or not reported_current:
            continue
        selection, = [row for row in end_rows if row["law_revision_id"] == selected]
        boundary = date.fromisoformat(selection["repeal_date"])
        dated = set(date_candidates(history, boundary - timedelta(days=1))["latest_dated_candidates"])
        observations = [probe(root, law, probe_day, history, offline=offline)
                        for probe_day in sorted({day, boundary, boundary - timedelta(days=1)})]
        contrasts.append({"law": law, "history_sha256": checksum, "inventory_repeal_revision": selected,
                          "catalog_current_enforced_revisions": sorted(row["law_revision_id"] for row in reported_current),
                          "pre_cessation_candidates": sorted(dated), "observations": observations})
    return {"asof": day.isoformat(), "laws": len(inventory), "history_catalog_sha256": fingerprint.hexdigest(),
            "history_repeal_rows": events, "inventory_and_current_enforced_label_counts": [
                {"inventory_status": state, "catalog_has_dated_current_enforced": current, "count": count}
                for (state, current), count in sorted(historical_states.items())],
            "laws_with_repeal_selection_and_current_enforced_label": contrasts,
            "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        days = [row[0] for row in db.execute("SELECT DISTINCT asof FROM inventory")]
        if len(days) != 1 or not days[0]:
            raise ValueError("A nonempty inventory of a single reference date is required")
        day = date.fromisoformat(days[0])
        inventory = db.execute("SELECT law,revision,status FROM inventory").fetchall()
    result = evaluate(args.data, inventory, day, offline=args.offline)
    encoded = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != encoded:
            raise ValueError("The archived cessation boundary audit differs from replay")
    else:
        write_atomic(args.output, encoded)
    print(f"{result['laws']} histories; {result['history_repeal_rows']} repeal rows; "
          f"{len(result['laws_with_repeal_selection_and_current_enforced_label'])} status contrasts probed")


if __name__ == "__main__":
    main()
