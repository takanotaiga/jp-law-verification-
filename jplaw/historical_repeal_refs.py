"""Flag archival repeal records for citations that persist in e-Gov's current text."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from .asof_probe import inspect_response
from .audit import independent
from .ndl_history import announcement_date, get_json, law_number_key
from .source import API, LAW_ID, fetch, json_bytes, write_atomic


def repeal_date(event):
    dates = {value for value in (event["promulgated"], announcement_date(event["note"])) if value}
    if len(dates) > 1:
        raise ValueError(f"Conflicting repeal announcement dates: {event['related_ndl_id']}")
    return next(iter(dates), None)


def latest_law(root, law, *, offline):
    url = f"{API}/law_data/{law}?response_format=xml"
    archive = root / "api" / "ndl-current-source" / f"{law}.xml"
    if not archive.exists():
        if offline:
            raise ValueError(f"Missing archived e-Gov current response: {law}")
        fetch(url, archive, lambda path: inspect_response(path.read_bytes(), law))
    raw = archive.read_bytes()
    revision = inspect_response(raw, law)
    metadata = ET.fromstring(raw).find("revision_info")
    dates = {key: metadata.findtext(key) for key in (
        "amendment_enforcement_date", "current_revision_status", "repeal_status")}
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    sentences = {path: text for path, text in sentences.items() if not any(nodes[path][2:])}
    return {**dates, "title": metadata.findtext("law_title"), "revision": revision, "url": url,
            "archive": str(archive.relative_to(root)), "sha256": sha256(raw).hexdigest()}, sentences


def evaluate(root, report, *, offline):
    source_bodies, repeal_acts, findings = {}, {}, []
    for entry in report["entries"]:
        records = {row["ndl_id"]: row for row in entry.get("matches", [])}
        for row in entry["references"]:
            ref = row["source"]
            if ref["status"] != "law-unavailable" or row["status"] != "linked-catalog-record":
                continue
            identifier, = row["ndl_candidates"]
            record = records[identifier]
            if record["effect_status"] != "効力なし":
                continue
            events = [event for event in record["events"] if event["relation"] == "廃止"]
            if len(events) != 1:
                continue
            event, = events
            promulgated = repeal_date(event)
            if promulgated is None or date.fromisoformat(promulgated) >= date.fromisoformat(ref["asof"]):
                continue
            law = ref["revision"].split("_", 1)[0]
            if not LAW_ID.fullmatch(law):
                raise ValueError(f"Invalid source law identity: {law}")
            if law not in source_bodies:
                source_bodies[law] = latest_law(root, law, offline=offline)
            latest, sentences = source_bodies[law]
            text = sentences.get(ref["path"], "")
            is_active = latest["current_revision_status"] == "CurrentEnforced" and latest["repeal_status"] == "None"
            quote = ref["quote"]
            start = text.find(quote)
            still_present = bool(is_active and quote and start >= 0 and start == text.rfind(quote))
            act_id = event["related_ndl_id"]
            if act_id not in repeal_acts:
                if not isinstance(act_id, str) or not act_id.isascii() or len(act_id) != 10 or not act_id.isdigit():
                    raise ValueError(f"Invalid NDL repeal act identity: {act_id}")
                details, details_source = get_json(root, "detail/lawDetail", {"lawId": act_id}, offline=offline)
                links, links_source = get_json(root, "detail/relationUrl", {"lawId": act_id}, offline=offline)
                act, = details["data"]
                if (act["law_id"] != act_id
                        or law_number_key(act["announcement_disp"]) != law_number_key(event["announcement"])):
                    raise ValueError(f"NDL repeal act does not match the history event: {act_id}")
                repeal_acts[act_id] = {"title": act["law_nm"], "announcement": act["announcement_disp"],
                                       "links": [{"site": link["site_nm"], "url": link["disp_uri"]}
                                                 for link in links["relation_url_law_list"] if link["disp_uri"]],
                                       "detail_source": details_source, "links_source": links_source}
            findings.append({"status": "current-citation-to-catalogued-repeal-candidate" if still_present
                                       else "historical-citation-to-catalogued-repeal-candidate",
                             "source": ref, "current_source_law": law, "current_span_matches": still_present,
                             "current_sentence": text if still_present else None,
                             "current_span": [start, start + len(quote)] if still_present else None,
                             "target_ndl_id": identifier, "target_title": record["title"],
                             "repeal_event": event, "repeal_promulgated": promulgated})
    return {"findings": findings, "statuses": dict(Counter(row["status"] for row in findings)),
            "distinct_current_spans": len({(row["current_source_law"], row["source"]["path"],
                                            tuple(row["current_span"]))
                                           for row in findings if row["current_span_matches"]}),
            "current_sources": {law: data for law, (data, _) in source_bodies.items()},
            "repeal_acts": repeal_acts, "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--ndl-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    raw = args.ndl_report.read_bytes()
    result = evaluate(args.data, json.loads(raw), offline=args.offline)
    result["ndl_report_sha256"] = sha256(raw).hexdigest()
    write_atomic(args.output, json_bytes(result))
    print(result["statuses"], result["distinct_current_spans"], "distinct current spans")


if __name__ == "__main__":
    main()
